"""Bol UP — Main FastAPI Application."""

from contextlib import asynccontextmanager
from fastapi import FastAPI
from app.core.config import get_settings
from app.core.middleware import RequestLoggingMiddleware, setup_cors
from app.api.v1.telephony import router as telephony_router
from app.api.v1.voice import router as voice_router

try:
    from app.db.session import init_db, close_db
    from app.api.routes import router as api_router
except ImportError:
    init_db = None
    close_db = None
    api_router = None

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    print(f"Starting {settings.APP_NAME} v1.0...")
    if init_db is not None:
        await init_db()
        print("Database initialized")
    yield
    # Shutdown
    print("Shutting down...")
    if close_db is not None:
        await close_db()
        print("Database connections closed")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title=settings.APP_NAME,
        version="1.0.0",
        description="Voice-first AI agent for Bhojpuri, Awadhi, Braj & Bundeli dialects",
        docs_url="/docs" if settings.DEBUG else None,
        redoc_url="/redoc" if settings.DEBUG else None,
        lifespan=lifespan,
    )

    # Middleware
    app.add_middleware(RequestLoggingMiddleware)
    setup_cors(app)

    # Routes
    if api_router is not None:
        app.include_router(api_router, prefix=settings.API_V1_STR)
    else:
        app.include_router(voice_router, prefix=settings.API_V1_STR)
    app.include_router(telephony_router, prefix=settings.API_V1_STR)

    # Health check
    @app.get("/health")
    async def health_check():
        return {
            "status": "healthy",
            "service": settings.APP_NAME,
            "version": "1.0.0",
            "env": settings.APP_ENV,
        }

    # Root endpoint
    @app.get("/")
    async def root():
        return {
            "message": f"Welcome to {settings.APP_NAME}",
            "version": "1.0.0",
            "docs": "/docs" if settings.DEBUG else "disabled",
            "demo": "/demo",
        }

    # Web mic demo (FR3)
    @app.get("/demo")
    async def demo_page():
        from pathlib import Path
        from fastapi.responses import FileResponse

        return FileResponse(Path(__file__).resolve().parent.parent / "index.html")

    return app


app = create_app()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.DEBUG,
    )
