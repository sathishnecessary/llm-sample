"""FastAPI application entry point."""
from contextlib import asynccontextmanager
from typing import AsyncGenerator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import router as chatbot_router
from app.config import get_settings
from app.db.session import init_db, get_db_context
from app.services.cache_service import CacheService
from app.services.llm_service import LLMService
from app.utils.logging import logger

settings = get_settings()

# Global service instances
cache_service = CacheService()
llm_service = LLMService()


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager for startup/shutdown events."""
    # Startup
    logger.log_startup(host="0.0.0.0", port=8000)

    # Initialize database
    try:
        await init_db()
        logger.logger.info("Database initialized successfully")
    except Exception as e:
        logger.log_error("database_init", str(e))
        logger.logger.warning("Database initialization failed - continuing anyway")

    # Connect to Redis
    try:
        await cache_service.connect()
        logger.logger.info("Redis cache connected successfully")
    except Exception as e:
        logger.log_error("redis_connect", str(e))
        logger.logger.warning("Redis connection failed - caching disabled")

    yield

    # Shutdown
    try:
        await cache_service.disconnect()
        logger.logger.info("Redis cache disconnected")
    except Exception:
        pass

    logger.log_shutdown()


app = FastAPI(
    title="Manufacturer Chatbot API",
    description="FastAPI service for answering manufacturer-related queries using PostgreSQL, Ollama LLM, and Redis caching",
    version="1.0.0",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Exception handlers
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Global exception handler for unhandled errors."""
    logger.log_error(
        operation="global_exception_handler",
        error=str(exc),
        details={"path": request.url.path}
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "error": str(exc)}
    )


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError) -> JSONResponse:
    """Handler for ValueError exceptions."""
    return JSONResponse(
        status_code=400,
        content={"detail": "Bad request", "error": str(exc)}
    )


# Include routers
app.include_router(chatbot_router)


# Health check endpoint
@app.get("/health", tags=["health"])
async def health_check() -> dict:
    """
    Health check endpoint.
    Returns status of the service and its dependencies.
    """
    redis_status = "connected"
    try:
        if not cache_service._client:
            redis_status = "disconnected"
        else:
            await cache_service._client.ping()
    except Exception:
        redis_status = "error"

    ollama_status = "available" if await llm_service.health_check() else "unavailable"

    return {
        "status": "healthy",
        "version": "1.0.0",
        "services": {
            "redis": redis_status,
            "ollama": ollama_status
        }
    }


@app.get("/", tags=["root"])
async def root() -> dict:
    """Root endpoint with API information."""
    return {
        "name": "Manufacturer Chatbot API",
        "version": "1.0.0",
        "docs": "/docs",
        "health": "/health"
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
