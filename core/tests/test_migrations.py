from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, select

from eos_api.models import Base, Message

CORE_DIR = Path(__file__).resolve().parents[1]


def run_command(
    database_url: str, *arguments: str, check: bool = True
) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["EOS_DATABASE_URL"] = database_url
    environment["EOS_MIGRATION_DATABASE_URL"] = database_url
    environment["PYTHONPATH"] = os.pathsep.join(
        [str(CORE_DIR / "src"), environment.get("PYTHONPATH", "")]
    )
    return subprocess.run(
        [sys.executable, "-m", "alembic", *arguments],
        cwd=CORE_DIR,
        env=environment,
        check=check,
        capture_output=True,
        text=True,
    )


def run_alembic(database_url: str, *arguments: str) -> None:
    run_command(database_url, *arguments)


def run_adoption(database_url: str) -> subprocess.CompletedProcess[str]:
    environment = os.environ.copy()
    environment["EOS_DATABASE_URL"] = database_url
    environment["PYTHONPATH"] = os.pathsep.join(
        [str(CORE_DIR / "src"), environment.get("PYTHONPATH", "")]
    )
    return subprocess.run(
        [sys.executable, "-m", "eos_api.schema_adoption"],
        cwd=CORE_DIR,
        env=environment,
        check=False,
        capture_output=True,
        text=True,
    )


def create_manual_legacy_schema(database_path: Path, *, partial: bool = False) -> None:
    with create_engine(f"sqlite:///{database_path}").begin() as connection:
        connection.exec_driver_sql(
            """
            CREATE TABLE conversations (
                id CHAR(32) NOT NULL PRIMARY KEY,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL
            )
            """
        )
        if partial:
            connection.exec_driver_sql(
                """
                CREATE TABLE messages (
                    id CHAR(32) NOT NULL PRIMARY KEY,
                    conversation_id CHAR(32) NOT NULL,
                    position TEXT NOT NULL,
                    role VARCHAR(16) NOT NULL,
                    created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
                    UNIQUE (conversation_id, position),
                    FOREIGN KEY (conversation_id)
                        REFERENCES conversations (id) ON DELETE CASCADE
                )
                """
            )
            return

        connection.exec_driver_sql(
            """
            CREATE TABLE messages (
                id CHAR(32) NOT NULL PRIMARY KEY,
                conversation_id CHAR(32) NOT NULL,
                position INTEGER NOT NULL,
                role VARCHAR(16) NOT NULL,
                content TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
                UNIQUE (conversation_id, position),
                FOREIGN KEY (conversation_id)
                    REFERENCES conversations (id) ON DELETE CASCADE
            )
            """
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

    create_manual_legacy_schema(database_path)
    with create_engine(f"sqlite:///{database_path}").begin() as connection:
        connection.exec_driver_sql(
            "INSERT INTO conversations (id) VALUES (?)", (conversation_id.hex,)
        )
        connection.exec_driver_sql(
            """
            INSERT INTO messages (id, conversation_id, position, role, content)
            VALUES (?, ?, 0, 'user', 'Conservar este mensaje')
            """,
            (message_id.hex, conversation_id.hex),
        )

    adoption = run_adoption(database_url)
    assert adoption.returncode == 0, adoption.stderr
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
    assert revision == "0005"


def test_schema_adoption_refuses_partial_or_mismatched_schema(
    tmp_path: Path,
) -> None:
    database_path = tmp_path / "partial.sqlite"
    database_url = f"sqlite+aiosqlite:///{database_path}"
    create_manual_legacy_schema(database_path, partial=True)

    adoption = run_adoption(database_url)

    assert adoption.returncode == 1
    assert "Schema adoption refused" in adoption.stderr
    assert "missing column messages.content" in adoption.stderr
    assert "type mismatch for messages.position" in adoption.stderr
    with create_engine(f"sqlite:///{database_path}").connect() as connection:
        assert "alembic_version" not in inspect(connection).get_table_names()
