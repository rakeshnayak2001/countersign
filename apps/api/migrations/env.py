from alembic import context

from countersign.db import engine
from countersign.models import Base


def ours(obj: object, name: str | None, kind: str, *_: object) -> bool:
    """LangGraph creates and upgrades its own checkpoint tables."""
    return not (kind == "table" and (name or "").startswith("checkpoint"))


with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata, include_object=ours)
    with context.begin_transaction():
        context.run_migrations()
