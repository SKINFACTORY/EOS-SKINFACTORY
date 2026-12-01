from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, insert, select

from eos_api.models import Base, Conversation, Message

CORE_DIR = Path(__file__).resolve().parents[1]


def run_alembic(database_url: str, *arguments: str) -> None:
    environment = os.environ.copy()
    environment["EOS_DATABASE_URL"] = database_url
    subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=CORE_DIR,
        env=environment,
        check=True,
        capture_output=True,
        text=True,
    )


def test_initial_migration_matches_current_models(tmp_path: Path) -> None:
    database_path = tmp_path / "fresh.sqlite"
    database_url = f"sqlite+aiosqlite:///{database_path}"

    run_alembic(database_url, "upgrade", "head")
    run_alembic(database_url, "upgrade", "head")

    with create_engine(f"sqlite:///{database_path}").connect() as connection:
        differences = compare_metadata(
            MigrationContext.configure(connection), Base.metadata
        )

    assert differences == []


def test_existing_schema_can_be_stamped_without_losing_data(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "existing.sqlite"
    database_url = f"sqlite+aiosqlite:///{database_path}"
    conversation_id = uuid4()
    message_id = uuid4()

    with create_engine(f"sqlite:///{database_path}").begin() as connection:
        Base.metadata.create_all(connection)
        connection.execute(insert(Conversation.__table__).values(id=conversation_id))
        connection.execute(
            insert(Message.__table__).values(
                id=message_id,
                conversation_id=conversation_id,
                position=0,
                role="user",
                content="Conservar este mensaje",
            )
        )

    run_alembic(database_url, "stamp", "0001")
    run_alembic(database_url, "upgrade", "head")
    run_alembic(database_url, "upgrade", "head")

    with create_engine(f"sqlite:///{database_path}").connect() as connection:
        message = connection.execute(
            select(Message.__table__).where(Message.id == message_id)
        ).one()
        revision = connection.exec_driver_sql(
            "SELECT version_num FROM alembic_version"
        ).scalar_one()

    assert message.content == "Conservar este mensaje"
    assert revision == "0001"
