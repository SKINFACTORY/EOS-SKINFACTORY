from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from eos_api.config import Settings
from eos_api.dependencies import get_session
from eos_api.models import Conversation, Message
from eos_api.schemas import (
    ChatRequest,
    ChatResponse,
    MessageResponse,
    OllamaChatResponse,
)

router = APIRouter(prefix="/api")


@router.post("/chat", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    request: Request,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> ChatResponse:
    settings: Settings = request.app.state.settings
    conversation: Conversation | None = None
    history: list[Message] = []

    if payload.conversation_id is not None:
        conversation = await session.get(
            Conversation, payload.conversation_id, with_for_update=True
        )
        if conversation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Conversation not found",
            )
        result = await session.scalars(
            select(Message)
            .where(Message.conversation_id == payload.conversation_id)
            .order_by(Message.position.desc())
            .limit(settings.chat_context_messages)
        )
        history = list(reversed(result.all()))

    messages = [{"role": item.role, "content": item.content} for item in history]
    messages.append({"role": "user", "content": payload.message})
    client: httpx.AsyncClient = request.app.state.ollama_client

    try:
        response = await client.post(
            f"{settings.ollama_base_url.rstrip('/')}/api/chat",
            json={
                "model": settings.ollama_model,
                "messages": messages,
                "stream": False,
            },
            timeout=settings.ollama_timeout_seconds,
        )
        response.raise_for_status()
        ollama_result = OllamaChatResponse.model_validate(response.json())
    except httpx.TimeoutException as error:
        raise HTTPException(
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
            detail="Ollama did not respond before the timeout",
        ) from error
    except httpx.ConnectError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Ollama is unavailable; ensure its model has finished downloading",
        ) from error
    except (httpx.HTTPStatusError, ValidationError, ValueError) as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Ollama returned an invalid response",
        ) from error

    answer = ollama_result.message.content.strip()
    if not answer:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Ollama returned an empty answer",
        )

    if conversation is None:
        conversation = Conversation()
        session.add(conversation)
        await session.flush()

    conversation.updated_at = datetime.now(UTC)
    next_position = history[-1].position + 1 if history else 0
    session.add_all(
        [
            Message(
                conversation_id=conversation.id,
                position=next_position,
                role="user",
                content=payload.message,
            ),
            Message(
                conversation_id=conversation.id,
                position=next_position + 1,
                role="assistant",
                content=answer,
            ),
        ]
    )
    await session.commit()

    return ChatResponse(conversation_id=conversation.id, answer=answer)


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=list[MessageResponse],
)
async def conversation_messages(
    conversation_id: UUID,
    session: Annotated[AsyncSession, Depends(get_session)],
) -> list[MessageResponse]:
    conversation = await session.get(Conversation, conversation_id)
    if conversation is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found",
        )
    result = await session.scalars(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.position)
    )
    return [MessageResponse.model_validate(message) for message in result.all()]
