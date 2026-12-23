import os
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.orm import Session

from countersign.config import settings

# Tests use their own database, so they can never wipe your development data.
_dev_url = make_url(settings.database_url)
_test_url = _dev_url.set(database=f"{_dev_url.database}_test")
os.environ["COUNTERSIGN_DATABASE_URL"] = _test_url.render_as_string(hide_password=False)
settings.database_url = os.environ["COUNTERSIGN_DATABASE_URL"]


@pytest.fixture(scope="session")
def migrated() -> None:
    admin = create_engine(_dev_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f'DROP DATABASE IF EXISTS "{_test_url.database}" WITH (FORCE)'))
        connection.execute(text(f'CREATE DATABASE "{_test_url.database}"'))
    admin.dispose()
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture
def session(migrated: None) -> Iterator[Session]:
    """A session whose work is rolled back after the test."""
    from countersign.db import engine

    with engine.connect() as connection:
        outer = connection.begin()
        with Session(
            connection, expire_on_commit=False, join_transaction_mode="create_savepoint"
        ) as session:
            yield session
        outer.rollback()


@pytest.fixture
def committed(migrated: None) -> Iterator[None]:
    """For tests that need real commits. Everything is emptied afterwards."""
    from countersign.db import engine

    yield
    with engine.begin() as connection:
        connection.execute(text("alter table audit_events disable trigger user"))
        connection.execute(
            text("truncate cases, vendors, audit_events, spend restart identity cascade")
        )
        connection.execute(text("alter table audit_events enable trigger user"))
