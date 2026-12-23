"""The desk: starts cases, takes a person's decision, and picks up after a crash.

The decision is saved first and the graph resumes second. If the server dies in between,
`recover` finds the saved decision and carries on. Nothing is paid twice, because the
executor is safe to repeat.
"""

import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, cast

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.errors import GraphRecursionError
from langgraph.types import Command
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from countersign import service
from countersign.agents.budget import NOTHING_YET
from countersign.agents.graph import CaseState, Team, build_graph, give_to_person
from countersign.config import settings
from countersign.models import Approval, Case, Spend
from countersign.schemas import Action
from countersign.service import ActionBlocked

MAX_GRAPH_STEPS = 60
MAX_QUESTIONS = 5
logger = logging.getLogger(__name__)


class NotReady(Exception):
    """The case cannot be worked on now. The message is safe to show."""


class Desk:
    def __init__(self, team: Team, saver: BaseCheckpointSaver[Any]) -> None:
        self.team = team
        self.graph = build_graph(saver)

    # --- starting ------------------------------------------------------------

    def run(self, case_id: int) -> CaseState:
        """Works a case until it is finished, waiting for approval or handed to a person."""
        self.claim(case_id)
        return self.work(case_id)

    def claim(self, case_id: int) -> None:
        with self._only_worker(case_id), self.team.sessions.begin() as session:
            case = session.get(Case, case_id, with_for_update=True, populate_existing=True)
            if case is None or case.status not in ("new", "needs_you"):
                raise NotReady(f"Case {case_id} is {case.status if case else 'missing'}.")
            if self._today(session) >= settings.daily_cost_usd:
                raise NotReady("Today's AI budget is used up. Please come back tomorrow.")
            case.status, case.thread_id, case.summary = "working", str(uuid.uuid4()), None

    def work(self, case_id: int) -> CaseState:
        start: CaseState = {
            "case_id": case_id,
            "usage": NOTHING_YET,
            "reading_problems": [],
            "reread_done": False,
            "steps": [],
            "findings": [],
            "replans": 0,
            "feedback": None,
            "sent_back": False,
            "approval_id": None,
            "questions": 0,
        }
        return self._go(case_id, start)

    # --- a person's decision -------------------------------------------------

    def approve(
        self,
        approval_id: int,
        user: str,
        *,
        reason: str = "",
        verified: bool = False,
        edited: Action | None = None,
    ) -> int:
        """Saves the approval and returns the case id. Call `resume` next."""
        with self.team.sessions.begin() as session:
            approval = service.approve(
                session,
                approval_id,
                user,
                self.team.clock(),
                reason=reason,
                verified=verified,
                edited=edited,
            )
            session.get_one(Case, approval.case_id).status = "working"
            return approval.case_id

    def reject(self, approval_id: int, user: str, reason: str) -> int:
        with self.team.sessions.begin() as session:
            case_id = service.reject(session, approval_id, user, reason, self.team.clock()).case_id
        self._go(case_id, Command(resume={"decision": "rejected", "reason": reason}))
        return case_id

    def ask(self, approval_id: int, user: str, question: str) -> int:
        """Saves the question. The approval stays open while the agents look into it."""
        question = question.strip()
        if not 3 <= len(question) <= 300:
            raise ActionBlocked("Ask a question of 3 to 300 characters.")
        with self.team.sessions.begin() as session:
            approval = session.get(Approval, approval_id, with_for_update=True)
            if approval is None or approval.status != "pending":
                raise ActionBlocked("This approval is not open.")
            case = session.get_one(Case, approval.case_id, with_for_update=True)
            if case.status != "needs_you":
                raise ActionBlocked("The agents are still working on this case.")
            state = self.graph.get_state(self._config(case)).values
            if state.get("questions", 0) >= MAX_QUESTIONS:
                raise ActionBlocked("This case has reached its limit of 5 questions.")
            if self._today(session) >= settings.daily_cost_usd:
                raise ActionBlocked("Today's AI budget is used up. You can still decide.")
            case.status = "working"
            service.audit(session, self.team.clock(), user, "asked", case.id, question=question)
            return case.id

    def answer(self, case_id: int, question: str) -> CaseState:
        return self._go(case_id, Command(resume={"decision": "question", "question": question}))

    def resume(self, case_id: int) -> CaseState | None:
        """Carries on from the last saved step, using the decision if there is one."""
        with self.team.sessions() as session:
            case = session.get_one(Case, case_id)
            approval = session.scalar(
                select(Approval)
                .where(Approval.case_id == case_id, Approval.status == "approved")
                .order_by(Approval.id.desc())
                .limit(1)
            )
            config = self._config(case)
        waiting_at = self.graph.get_state(config).next
        if not waiting_at:
            return self.work(case_id)  # it stopped before the first step was saved
        if waiting_at != ("wait",):
            return self._go(case_id, None)
        if approval is None:
            self._reopen(case_id)
            return None
        decision = {"decision": "approved", "approval_id": approval.id, "action": approval.action}
        return self._go(case_id, Command(resume=decision))

    def recover(self) -> list[int]:
        """Run at startup: finishes every case that was being worked on when we stopped."""
        with self.team.sessions() as session:
            stuck = list(session.scalars(select(Case.id).where(Case.status == "working")))
        done = []
        for case_id in stuck:
            try:
                self.resume(case_id)
                done.append(case_id)
            except NotReady:
                continue  # another worker has it
            except Exception:
                logger.exception("could not recover case %s", case_id)
        return done

    # --- internals -----------------------------------------------------------

    def _config(self, case: Case) -> RunnableConfig:
        return {
            "configurable": {"thread_id": case.thread_id or f"none-{case.id}"},
            "recursion_limit": MAX_GRAPH_STEPS,
        }

    def _go(self, case_id: int, given: Any) -> CaseState:
        with self._only_worker(case_id):
            with self.team.sessions() as session:
                config = self._config(session.get_one(Case, case_id))
            before = self._cost(config)
            try:
                state = cast(
                    CaseState,
                    self.graph.invoke(given, config, context=self.team, durability="sync"),
                )
            except GraphRecursionError:
                self._stop(case_id, config, "The agents took too many steps.")
                state = cast(CaseState, self.graph.get_state(config).values)
                state = {**state, "outcome": "handed_over"}
            except Exception:
                self._stop(case_id, config, "Something went wrong inside Countersign.")
                raise
            finally:
                self._record_cost(max(0.0, self._cost(config) - before))
            if state.get("outcome") == "waiting":
                self._reopen(case_id)
            return state

    def _stop(self, case_id: int, config: RunnableConfig, reason: str) -> None:
        state = cast(CaseState, self.graph.get_state(config).values)
        give_to_person(self.team, case_id, reason, state)

    def _reopen(self, case_id: int) -> None:
        with self.team.sessions.begin() as session:
            session.get_one(Case, case_id).status = "needs_you"

    def _cost(self, config: RunnableConfig) -> float:
        usage = self.graph.get_state(config).values.get("usage", NOTHING_YET)
        return float(usage["cost_usd"])

    def _record_cost(self, cost: float) -> None:
        with self.team.sessions.begin() as session:
            day = self.team.clock().date()
            row = insert(Spend).values(day=day, cost_usd=cost)
            session.execute(
                row.on_conflict_do_update(
                    index_elements=[Spend.day], set_={"cost_usd": Spend.cost_usd + cost}
                )
            )

    def _today(self, session: Any) -> float:
        day = self.team.clock().date()
        return float(session.scalar(select(Spend.cost_usd).where(Spend.day == day)) or 0)

    @contextmanager
    def _only_worker(self, case_id: int) -> Iterator[None]:
        """A database lock that disappears by itself if this process dies."""
        with self.team.sessions() as session:
            if not session.scalar(select(func.pg_try_advisory_xact_lock(4821, case_id))):
                raise NotReady("Someone else is working on this case right now.")
            try:
                yield
            finally:
                session.commit()  # writes nothing, only lets go of the lock
