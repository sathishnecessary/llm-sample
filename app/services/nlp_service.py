"""NLP service for part number extraction."""
import re
from dataclasses import dataclass
from typing import Optional

import httpx

from app.config import get_settings

settings = get_settings()


@dataclass
class ExtractionResult:
    """Result of part number extraction."""
    part_number: Optional[str]
    part_type: Optional[str]
    confidence: float


class NLPService:
    """Service for extracting part numbers from natural language queries."""

    # Regex patterns for different part number types
    PATTERNS = {
        "hers_number": re.compile(r"(?:hers\s*#?\s*|hers\s+number\s*)(\d+)", re.IGNORECASE),
        "manufacturer_part_number": re.compile(
            r"(?:mfg\s*#?\s*|mfg\s+part\s*#?\s*|manufacturer\s+part\s*#?\s*)(\w+)", re.IGNORECASE
        ),
        "oem_part_number": re.compile(
            r"(?:oem\s*#?\s*|oem\s+part\s*#?\s*)(\w+)", re.IGNORECASE
        ),
        "oem_model_number": re.compile(
            r"(?:model\s*#?\s*|model\s+number\s*)(\w+)", re.IGNORECASE
        ),
        "oem_serial_number": re.compile(
            r"(?:serial\s*#?\s*|serial\s+number\s*)(\w+)", re.IGNORECASE
        ),
        "drawing_number": re.compile(
            r"(?:drawing\s*#?\s*|drawing\s+number\s*)(\w+)", re.IGNORECASE
        ),
        "tag_number": re.compile(
            r"(?:tag\s*#?\s*|tag\s+number\s*)(\w+)", re.IGNORECASE
        ),
        "material_number": re.compile(
            r"(?:material\s*#?\s*|material\s+number\s*)(\w+)", re.IGNORECASE
        ),
        # Generic alphanumeric patterns - more permissive to catch various formats
        "generic_alpha_numeric": re.compile(r"\b([A-Z]{1,3}[-_]?\d{4,12}[-_]?[A-Z0-9]{0,6})\b", re.IGNORECASE),
        "generic_with_prefix": re.compile(
            r"(?:part\s*(?:number|#|no\.?)?\s*)(\w{4,30})", re.IGNORECASE
        ),
        # Fallback: extract any substantial alphanumeric string
        "fallback": re.compile(r"([A-Z0-9]{4,30})"),
    }

    def __init__(self, llm_service: Optional["LLMService"] = None):
        """Initialize NLP service with optional LLM service for fallback."""
        self._llm_service = llm_service

    async def extract_part_number(self, query: str) -> ExtractionResult:
        """
        Extract part number from user query using regex patterns.
        Falls back to LLM if no pattern matches.
        """
        query_clean = query.strip()

        # Try each pattern in order of specificity
        for part_type, pattern in self.PATTERNS.items():
            match = pattern.search(query_clean)
            if match:
                return ExtractionResult(
                    part_number=match.group(1) if match.lastindex else match.group(0),
                    part_type=part_type,
                    confidence=0.9 if part_type not in ("generic_alpha_numeric", "generic_with_prefix", "fallback") else 0.5
                )

        # Fallback to LLM if no pattern matched
        if self._llm_service:
            return await self._extract_with_llm(query_clean)

        # No match found
        return ExtractionResult(part_number=None, part_type=None, confidence=0.0)

    async def _extract_with_llm(self, query: str) -> ExtractionResult:
        """Use LLM to extract part number when regex fails."""
        prompt = f"""Analyze this query and extract any part number or identifier mentioned.

Query: "{query}"

Database columns available:
- hers_number: HERS index number (numeric like 21000506)
- manufacturer_part_number: Manufacturer's part number (alphanumeric like ABC-1234, SP1701003P006)
- oem_part_number: OEM part number
- oem_model_number: OEM model number
- oem_serial_number: OEM serial number
- drawing_number: Engineering drawing number
- tag_number: Physical tag identifier
- material_number: Material tracking number

Respond with JSON only (no markdown):
{{
    "part_number": "the extracted part number or null",
    "part_type": "hers_number|manufacturer_part_number|oem_part_number|oem_model_number|oem_serial_number|drawing_number|tag_number|material_number|unknown",
    "confidence": 0.0 to 1.0
}}"""

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{settings.ollama_base_url}/api/generate",
                    json={
                        "model": settings.ollama_model,
                        "prompt": prompt,
                        "stream": False,
                    }
                )
                response.raise_for_status()
                result = response.json()

                import json
                parsed = json.loads(result.get("response", "{}"))

                return ExtractionResult(
                    part_number=parsed.get("part_number"),
                    part_type=parsed.get("part_type", "unknown"),
                    confidence=parsed.get("confidence", 0.5)
                )
        except Exception:
            return ExtractionResult(part_number=None, part_type=None, confidence=0.0)
