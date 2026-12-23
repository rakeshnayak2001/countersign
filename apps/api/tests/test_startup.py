from concurrent.futures import ThreadPoolExecutor

import pytest
from langgraph.checkpoint.postgres import PostgresSaver
from sqlalchemy import create_engine, make_url, text

from countersign.config import settings


@pytest.fixture
def empty_database():
    """A brand-new database, as on the first deployment."""
    url = make_url(settings.database_url).set(database="countersign_first_start")
    admin = create_engine(settings.database_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"DROP DATABASE IF EXISTS {url.database} WITH (FORCE)"))
        connection.execute(text(f"CREATE DATABASE {url.database}"))
        yield url
        connection.execute(text(f"DROP DATABASE {url.database} WITH (FORCE)"))
    admin.dispose()


def test_servers_starting_together_on_an_empty_database(empty_database, monkeypatch):
    """They once waited for each other forever: an index build waits for every open query,
    including the queries of servers waiting for their turn."""
    from countersign import db, main

    engine = create_engine(empty_database, connect_args={"options": "-c statement_timeout=15000"})
    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setattr(db, "engine", engine)
    address = empty_database.set(drivername="postgresql").render_as_string(hide_password=False)

    def start(_):
        with PostgresSaver.from_conn_string(address) as saver:
            saver.conn.execute("set statement_timeout = 15000")
            main.prepare_database(saver)

    with ThreadPoolExecutor(5) as pool:
        list(pool.map(start, range(5)))
    with engine.connect() as connection:
        assert connection.scalar(text("select count(*) from cases")) == 0
        assert connection.scalar(text("select count(*) from checkpoints")) == 0
    engine.dispose()
