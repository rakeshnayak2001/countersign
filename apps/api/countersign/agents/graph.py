"""The team, as an explicit LangGraph state graph.

    read > match > plan > investigate (repeats) > propose > review > execute > wait
                     ^________________________________________|          ^________|
                              sent back, once                          approved

`wait` pauses the graph until a person decides. That can take days: the state is saved after
every step, so the server may restart in between.

Any step can end in `hand_over`, which gives the case to a person with a reason. The state is
plain JSON.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.runtime import Runtime
from langgraph.types import interrupt
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from countersign.agents.budget import NOTHING_YET, LimitReached, Meter, Usage
from countersign.agents.extractor import DocumentRejected, extract_case, load_document
from countersign.agents.investigator import Finding, investigate
from countersign.agents.matcher import MatchReport, match_case
from countersign.agents.planner import Step, find_issues, make_plan
from countersign.agents.reviewer import Verdict, review
from countersign.llm import Model, ModelUnavailable
from countersign.models import Case, PurchaseOrder, Receipt, Vendor
from countersign.schemas import Action, ActionAdapter, EmailVendor, InvoiceData
from countersign.service import (
    ActionBlocked,
    AlreadyPaid,
    audit,
    execute,
    record_review,
    request_approval,
)

MAX_REPLANS = 2


@dataclass(frozen=True)
class Team:
    """What the graph needs from outside. Never saved with the state."""

    sessions: sessionmaker[Session]
    model: Model
    clock: Callable[[], datetime]
    has_reviewer: bool = True  # switched off only to measure what the Reviewer adds


class CaseState(TypedDict, total=False):
    case_id: int
    usage: Usage
    report: dict[str, Any]
    reading_problems: list[str]
    reread_done: bool
    steps: list[dict[str, Any]]
    findings: list[dict[str, Any]]
    replans: int
    feedback: str | None
    sent_back: bool
    action: dict[str, Any]
    recommendation: str
    verdict: dict[str, Any]
    approval_id: int | None
    answer: dict[str, Any]  # what the person decided
    questions: int
    outcome: str  # paid, emailed, waiting, rejected or handed_over
    reason: str


Update = dict[str, Any]
Node = Callable[[CaseState, Team, Meter], Update]


def guarded(node: Node) -> Any:
    """Gives a node its metered model, and turns known failures into a handover."""

    def run(state: CaseState, runtime: Runtime[Team]) -> Update:
        meter = Meter(runtime.context.model, state["usage"])
        try:
            update = node(state, runtime.context, meter)
        except (LimitReached, DocumentRejected) as error:
            update = {"outcome": "handed_over", "reason": str(error)}
        except ModelUnavailable as error:
            update = {"outcome": "handed_over", "reason": f"The AI model did not respond: {error}"}
        return {**update, "usage": meter.usage}

    return run


# --- nodes -------------------------------------------------------------------


def read(state: CaseState, team: Team, model: Meter) -> Update:
    with team.sessions.begin() as session:
        result = extract_case(session, state["case_id"], model, team.clock())
    if result.invoice is None:
        reason = "The invoice could not be read: " + "; ".join(result.problems)
        return {"outcome": "handed_over", "reason": reason}
    return {"reading_problems": [] if result.verified else result.problems}


def match(state: CaseState, team: Team, model: Meter) -> Update:
    with team.sessions.begin() as session:
        report = match_case(session, state["case_id"], team.clock())
    if report.proposal is None:
        reason = "; ".join(report.problems) or "There is nothing to pay."
        return {"outcome": "handed_over", "reason": reason.capitalize()}
    return {"report": report.model_dump(mode="json")}


def plan(state: CaseState, team: Team, model: Meter) -> Update:
    report = MatchReport.model_validate(state["report"])
    issues = find_issues(report, state["reading_problems"])
    settled = {f["kind"] for f in state["findings"] if f["conclusion"] != "unclear"}
    if state["reread_done"]:
        settled.add("reread")  # reading until two answers agree would defeat the check
    steps = make_plan(model, issues, settled, state["findings"], state["feedback"])
    with team.sessions.begin() as session:
        audit(
            session,
            team.clock(),
            "planner",
            "planned",
            state["case_id"],
            issues=issues,
            steps=[s.model_dump() for s in steps],
            replans=state["replans"],
        )
    return {"steps": [s.model_dump() for s in steps], "feedback": None}


def work(state: CaseState, team: Team, model: Meter) -> Update:
    """Does the next planned step."""
    step, rest = Step.model_validate(state["steps"][0]), state["steps"][1:]
    if step.kind == "reread":
        again = read(state, team, model)
        return {**again, "reread_done": True, "steps": rest}

    report = MatchReport.model_validate(state["report"])
    assert report.vendor_id is not None  # match hands over when there is no vendor
    issue = find_issues(report, []).get(step.kind, [])
    finding = investigate(team.sessions, model, state["case_id"], report.vendor_id, step, issue)
    with team.sessions.begin() as session:
        audit(
            session,
            team.clock(),
            "investigator",
            "investigated",
            state["case_id"],
            **finding.model_dump(),
        )
    others = [f for f in state["findings"] if f["kind"] != finding.kind]
    return {"findings": [*others, finding.model_dump()], "steps": rest}


def replan(state: CaseState, team: Team, model: Meter) -> Update:
    return {"replans": state["replans"] + 1}


def propose(state: CaseState, team: Team, model: Meter) -> Update:
    """Picks the action. Plain rules, so a finding can change the advice but not the limits."""
    report = MatchReport.model_validate(state["report"])
    assert report.proposal is not None
    found = {f["kind"]: Finding.model_validate(f) for f in state["findings"]}
    action: Action = report.proposal

    def confirmed(kind: str) -> bool:
        return kind in found and found[kind].conclusion == "problem"

    if report.possible_duplicates:
        advice = "reject" if confirmed("duplicate") else "check"
    elif report.bank_matches is False:
        advice = "check"
    elif report.problems and not ("order" in found and found["order"].conclusion == "explained"):
        with team.sessions() as session:
            invoice = _invoice(session, state["case_id"])
        action, advice = _query_to_vendor(report, invoice), "approve"
    else:
        doubts = state["reading_problems"] or any(map(confirmed, found))
        advice = "check" if doubts else "approve"
    return {"action": action.model_dump(mode="json"), "recommendation": advice}


def second_opinion(state: CaseState, team: Team, model: Meter) -> Update:
    action = ActionAdapter.validate_python(state["action"])
    with team.sessions() as session:
        case = session.get_one(Case, state["case_id"])
        document, invoice = load_document(case), _invoice(session, case.id)
        records = our_records(session, invoice)
    if team.has_reviewer:
        verdict = review(model, document, records, action, invoice)
    else:
        verdict = Verdict(agrees=True, reason="The Reviewer was switched off.")
    with team.sessions.begin() as session:
        record_review(session, action, verdict.agrees, verdict.reason, team.clock())
    return {"verdict": verdict.model_dump()}


def send_back(state: CaseState, team: Team, model: Meter) -> Update:
    return {
        "sent_back": True,
        "replans": state["replans"] + 1,
        "feedback": state["verdict"]["reason"],
    }


def carry_out(state: CaseState, team: Team, model: Meter) -> Update:
    """Executor: tries the action. The policy gate decides whether it runs or waits."""
    action, now = ActionAdapter.validate_python(state["action"]), team.clock()
    with team.sessions.begin() as session:
        save_summary(session, state)
        try:
            execute(session, action, now, state.get("approval_id"))
        except AlreadyPaid as paid:
            return {"outcome": "handed_over", "reason": str(paid)}
        except ActionBlocked as stopped:  # no approval yet, or it no longer fits the facts
            request_approval(session, action, now)
            return {"outcome": "waiting", "reason": str(stopped), "approval_id": None}
    if isinstance(action, EmailVendor):
        return {"outcome": "emailed", "reason": "The question was sent to the vendor."}
    return {"outcome": "paid", "reason": "The payment was scheduled in the mock ledger."}


def wait(state: CaseState, team: Team, model: Meter) -> Update:
    """Stops here until a person answers. Runs again from the top on resume, so it only waits."""
    answer = interrupt({"case_id": state["case_id"], "reason": state["reason"]})
    match answer["decision"]:
        case "approved":
            return {
                "answer": answer,
                "approval_id": answer["approval_id"],
                "action": answer["action"],
            }
        case "rejected":
            return {"answer": answer, "outcome": "rejected", "reason": answer["reason"]}
        case _:
            return {"answer": answer}


def answer_question(state: CaseState, team: Team, model: Meter) -> Update:
    """The person asked something. The Investigator answers, and the approval stays open."""
    report = MatchReport.model_validate(state["report"])
    assert report.vendor_id is not None
    question = Step(kind="vendor", question=state["answer"]["question"])
    issues = [line for lines in find_issues(report, []).values() for line in lines]
    # A question gets its own small allowance, so a case that hit its limit can still answer.
    own = Meter(team.model, NOTHING_YET)
    try:
        finding = investigate(
            team.sessions, own, state["case_id"], report.vendor_id, question, issues
        )
    except ModelUnavailable as error:
        finding = Finding(
            kind="question",
            question=question.question,
            conclusion="unclear",
            evidence=[],
            summary=f"The AI model did not respond: {error}",
            tools_used=[],
        )
    finding = finding.model_copy(update={"kind": f"question {state['questions'] + 1}"})
    model.include(own.usage)
    update: Update = {
        "findings": [*state["findings"], finding.model_dump()],
        "questions": state["questions"] + 1,
    }
    with team.sessions.begin() as session:
        save_summary(session, {**state, **update})  # type: ignore[typeddict-item]
        audit(
            session,
            team.clock(),
            "investigator",
            "answered",
            state["case_id"],
            **finding.model_dump(),
        )
    return update


def hand_over(state: CaseState, team: Team, model: Meter) -> Update:
    give_to_person(team, state["case_id"], state["reason"], state)
    return {}


# --- helpers -----------------------------------------------------------------


def _invoice(session: Session, case_id: int) -> InvoiceData:
    return InvoiceData.model_validate(session.get_one(Case, case_id).invoice)


def our_records(session: Session, invoice: InvoiceData) -> dict[str, Any]:
    vendor = session.scalar(select(Vendor).where(Vendor.tax_id == invoice.vendor_tax_id))
    po = session.scalar(select(PurchaseOrder).where(PurchaseOrder.number == invoice.po_number))
    received = session.scalars(select(Receipt).where(Receipt.po_id == po.id)).all() if po else []
    return {
        "vendor": {
            "id": vendor.id,
            "name": vendor.name,
            "tax_id": vendor.tax_id,
            "bank_account": vendor.bank_account,
        }
        if vendor
        else None,
        "order": {"number": po.number, "vendor_id": po.vendor_id, "lines": po.lines}
        if po
        else None,
        "delivered": [r.lines for r in received],
    }


def _query_to_vendor(report: MatchReport, invoice: InvoiceData) -> EmailVendor:
    """Written from a template. A person still reads it before it goes anywhere."""
    assert report.proposal is not None and report.vendor_id is not None
    points = "\n".join(f"- {problem}" for problem in report.problems)
    return EmailVendor(
        case_id=report.proposal.case_id,
        vendor_id=report.vendor_id,
        subject=f"Question about invoice {invoice.invoice_number}",
        body=(
            f"Hello,\n\nBefore we can pay invoice {invoice.invoice_number}, we need your help "
            f"with the following:\n\n{points}\n\nPlease send a corrected invoice, or tell us if "
            "we have something wrong.\n\nThank you"
        ),
    )


def save_summary(session: Session, state: CaseState) -> None:
    session.get_one(Case, state["case_id"]).summary = {
        key: state.get(key) for key in ("recommendation", "findings", "verdict", "usage")
    }


def give_to_person(team: Team, case_id: int, reason: str, state: CaseState) -> None:
    with team.sessions.begin() as session:
        case = session.get_one(Case, case_id)
        case.status = "needs_you"
        case.summary = {
            "recommendation": "check",
            "handed_over": reason,
            "findings": state.get("findings", []),
            "usage": state.get("usage"),
        }
        audit(session, team.clock(), "system", "handed_over", case_id, reason=reason)


# --- the graph ---------------------------------------------------------------


def _or_hand_over(next_node: str) -> Callable[[CaseState], str]:
    return lambda state: "hand_over" if state.get("outcome") == "handed_over" else next_node


def after_plan(state: CaseState) -> str:
    if state.get("outcome") == "handed_over":
        return "hand_over"
    return "investigate" if state["steps"] else "propose"


def after_work(state: CaseState) -> str:
    if state.get("outcome") == "handed_over":
        return "hand_over"
    if state["reread_done"] and not state["findings"]:
        return "match"  # the facts may have changed, so match and plan again
    if state["steps"]:
        return "investigate"
    unclear = any(f["conclusion"] == "unclear" for f in state["findings"])
    return "replan" if unclear and state["replans"] < MAX_REPLANS else "propose"


def after_review(state: CaseState) -> str:
    if state.get("outcome") == "handed_over":
        return "hand_over"
    if state["verdict"]["agrees"] or state["sent_back"] or state["replans"] >= MAX_REPLANS:
        return "execute"
    return "send_back"


def after_execute(state: CaseState) -> str:
    return {"handed_over": "hand_over", "waiting": "wait"}.get(state["outcome"], END)


def after_wait(state: CaseState) -> str:
    return {"approved": "execute", "rejected": END}.get(state["answer"]["decision"], "answer")


def build_graph(
    saver: BaseCheckpointSaver[Any],
) -> CompiledStateGraph[CaseState, Team, CaseState, CaseState]:
    graph = StateGraph(CaseState, context_schema=Team)
    nodes: dict[str, Node] = {
        "read": read,
        "match": match,
        "plan": plan,
        "investigate": work,
        "replan": replan,
        "propose": propose,
        "review": second_opinion,
        "send_back": send_back,
        "execute": carry_out,
        "wait": wait,
        "answer": answer_question,
        "hand_over": hand_over,
    }
    for name, node in nodes.items():
        graph.add_node(name, guarded(node))
    graph.add_edge(START, "read")
    graph.add_conditional_edges("read", _or_hand_over("match"), ["match", "hand_over"])
    graph.add_conditional_edges("match", _or_hand_over("plan"), ["plan", "hand_over"])
    graph.add_conditional_edges("plan", after_plan, ["investigate", "propose", "hand_over"])
    graph.add_conditional_edges(
        "investigate", after_work, ["investigate", "match", "replan", "propose", "hand_over"]
    )
    graph.add_edge("replan", "plan")
    graph.add_edge("propose", "review")
    graph.add_conditional_edges("review", after_review, ["execute", "send_back", "hand_over"])
    graph.add_edge("send_back", "plan")
    graph.add_conditional_edges("execute", after_execute, ["wait", "hand_over", END])
    graph.add_conditional_edges("wait", after_wait, ["execute", "answer", END])
    graph.add_edge("answer", "wait")
    graph.add_edge("hand_over", END)
    return graph.compile(checkpointer=saver)
