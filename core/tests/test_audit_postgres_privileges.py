import os

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


@pytest.mark.asyncio
async def test_runtime_role_cannot_update_or_delete_audit_rows() -> None:
    database_url = os.environ.get("EOS_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("EOS_TEST_DATABASE_URL is not configured")

    engine = create_async_engine(database_url)
    async with engine.connect() as connection:
        current_user, is_superuser, can_insert, can_update, can_delete = (
            await connection.execute(
                text(
                    """
                    SELECT current_user,
                           rolsuper,
                           has_table_privilege(current_user, 'audit_logs', 'INSERT'),
                           has_table_privilege(current_user, 'audit_logs', 'UPDATE'),
                           has_table_privilege(current_user, 'audit_logs', 'DELETE')
                    FROM pg_roles
                    WHERE rolname = current_user
                    """
                )
            )
        ).one()
        vector_enabled = await connection.scalar(
            text("SELECT EXISTS (SELECT 1 FROM pg_extension WHERE extname = 'vector')")
        )
        embedding_type = await connection.scalar(
            text(
                """
                SELECT udt_name FROM information_schema.columns
                WHERE table_name = 'semantic_memories' AND column_name = 'embedding'
                """
            )
        )

    await engine.dispose()
    assert current_user == "eos_app"
    assert is_superuser is False
    assert can_insert is True
    assert can_update is False
    assert can_delete is False
    assert vector_enabled is True
    assert embedding_type == "vector"
