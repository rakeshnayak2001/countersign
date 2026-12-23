"""The web API. It only passes requests to the desk, which goes through the policy gate."""

import asyncio
import json
import logging
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any

from alembic import command
from alembic.config import Config
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from countersign import demo, views
from countersign.agents.graph import Team
from countersign.config import settings
from countersign.db import SessionLocal, engine, get_session
from countersign.desk import Desk, NotReady
from countersign.limits import HourlyLimit
from countersign.llm import ModelUnavailable, default_model
from countersign.models import Approval, Case
from countersign.policy import Policy, load_policy
from countersign.schemas import ActionAdapter
from countersign.service import ActionBlocked
from countersign.synth.scripted import scripted_model

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
VISITOR = "demo visitor"  # there is no login, so nobody can sign as someone else
logger = logging.getLogger(__name__)


def now() -> datetime:
    return datetime.now(UTC)


def prepare_database(saver: PostgresSaver) -> None:
    """Creates or updates the tables, one server at a time.

    Servers ask for the lock again and again instead of waiting inside one query. Building an
    index waits for every running query, so a waiting query would block the server it waits for.
    """
    for _ in range(300):
        with engine.begin() as connection:
            if connection.scalar(text("select pg_try_advisory_xact_lock(4823)")):
                config = Config(ROOT / "alembic.ini")
                config.set_main_option("script_location", str(ROOT / "migrations"))
                command.upgrade(config, "head")
                saver.setup()
                return
        time.sleep(0.2)
    raise RuntimeError("another server has been preparing the database for over a minute")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    pool: ConnectionPool[Any] = ConnectionPool(
        settings.database_url.replace("+psycopg", ""),
        max_size=5,
        open=True,
        kwargs={"autocommit": True, "prepare_threshold": None, "row_factory": dict_row},
    )
    saver = PostgresSaver(pool)
    await run_in_threadpool(prepare_database, saver)
    try:
        model, name = default_model(), settings.gemini_model
    except ModelUnavailable:
        truth = demo.known_answers(SessionLocal)
        model, name = scripted_model(truth, settings.demo_step_seconds), "scripted"
    app.state.desk = Desk(Team(sessions=SessionLocal, model=model, clock=now), saver)
    app.state.model_name = name
    app.state.limits = HourlyLimit()
    await run_in_threadpool(demo.reset_if_old, SessionLocal, now())
    recovering = asyncio.create_task(run_in_threadpool(app.state.desk.recover))
    yield
    await recovering
    pool.close()


app = FastAPI(title="Countersign", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.web_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["content-type"],
)

Db = Annotated[Session, Depends(get_session)]


@app.exception_handler(ActionBlocked)
@app.exception_handler(NotReady)
def refused(_: Request, error: Exception) -> JSONResponse:
    return JSONResponse({"detail": str(error)}, status_code=409)


def desk(request: Request) -> Desk:
    found: Desk = request.app.state.desk
    return found


TheDesk = Annotated[Desk, Depends(desk)]


def limited(kind: str) -> Callable[[Request], None]:
    def check(request: Request) -> None:
        limit = settings.runs_per_hour if kind == "run" else settings.changes_per_hour
        request.app.state.limits.check(request, kind, limit)

    return check


def while_working(status: str, work: Callable[..., Any], *args: Any) -> StreamingResponse:
    """Answers at once, and keeps the request open until the work is done.

    Serverless hosts may freeze a process after its last response, so work left running in
    the background could stop halfway. The body is JSON followed by spaces, which is valid JSON.
    """

    async def body() -> AsyncIterator[str]:
        yield json.dumps({"status": status})
        task = asyncio.create_task(run_in_threadpool(work, *args))
        while not (await asyncio.wait({task}, timeout=5))[0]:
            yield " "
        if error := task.exception():  # already saved with the case, so only log it here
            logger.error("work on a case failed", exc_info=error)

    return StreamingResponse(body(), media_type="application/json", status_code=202)


def find(session: Session, case_id: int) -> Case:
    case = session.get(Case, case_id)
    if case is None:
        raise HTTPException(404, "There is no such case.")
    return case


@app.get("/health")
def health(session: Db) -> dict[str, str]:
    session.execute(text("select 1"))
    return {"status": "ok", "policy_version": load_policy().version}


@app.get("/meta")
def meta(request: Request) -> dict[str, Any]:
    return {"model": request.app.state.model_name, "policy_version": load_policy().version}


@app.get("/policy")
def policy() -> Policy:
    """The rules are public on purpose: anyone can see what needs a signature and why."""
    return load_policy()


@app.get("/results")
def results() -> dict[str, Any]:
    """Only measurements that were really made. A missing file means it was not measured."""
    return {
        path.stem: json.loads(path.read_text(encoding="utf-8"))
        for path in sorted(RESULTS.glob("*.json"))
    }


