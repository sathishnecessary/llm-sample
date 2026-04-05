"""External search service for fallback when DB search fails."""
import random
from typing import Dict, Any, Optional

from app.config import get_settings
from app.services.llm_service import LLMService

settings = get_settings()


class ExternalService:
    """Service for external search fallback and LLM extraction."""

    def __init__(self, llm_service: Optional[LLMService] = None):
        """Initialize external service with optional LLM service."""
        self._llm_service = llm_service

    def set_llm_service(self, llm_service: LLMService) -> None:
        """Set the LLM service."""
        self._llm_service = llm_service

    async def search_external(self, query: str) -> Dict[str, Any]:
        """
        Simulate external web search for part number.
        In production, this would call a real search API (Google, Bing, etc.)

        Returns:
            Dictionary with search results text
        """
        # Simulated external search results
        # In production, integrate with actual search API
        simulated_results = [
            f"Found manufacturer data for query '{query}': Manufacturer ABC Corp, Part# {query.split()[-1] if query.split() else 'UNKNOWN'}, Specifications: Standard industrial grade component rated for 1000V, operating temperature -40°C to 85°C, RoHS compliant, Made in USA",
            f"External database lookup for '{query}': Mfg: XYZ Industries, Part Number: {query.split()[-1] if query.split() else 'UNKNOWN'}-001, Model: MT-500, Serial Range: 10000-99999, Material: Aluminum alloy 6061-T6",
            f"Reference catalog for '{query}': Supplier: Global Parts Inc, SKU: GP-{query.split()[-1] if query.split() else 'UNKNOWN'}, Category: Industrial Hardware, Lead time: 2-3 weeks",
        ]

        return {
            "query": query,
            "results": random.choice(simulated_results),
            "source": "external_search_simulation"
        }

    async def search_and_extract(self, query: str) -> Dict[str, Any]:
        """
        Perform external search and extract structured data using LLM.

        Args:
            query: The search query

        Returns:
            Structured data extracted from external search results
        """
        # Perform simulated external search
        search_result = await self.search_external(query)

        # If LLM service is available, use it to extract structured data
        if self._llm_service:
            extracted = await self._llm_service.extract_structured_data(
                search_result["results"]
            )
            if extracted:
                return {
                    "source": "external",
                    "search_results": search_result["results"],
                    "data": extracted
                }

        # Fallback to basic parsing without LLM
        return {
            "source": "external",
            "search_results": search_result["results"],
            "data": {
                "raw_text": search_result["results"],
                "confidence": 0.3,
                "note": "LLM extraction unavailable, returning raw results"
            }
        }

    async def health_check(self) -> bool:
        """Check if external search service is available."""
        # In production, check actual external API availability
        return True
