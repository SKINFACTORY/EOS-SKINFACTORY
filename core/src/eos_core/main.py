from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from arq.connections import ArqRedis, RedisSettings, create_pool
from fastapi import FastAPI, Request, Response, status
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from eos_core.apps_routes import router as apps_router
from eos_core.cluster import ClusterBackend, DryRunBackend
from eos_core.cluster_routes import router as cluster_router
from eos_core.llm import plan_command
from eos_core.routes import Planner, router
from eos_core.scaling import ScalingApplier, ScalingPolicy, SimulatedScalingApplier
from eos_core.scaling_routes import router as scaling_router
from eos_core.settings import CoreSettings, get_core_settings


def create_app(
    settings: CoreSettings | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
    queue: ArqRedis | None = None,
    planner: Planner = plan_command,
    deployer_client: httpx.AsyncClient | None = None,
    cluster_backend: ClusterBackend | None = None,
    scaling_policies: list[ScalingPolicy] | None = None,
    scaling_applier: ScalingApplier | None = None,
) -> FastAPI:
    application_settings = settings or get_core_settings()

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

        owns_queue = queue is None
        if queue is None:
            app.state.queue = await create_pool(
                RedisSettings(
                    host=application_settings.redis_host,
                    port=application_settings.redis_port,
                    database=application_settings.redis_database,
                    password=application_settings.redis_password.get_secret_value(),
                )
            )
        else:
            app.state.queue = queue
        app.state.planner = planner
        # Sin clúster real: el simulador, hasta que exista un backend SSH/Slurm/API.
        app.state.cluster_backend = cluster_backend or DryRunBackend()
        app.state.scaling_policies = scaling_policies or []
        app.state.scaling_applier = scaling_applier or SimulatedScalingApplier()
        owns_deployer_client = deployer_client is None
        app.state.deployer_client = deployer_client or httpx.AsyncClient()
        app.state.settings = application_settings
        try:
            yield
        finally:
            if owns_queue:
                await app.state.queue.aclose()
            if owns_deployer_client:
                await app.state.deployer_client.aclose()
            if owned_engine is not None:
                await owned_engine.dispose()

    application = FastAPI(
        title="EOS Core",
        version="0.2.0",
        description=(
            "Phase 2 planning, risk classification, approval, and task dispatch."
        ),
        lifespan=lifespan,
    )
    application.include_router(router)
    application.include_router(apps_router)
    application.include_router(cluster_router)
    application.include_router(scaling_router)

    @application.get("/livez", include_in_schema=False)
    async def live() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/healthz", include_in_schema=False)
    async def health(request: Request, response: Response) -> dict[str, str]:
        try:
            session_factory: async_sessionmaker[AsyncSession] = (
                request.app.state.session_factory
            )
            async with session_factory() as session:
                await session.execute(text("SELECT 1"))
            await request.app.state.queue.ping()
        except SQLAlchemyError:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return {"status": "unhealthy", "database": "unavailable"}
        except Exception:
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return {"status": "unhealthy", "queue": "unavailable"}
        return {"status": "ok", "database": "ok", "queue": "ok"}

    return application


app = create_app()
