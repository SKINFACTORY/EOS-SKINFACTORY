from __future__ import annotations

import asyncio
import sys
from typing import Any

from alembic.config import Config
from sqlalchemy import UniqueConstraint, inspect
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.sql.elements import ClauseElement

from alembic import command
from eos_api.config import Settings
from eos_api.models import Base


class SchemaMismatchError(RuntimeError):
    pass


def _normalize_sql(value: str | None) -> str | None:
    if value is None:
        return None
    normalized = " ".join(value.strip().lower().split())
    while normalized.startswith("(") and normalized.endswith(")"):
        normalized = normalized[1:-1].strip()
    return normalized


def _server_default(column: Any, dialect: Any) -> str | None:
    if column.server_default is None:
        return None
    expression = column.server_default.arg
    if isinstance(expression, ClauseElement):
        rendered = str(expression.compile(dialect=dialect))
    else:
        rendered = str(expression)
    return _normalize_sql(rendered)


def validate_existing_schema(connection: Connection) -> None:
    inspector = inspect(connection)
    actual_tables = set(inspector.get_table_names())
    expected_tables = {"conversations", "messages"}
    mismatches: list[str] = []

    if "alembic_version" in actual_tables:
        mismatches.append(
            "alembic_version already exists; use the normal Alembic upgrade path"
        )

    actual_application_tables = actual_tables - {"alembic_version"}
    for table_name in sorted(expected_tables - actual_application_tables):
        mismatches.append(f"missing table {table_name}")
    for table_name in sorted(actual_application_tables - expected_tables):
        mismatches.append(f"unexpected table {table_name}")

    for table_name in sorted(expected_tables & actual_application_tables):
        expected_table = Base.metadata.tables[table_name]
        actual_columns = {
            column["name"]: column for column in inspector.get_columns(table_name)
        }
        expected_column_names = set(expected_table.columns.keys())
        for column_name in sorted(expected_column_names - actual_columns.keys()):
            mismatches.append(f"missing column {table_name}.{column_name}")
        for column_name in sorted(actual_columns.keys() - expected_column_names):
            mismatches.append(f"unexpected column {table_name}.{column_name}")

        for column_name in sorted(expected_column_names & actual_columns.keys()):
            expected_column = expected_table.columns[column_name]
            actual_column = actual_columns[column_name]
            expected_type = str(
                expected_column.type.compile(dialect=connection.dialect)
            ).lower()
            actual_type = str(
                actual_column["type"].compile(dialect=connection.dialect)
            ).lower()
            if expected_type != actual_type:
                mismatches.append(
                    f"type mismatch for {table_name}.{column_name}: "
                    f"expected {expected_type}, found {actual_type}"
                )
            if expected_column.nullable != actual_column["nullable"]:
                mismatches.append(
                    f"nullability mismatch for {table_name}.{column_name}"
                )
            expected_default = _server_default(expected_column, connection.dialect)
            actual_default = _normalize_sql(actual_column["default"])
            if expected_default != actual_default:
                mismatches.append(
                    f"server default mismatch for {table_name}.{column_name}"
                )

        expected_primary_key = tuple(
            column.name for column in expected_table.primary_key.columns
        )
        actual_primary_key = tuple(
            inspector.get_pk_constraint(table_name).get("constrained_columns") or ()
        )
        if expected_primary_key != actual_primary_key:
            mismatches.append(f"primary key mismatch for {table_name}")

        expected_unique_constraints = {
            tuple(column.name for column in constraint.columns)
            for constraint in expected_table.constraints
            if isinstance(constraint, UniqueConstraint)
        }
        actual_unique_constraints = {
            tuple(constraint["column_names"])
            for constraint in inspector.get_unique_constraints(table_name)
            if constraint["column_names"] is not None
        }
        if expected_unique_constraints != actual_unique_constraints:
            mismatches.append(f"unique constraints mismatch for {table_name}")

        expected_foreign_keys = {
            (
                tuple(element.parent.name for element in constraint.elements),
                constraint.referred_table.name,
                tuple(element.column.name for element in constraint.elements),
                (constraint.ondelete or "").upper(),
            )
            for constraint in expected_table.foreign_key_constraints
        }
        actual_foreign_keys = {
            (
                tuple(foreign_key["constrained_columns"] or ()),
                foreign_key["referred_table"],
                tuple(foreign_key["referred_columns"] or ()),
                (foreign_key.get("options", {}).get("ondelete") or "").upper(),
            )
            for foreign_key in inspector.get_foreign_keys(table_name)
        }
        if expected_foreign_keys != actual_foreign_keys:
            mismatches.append(f"foreign keys mismatch for {table_name}")

    if mismatches:
        raise SchemaMismatchError("; ".join(mismatches))


async def _validate_database() -> None:
    engine = create_async_engine(Settings().database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(validate_existing_schema)
    finally:
        await engine.dispose()


def main() -> None:
    try:
        asyncio.run(_validate_database())
    except SchemaMismatchError as error:
        sys.stderr.write(f"Schema adoption refused; no revision was stamped: {error}\n")
        raise SystemExit(1) from error

    command.stamp(Config("alembic.ini"), "0001")
    sys.stdout.write("Schema matches revision 0001; revision stamped.\n")


if __name__ == "__main__":
    main()
