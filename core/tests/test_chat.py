import asyncio
import json
from collections.abc import Iterator
from typing import Any
from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from eos_api.config import Settings
from eos_api.main import create_app
from eos_api.models import Base


@pytest.fixture
def client() -> Iterator[TestClient]:
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def create_tables() -> None:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    asyncio.run(create_tables())

    ollama_requests: list[dict[str, Any]] = []

    def ollama_handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.read())
        ollama_requests.append(payload)
        return httpx.Response(
            200,
            json={"message": {"role": "assistant", "content": "Respuesta de EOS"}},
        )

    ollama_client = httpx.AsyncClient(
        transport=httpx.MockTransport(ollama_handler),
    )
    application = create_app(
        Settings(
            database_url="sqlite+aiosqlite://",
            ollama_base_url="http://ollama.test",
            ollama_model="test-model",
        ),
        session_factory=session_factory,
        ollama_client=ollama_client,
    )
    with TestClient(application) as test_client:
        test_client.app.state.ollama_requests = ollama_requests
        yield test_client

    asyncio.run(ollama_client.aclose())
    asyncio.run(engine.dispose())


def test_chat_creates_and_persists_conversation(client: TestClient) -> None:
    response = client.post("/api/chat", json={"message": "Hola"})

    assert response.status_code == 200
    result = response.json()
    conversation_id = UUID(result["conversation_id"])
    assert result["answer"] == "Respuesta de EOS"

    history = client.get(f"/api/conversations/{conversation_id}/messages")
    assert history.status_code == 200
    assert [message["role"] for message in history.json()] == ["user", "assistant"]
    assert history.json()[0]["content"] == "Hola"


def test_chat_sends_previous_messages_as_context(client: TestClient) -> None:
    first = client.post("/api/chat", json={"message": "Recuerda EOS"})
    conversation_id = first.json()["conversation_id"]

    second = client.post(
        "/api/chat",
        json={"message": "¿Qué debes recordar?", "conversation_id": conversation_id},
    )

    assert second.status_code == 200
    requests = client.app.state.ollama_requests
    assert requests[1]["messages"] == [
        {"role": "user", "content": "Recuerda EOS"},
        {"role": "assistant", "content": "Respuesta de EOS"},
        {"role": "user", "content": "¿Qué debes recordar?"},
    ]
    history = client.get(f"/api/conversations/{conversation_id}/messages").json()
    assert [message["role"] for message in history] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]


def test_chat_rejects_blank_messages(client: TestClient) -> None:
    response = client.post("/api/chat", json={"message": "   "})

    assert response.status_code == 422


def test_chat_rejects_unknown_conversation(client: TestClient) -> None:
    response = client.post(
        "/api/chat",
        json={
            "message": "Hola",
            "conversation_id": "00000000-0000-0000-0000-000000000001",
        },
    )

    assert response.status_code == 404


def test_health_checks_database(client: TestClient) -> None:
    response = client.get("/healthz")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
