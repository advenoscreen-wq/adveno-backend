"""FastAPI application factory."""

import hmac
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from inspect import isawaitable
from typing import Annotated

from fastapi import FastAPI, Header, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from prometheus_fastapi_instrumentator import Instrumentator

from adapters.repositories.screen_repository import SqlAlchemyScreenRepository
from config.logging import configure_logging
from config.settings import Settings, get_settings
from drivers.core.exception_handlers import register_exception_handlers
from drivers.core.screen_connection_manager import ScreenConnectionManager
from drivers.database.database import create_session_factory
from drivers.database.transaction import DatabaseTransactionMiddleware
from drivers.routers.dependencies import get_database_ready
from drivers.routers.router import router as v1_router


def create_app(
    settings: Settings | None = None,
    database_check: Callable[[], object] | None = None,
) -> FastAPI:
    """Build the FastAPI application and wire infrastructure dependencies."""
    resolved_settings = settings or get_settings()
    configure_logging(resolved_settings.log_level)
    connection_manager = ScreenConnectionManager()
    session_factory = create_session_factory(resolved_settings)

    async def reset_connection_statuses() -> None:
        async with session_factory() as session:
            repository = SqlAlchemyScreenRepository(session)
            await repository.disconnect_all_connections()
            await session.commit()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        await reset_connection_statuses()
        try:
            yield
        finally:
            await connection_manager.close_all()
            await reset_connection_statuses()

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        lifespan=lifespan,
    )
    register_exception_handlers(app)
    metrics_token = resolved_settings.prometheus_metrics_token.get_secret_value()
    if metrics_token:
        Instrumentator(
            should_ignore_untemplated=True,
            excluded_handlers=["/_internal/metrics"],
        ).instrument(app)

        @app.get("/_internal/metrics", include_in_schema=False)
        async def prometheus_metrics(
            authorization: Annotated[str | None, Header()] = None,
        ) -> Response:
            expected_authorization = f"Bearer {metrics_token}"
            if (
                authorization is None
                or not authorization.isascii()
                or not hmac.compare_digest(authorization, expected_authorization)
            ):
                raise HTTPException(
                    status_code=401,
                    detail="Metrics authentication required",
                    headers={"WWW-Authenticate": "Bearer"},
                )
            return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    app.add_middleware(DatabaseTransactionMiddleware, session_factory=session_factory)
    app.state.session_factory = session_factory
    app.state.screen_connection_manager = connection_manager
    app.dependency_overrides[get_settings] = lambda: resolved_settings
    if database_check is not None:

        async def check_ready() -> bool:
            result = database_check()
            return bool(await result) if isawaitable(result) else bool(result)

        app.dependency_overrides[get_database_ready] = check_ready
    app.include_router(v1_router)
    return app