@app.get("/cases")
def cases(session: Db) -> list[dict[str, Any]]:
    return [views.case_row(session, c) for c in session.scalars(select(Case).order_by(Case.id))]


@app.get("/cases/{case_id}")
def case(case_id: int, session: Db) -> dict[str, Any]:
    return views.case_detail(session, find(session, case_id))


@app.get("/cases/{case_id}/page.png")
def page(case_id: int, session: Db) -> Response:
    document = find(session, case_id).document
    if document is None:
        raise HTTPException(404, "This case has no document.")
    return Response(
        views.page_image(document),
        media_type="image/png",
        headers={"cache-control": "private, max-age=300"},
    )


@app.get("/cases/{case_id}/events")
def events(case_id: int, session: Db) -> list[dict[str, Any]]:
    find(session, case_id)
    return views.events(session, case_id)


@app.get("/cases/{case_id}/live")
async def live(case_id: int, request: Request) -> StreamingResponse:
    """Server-Sent Events: each new step, then 'settled' when the agents stop."""

    def look(after: int) -> tuple[list[dict[str, Any]], str]:
        with SessionLocal() as session:
            status = find(session, case_id).status  # read first, so no final event is missed
            session.rollback()
            return views.events(session, case_id, after), status

    async def stream() -> AsyncIterator[str]:
        last = int(request.query_params.get("after", "0"))
        for _ in range(600):  # five minutes at most
            if await request.is_disconnected():
                return
            new, status = await run_in_threadpool(look, last)
            for event in new:
                last = event["id"]
                yield f"data: {json.dumps(event)}\n\n"
            if status != "working":
                yield f"event: settled\ndata: {json.dumps({'status': status})}\n\n"
                return
            yield ": waiting\n\n"
            await asyncio.sleep(0.5)

    if not request.query_params.get("after", "0").isdigit():
        raise HTTPException(422, "after must be a number")
    await run_in_threadpool(look, 0)  # a missing case should be a 404, not a broken stream
    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={"cache-control": "no-cache", "x-accel-buffering": "no"},
    )


@app.post("/cases/{case_id}/run", status_code=202, dependencies=[Depends(limited("run"))])
def run(case_id: int, session: Db, team: TheDesk) -> StreamingResponse:
    find(session, case_id)
    busy = session.scalar(select(func.count()).select_from(Case).where(Case.status == "working"))
    session.rollback()
    if (busy or 0) >= 3:
        raise HTTPException(429, "The agents are busy with three other cases. Try again soon.")
    team.claim(case_id)
    return while_working("working", team.work, case_id)


class Shape(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Approve(Shape):
    reason: str = Field("", max_length=500)
    verified: bool = False
    amount: int | None = Field(None, gt=0)
    subject: str | None = Field(None, min_length=1, max_length=200)
    body: str | None = Field(None, min_length=1, max_length=5000)


class Reject(Shape):
    reason: str = Field(max_length=500)


class Ask(Shape):
    question: str = Field(max_length=300)


@app.post("/approvals/{approval_id}/approve", dependencies=[Depends(limited("change"))])
def approve(approval_id: int, given: Approve, session: Db, team: TheDesk) -> StreamingResponse:
    approval = session.get(Approval, approval_id)
    if approval is None:
        raise HTTPException(404, "There is no such approval.")
    changes = given.model_dump(include={"amount", "subject", "body"}, exclude_none=True)
    unknown = set(changes) - set(approval.action)
    if unknown:
        raise HTTPException(422, f"This action has no {', '.join(sorted(unknown))}.")
    edited = ActionAdapter.validate_python({**approval.action, **changes})
    changed = edited.model_dump(mode="json") != approval.action
    session.rollback()
    case_id = team.approve(
        approval_id,
        VISITOR,
        reason=given.reason,
        verified=given.verified,
        edited=edited if changed else None,
    )
    return while_working("approved", team.resume, case_id)


@app.post("/approvals/{approval_id}/reject", dependencies=[Depends(limited("change"))])
def reject(approval_id: int, given: Reject, team: TheDesk) -> dict[str, str]:
    team.reject(approval_id, VISITOR, given.reason)
    return {"status": "rejected"}


@app.post("/approvals/{approval_id}/ask", dependencies=[Depends(limited("run"))])
def ask(approval_id: int, given: Ask, team: TheDesk) -> StreamingResponse:
    case_id = team.ask(approval_id, VISITOR, given.question)
    return while_working("working", team.answer, case_id, given.question.strip())


@app.post("/reset", dependencies=[Depends(limited("run"))])
def reset() -> dict[str, str]:
    with SessionLocal.begin() as session:
        session.execute(text("select pg_advisory_xact_lock(4822)"))
        if session.scalar(select(Case.id).where(Case.status == "working").limit(1)):
            raise HTTPException(409, "The agents are still working. Try again in a moment.")
        demo.reset(session, now())
    return {"status": "reset"}
