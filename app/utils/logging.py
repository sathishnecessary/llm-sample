"""Structured JSON logging configuration."""
import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from pythonjsonlogger import jsonlogger

from app.config import get_settings

settings = get_settings()


class StructuredLogger:
    """Structured JSON logger for chatbot operations."""

    def __init__(self, name: str = "chatbot"):
        """Initialize structured logger."""
        self.logger = logging.getLogger(name)
        self.logger.setLevel(getattr(logging, settings.log_level.upper()))

        if not self.logger.handlers:
            handler = logging.StreamHandler(sys.stdout)
            handler.setLevel(getattr(logging, settings.log_level.upper()))

            if settings.log_format == "json":
                formatter = jsonlogger.JsonFormatter(
                    fmt="%(timestamp)s %(level)s %(name)s %(message)s",
                    rename_fields={
                        "levelname": "level",
                        "name": "logger"
                    }
                )
            else:
                formatter = logging.Formatter(
                    "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
                )

            handler.setFormatter(formatter)
            self.logger.addHandler(handler)

    def _format_record(self, **kwargs: Any) -> Dict[str, Any]:
        """Format log record with timestamp and extra fields."""
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            **kwargs
        }
        return record

    def log_query(
        self,
        query: str,
        extracted_part_number: Optional[str],
        extracted_part_type: Optional[str],
        source: str,
        response_time_ms: float,
        success: bool = True,
        error: Optional[str] = None
    ) -> None:
        """Log a chatbot query with structured data."""
        self.logger.info(
            "Chatbot query processed",
            extra=self._format_record(
                event="query_processed",
                query=query,
                extracted_part_number=extracted_part_number,
                extracted_part_type=extracted_part_type,
                source=source,
                response_time_ms=round(response_time_ms, 2),
                success=success,
                error=error
            )
        )

    def log_cache_hit(
        self,
        query: str,
        source: str
    ) -> None:
        """Log a cache hit."""
        self.logger.info(
            "Cache hit",
            extra=self._format_record(
                event="cache_hit",
                query=query,
                source=source
            )
        )

    def log_cache_miss(self, query: str) -> None:
        """Log a cache miss."""
        self.logger.info(
            "Cache miss",
            extra=self._format_record(
                event="cache_miss",
                query=query
            )
        )

    def log_llm_request(
        self,
        prompt: str,
        model: str,
        success: bool,
        error: Optional[str] = None
    ) -> None:
        """Log an LLM request."""
        level = logging.INFO if success else logging.ERROR
        self.logger.log(
            level,
            "LLM request" if success else "LLM request failed",
            extra=self._format_record(
                event="llm_request",
                model=model,
                prompt_length=len(prompt),
                success=success,
                error=error
            )
        )

    def log_external_search(
        self,
        query: str,
        success: bool,
        error: Optional[str] = None
    ) -> None:
        """Log an external search request."""
        level = logging.INFO if success else logging.ERROR
        self.logger.log(
            level,
            "External search" if success else "External search failed",
            extra=self._format_record(
                event="external_search",
                query=query,
                success=success,
                error=error
            )
        )

    def log_database_query(
        self,
        query: str,
        part_type: Optional[str],
        results_count: int,
        response_time_ms: float
    ) -> None:
        """Log a database query."""
        self.logger.info(
            "Database query executed",
            extra=self._format_record(
                event="database_query",
                query=query,
                part_type=part_type,
                results_count=results_count,
                response_time_ms=round(response_time_ms, 2)
            )
        )

    def log_error(
        self,
        operation: str,
        error: str,
        details: Optional[Dict[str, Any]] = None
    ) -> None:
        """Log an error with details."""
        self.logger.error(
            f"Error in {operation}: {error}",
            extra=self._format_record(
                event="error",
                operation=operation,
                error=error,
                details=details or {}
            )
        )

    def log_startup(self, host: str, port: int) -> None:
        """Log application startup."""
        self.logger.info(
            "Application started",
            extra=self._format_record(
                event="startup",
                host=host,
                port=port
            )
        )

    def log_shutdown(self) -> None:
        """Log application shutdown."""
        self.logger.info(
            "Application shutdown",
            extra=self._format_record(event="shutdown")
        )


# Singleton logger instance
logger = StructuredLogger()
