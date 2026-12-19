"""FastAPI entrypoint wiring lifespan, routers, CORS, and structured error handling."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
import logging
import time

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (
    routes_incidents,
    routes_ml,
    routes_network,
    routes_recovery,
    routes_simulation,
    routes_system,
    routes_ws,
)
from app.config import Settings, get_settings
from app.logging_config import configure_logging
from app.services.runtime import RuntimeApiError, SimulationRuntime

logger = logging.getLogger("netpulse.api")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Application factory enabling clean isolated testing and local deployment."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.started_at = time.monotonic()
        runtime = SimulationRuntime(cfg)
        app.state.runtime = runtime
        logger.info(
            "Starting %s v%s (env=%s, seed=%d, db=%s)",
            cfg.app_name,
            cfg.app_version,
            cfg.app_env,
            cfg.simulation_seed,
            cfg.database_url,
        )
        await runtime.startup()
        try:
            yield
        finally:
            logger.info("Shutting down %s", cfg.app_name)
            await runtime.shutdown()

    app = FastAPI(
        title=f"{cfg.app_name} API",
        description=(
            "Simulated self-healing telecom network digital twin and assurance "
            "platform. All telemetry, latencies, packet losses, and customer "
            "impact figures are synthetic model estimates."
        ),
        version=cfg.app_version,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(RuntimeApiError)
    async def _runtime_error_handler(_request: Request, exc: RuntimeApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error_code": exc.error_code,
                "message": exc.message,
                "details": exc.details,
            },
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_error_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error_code": "validation_error",
                "message": "Invalid request payload or query parameters.",
                "details": {"errors": exc.errors()},
            },
        )

    @app.exception_handler(Exception)
    async def _unhandled_error_handler(_request: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled API error: %s", exc)
        return JSONResponse(
            status_code=500,
            content={
                "error_code": "internal_server_error",
                "message": "An unexpected server error occurred.",
                "details": {},
            },
        )

    app.include_router(routes_system.router)
    app.include_router(routes_network.router)
    app.include_router(routes_incidents.router)
    app.include_router(routes_simulation.router)
    app.include_router(routes_ml.router)
    app.include_router(routes_recovery.router)
    app.include_router(routes_ws.router)

    return app


app = create_app()
