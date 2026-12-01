from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, Response, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from eos_api.config import Settings, get_settings
from eos_api.routes import router


def create_app(
    settings: Settings | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    ollama_client: httpx.AsyncClient | None = None,
) -> FastAPI:
    application_settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        owned_engine = None
        if session_factory is None:
            owned_engine = create_async_engine(
                application_settings.database_url,
                pool_pre_ping=True,
            )
            app.state.session_factory = async_sessionmaker(
                owned_engine, expire_on_commit=False
            )
        else:
            app.state.session_factory = session_factory

        owns_client = ollama_client is None
        app.state.ollama_client = ollama_client or httpx.AsyncClient()
        try:
            yield
        finally:
            if owns_client:
                await app.state.ollama_client.aclose()
            if owned_engine is not None:
                await owned_engine.dispose()

    app = FastAPI(
        title="EOS SKINFACTORY API",
        version="0.1.0",
        description="Phase 1 API for persistent chat with local Ollama inference.",
        lifespan=lifespan,
    )
    app.state.settings = application_settings
    app.include_router(router)

    @app.get("/livez", include_in_schema=False)
    async def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/healthz", include_in_schema=False)
    async def health(request: Request, response: Response) -> dict[str, str]:
        try:
            session_factory: async_sessionmaker[AsyncSession] = (
                request.app.state.session_factory
            )
            async with session_factory() as session:
                await session.execute(text("SELECT 1"))
        except SQLAlchemyError:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return {"status": "unhealthy", "database": "unavailable"}
        return {"status": "ok", "database": "ok"}

    return app


app = create_app()
