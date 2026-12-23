from typing import Annotated

from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from countersign.db import get_session
from countersign.policy import Policy, load_policy

app = FastAPI(title="Countersign")


@app.get("/health")
def health(session: Annotated[Session, Depends(get_session)]) -> dict[str, str]:
    session.execute(text("select 1"))
    return {"status": "ok", "policy_version": load_policy().version}


@app.get("/policy")
def policy() -> Policy:
    """The rules are public on purpose: anyone can see what needs a signature and why."""
    return load_policy()
