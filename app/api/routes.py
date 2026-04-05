"""API routes for chatbot endpoints."""
from typing import Any, Dict
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.services.nlp_service import NLPService, ExtractionResult
from app.services.search_service import SearchService
from app.services.cache_service import CacheService
from app.services.llm_service import LLMService
from app.services.external_service import ExternalService
from app.utils.logging import logger

router = APIRouter(prefix="/chatbot", tags=["chatbot"])


class QueryRequest(BaseModel):
    """Request model for chatbot query."""
    question: str = Field(..., min_length=1, max_length=500, description="Natural language query")


class QueryResponse(BaseModel):
    """Response model for chatbot query."""
    source: str = Field(..., description="Source of data: 'db' or 'external'")
    data: Dict[str, Any] = Field(..., description="Structured response data")
    message: str = Field(..., description="Human-readable response message")


# Service instances (will be set via dependency)
_cache_service: CacheService = CacheService()
_llm_service: LLMService = LLMService()
_external_service: ExternalService = ExternalService()
_search_service: SearchService = SearchService()
_nlp_service: NLPService = NLPService(llm_service=_llm_service)


def get_nlp_service() -> NLPService:
    """Get NLP service instance."""
    return _nlp_service


def get_search_service() -> SearchService:
    """Get search service instance."""
    return _search_service


def get_cache_service() -> CacheService:
    """Get cache service instance."""
    return _cache_service


def get_llm_service() -> LLMService:
    """Get LLM service instance."""
    return _llm_service


def get_external_service() -> ExternalService:
    """Get external service instance."""
    return _external_service


@router.post("/query", response_model=QueryResponse)
async def query_chatbot(
    request: QueryRequest,
    db: AsyncSession = Depends(get_db),
    nlp_service: NLPService = Depends(get_nlp_service),
    search_service: SearchService = Depends(get_search_service),
    cache_service: CacheService = Depends(get_cache_service),
    llm_service: LLMService = Depends(get_llm_service),
    external_service: ExternalService = Depends(get_external_service),
) -> QueryResponse:
    """
    Process a chatbot query about manufacturer information.

    Flow:
    1. Extract part number from natural language query
    2. Check cache for existing response
    3. Search PostgreSQL database with fuzzy matching
    4. If not found, use external search + LLM
    5. Cache and return response
    """
    start_time = time.time()
    query = request.question.strip()

    # Set LLM service on external service
    external_service.set_llm_service(llm_service)

    try:
        # Step 1: Check cache
        cached = await cache_service.get(query)
        if cached:
            logger.log_cache_hit(query, cached.source)
            return QueryResponse(
                source=cached.source,
                data=cached.response,
                message=_build_message(cached.response, cached.source)
            )

        logger.log_cache_miss(query)

        # Step 2: Extract part number using NLP
        extraction = await nlp_service.extract_part_number(query)
        logger.log_cache_miss(extraction.part_number or "none")
        part_number = extraction.part_number
        logger.log_cache_miss(extraction.part_type or "none")
        part_type = extraction.part_type

        # Step 3: Search database
        db_result = None
        if part_number:
            db_result = await search_service.search_by_part_number(db, extraction)
            response_time_ms = (time.time() - start_time) * 1000
            logger.log_database_query(
                query=query,
                part_type=part_type,
                results_count=1 if db_result else 0,
                response_time_ms=response_time_ms
            )
        else:
            logger.log_database_query(
                query=query,
                part_type=part_type,
                results_count=0,
                response_time_ms=response_time_ms,
                note="Skipped DB query due to missing part_number"
            )   
       
            # Step 4: External fallback if DB result not found
            source = "db"
            response_data: Dict[str, Any]

        if db_result:
            response_data = db_result
            source = "db"
        else:
            # External search and LLM extraction
            # Pass extracted part number to help external search
            search_query = f"{part_type or 'part'} {part_number}" if part_number else query
            external_result = await external_service.search_and_extract(search_query)
            response_data = external_result.get("data", {})
            response_data["search_context"] = external_result.get("search_results", "")
            response_data["search_query"] = search_query
            source = "external"

        # Step 5: Cache response
        await cache_service.set(
            query=query,
            response=response_data,
            source=source,
            part_number=part_number,
            part_type=part_type
        )

        # Step 6: Log and return
        total_time_ms = (time.time() - start_time) * 1000
        logger.log_query(
            query=query,
            extracted_part_number=part_number,
            extracted_part_type=part_type,
            source=source,
            response_time_ms=total_time_ms,
            success=True
        )

        return QueryResponse(
            source=source,
            data=response_data,
            message=_build_message(response_data, source)
        )

    except Exception as e:
        error_time_ms = (time.time() - start_time) * 1000
        logger.log_error(
            operation="query_chatbot",
            error=str(e),
            details={"query": query}
        )
        logger.log_query(
            query=query,
            extracted_part_number=None,
            extracted_part_type=None,
            source="error",
            response_time_ms=error_time_ms,
            success=False,
            error=str(e)
        )
        raise HTTPException(status_code=500, detail=f"Error processing query: {str(e)}")


def _build_message(data: Dict[str, Any], source: str) -> str:
    """Build human-readable message from response data."""
    if source == "db":
        manufacturer_name = data.get("manufacturer", {}).get("manufacturer_name", "Unknown")
        hers_number = data.get("part_numbers", {}).get("hers_number")
        mfg_part_number = data.get("part_numbers", {}).get("manufacturer_part_number")

        if hers_number:
            return f"Found manufacturer '{manufacturer_name}' for HERS number {hers_number}"
        elif mfg_part_number:
            return f"Found manufacturer '{manufacturer_name}' for part number {mfg_part_number}"
        else:
            return f"Found manufacturer '{manufacturer_name}'"

    elif source == "external":
        mfg_name = data.get("manufacturer_name") or data.get("search_context", "").split(",")[0] if data.get("search_context") else "Unknown"
        part_num = data.get("part_number", "various")
        return f"External search result: {mfg_name}, part number {part_num}"

    return "Query processed successfully"
