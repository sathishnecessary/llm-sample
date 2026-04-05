"""PostgreSQL search service with fuzzy matching."""
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy import select, or_, func, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.models.manufacturer import ItemMasterManufacturer, ManufacturerDetails
from app.services.nlp_service import ExtractionResult

settings = get_settings()


class SearchService:
    """Service for PostgreSQL fuzzy search operations."""

    # Columns to search for part numbers
    SEARCH_COLUMNS = [
        "hers_number",
        "manufacturer_part_number",
        "oem_part_number",
        "oem_model_number",
        "oem_serial_number",
        "drawing_number",
        "tag_number",
    ]

    # Column type hints for LLM-assisted search
    COLUMN_HINTS = {
        "hers_number": "HERS index number (typically 5-8 digit number like 21000506)",
        "manufacturer_part_number": "Manufacturer's own part number (alphanumeric, often with dashes like ABC-1234 or SP1701003P006)",
        "oem_part_number": "Original equipment manufacturer part number",
        "oem_model_number": "OEM model identifier",
        "oem_serial_number": "Serial number (unique per unit)",
        "drawing_number": "Engineering drawing number",
        "tag_number": "Physical tag/location identifier",
        "material_number": "Material tracking number",
    }

    # Minimum similarity threshold for fuzzy matching
    SIMILARITY_THRESHOLD = 0.3

    async def _determine_best_column(
        self,
        part_number: str,
        part_type: Optional[str]
    ) -> Optional[str]:
        """
        Use LLM to determine the best database column to search based on part number format.
        Only used when part_type is unknown/generic or when fuzzy search is needed.
        """
        if part_type and part_type not in ("unknown", "general_alphanumeric", "generic_alpha_numeric", "generic_with_prefix", "fallback"):
            return part_type

        prompt = f"""Given this part number: "{part_number}"

Analyze the format and determine which database column is most likely to contain it:

Database columns:
{chr(10).join(f"- {col}: {hint}" for col, hint in self.COLUMN_HINTS.items())}

Rules:
- hers_number is purely numeric (digits only, 5-8 chars)
- manufacturer_part_number is typically alphanumeric with possible dashes, 4-30 chars
- OEM/model/serial numbers have various formats

Respond with JSON only:
{{
    "recommended_column": "hers_number|manufacturer_part_number|oem_part_number|oem_model_number|oem_serial_number|drawing_number|tag_number|material_number",
    "reasoning": "brief explanation of why this column is best"
}}"""

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    f"{settings.ollama_base_url}/api/generate",
                    json={
                        "model": settings.ollama_model,
                        "prompt": prompt,
                        "stream": False,
                        "temperature": 0.1,
                    }
                )
                response.raise_for_status()
                result = response.json()

                import json
                parsed = json.loads(result.get("response", "{}"))
                return parsed.get("recommended_column")

        except Exception:
            return None

    async def search_by_part_number(
        self,
        db: AsyncSession,
        extraction: ExtractionResult
    ) -> Optional[Dict[str, Any]]:
        """
        Search for item by extracted part number using fuzzy matching.

        Args:
            db: Database session
            extraction: Extracted part number and type from NLP

        Returns:
            Structured manufacturer data or None if not found
        """
        if not extraction.part_number:
            return None

        part_number = extraction.part_number.strip().upper()
        part_type = extraction.part_type

        # Build search query
        # First try exact match on the specific column
        exact_result = await self._exact_search(db, part_number, part_type)
        if exact_result:
            return exact_result

        # Use LLM to determine best column if part_type is generic/unknown
        if part_type in ("unknown", "general_alphanumeric", "generic_alpha_numeric", "generic_with_prefix", "fallback"):
            llm_column = await self._determine_best_column(part_number, part_type)
            if llm_column:
                exact_result = await self._exact_search(db, part_number, llm_column)
                if exact_result:
                    return exact_result

        # Fall back to fuzzy search across all columns
        fuzzy_result = await self._fuzzy_search(db, part_number)
        return fuzzy_result

    async def _exact_search(
        self,
        db: AsyncSession,
        part_number: str,
        part_type: Optional[str]
    ) -> Optional[Dict[str, Any]]:
        """Try exact match on specific column."""
        # Only do exact search if we have a specific part type
        generic_types = (
            "general_alphanumeric",
            "generic_alpha_numeric",
            "generic_with_prefix",
            "fallback",
            "unknown",
        )
        if not part_type or part_type in generic_types:
            return None

        column_map = {
            "hers_number": ItemMasterManufacturer.hers_number,
            "manufacturer_part_number": ItemMasterManufacturer.manufacturer_part_number,
            "oem_part_number": ItemMasterManufacturer.oem_part_number,
            "oem_model_number": ItemMasterManufacturer.oem_model_number,
            "oem_serial_number": ItemMasterManufacturer.oem_serial_number,
            "drawing_number": ItemMasterManufacturer.drawing_number,
            "tag_number": ItemMasterManufacturer.tag_number,
            "material_number": ItemMasterManufacturer.material_number,
        }

        column = column_map.get(part_type)
        if not column:
            return None

        query = (
            select(ItemMasterManufacturer)
            .options(selectinload(ItemMasterManufacturer.manufacturer))
            .where(column.ilike(f"%{part_number}%"))
        )

        result = await db.execute(query)
        item = result.scalar_one_or_none()

        if item:
            return self._format_item_response(item)

        return None

    async def _fuzzy_search(
        self,
        db: AsyncSession,
        part_number: str
    ) -> Optional[Dict[str, Any]]:
        """
        Perform fuzzy search across all part number columns using ILIKE and similarity.
        Requires pg_trgm extension enabled on the database.
        """
        # First, try standard ILIKE partial match (always works)
        search_conditions = []
        for col_name in self.SEARCH_COLUMNS:
            column = getattr(ItemMasterManufacturer, col_name)
            search_conditions.append(column.ilike(f"%{part_number}%"))

        query = (
            select(ItemMasterManufacturer)
            .options(selectinload(ItemMasterManufacturer.manufacturer))
            .where(or_(*search_conditions))
            .limit(10)
        )

        result = await db.execute(query)
        items = result.scalars().all()

        if items:
            return self._format_item_response(items[0])

        # If no results, try pg_trgm similarity (if available)
        try:
            # Use raw text query with % operator for similarity (pg_trgm)
            similarity_query = text("""
                SELECT id, GREATEST(
                    SIMILARITY(hers_number, :part_number),
                    SIMILARITY(manufacturer_part_number, :part_number),
                    SIMILARITY(oem_part_number, :part_number),
                    SIMILARITY(oem_model_number, :part_number),
                    SIMILARITY(oem_serial_number, :part_number),
                    SIMILARITY(drawing_number, :part_number),
                    SIMILARITY(tag_number, :part_number)
                ) AS best_similarity
                FROM mdm_item_master_manufacturer_reference
                WHERE
                    hers_number %% :part_number
                    OR manufacturer_part_number %% :part_number
                    OR oem_part_number %% :part_number
                    OR oem_model_number %% :part_number
                    OR oem_serial_number %% :part_number
                    OR drawing_number %% :part_number
                    OR tag_number %% :part_number
                ORDER BY best_similarity DESC
                LIMIT 5
            """)

            result = await db.execute(
                similarity_query,
                {"part_number": part_number}
            )
            rows = result.fetchall()

            if rows and rows[0].best_similarity >= self.SIMILARITY_THRESHOLD:
                item = await db.get(ItemMasterManufacturer, rows[0].id)
                if item:
                    return self._format_item_response(item)

        except Exception:
            # pg_trgm not available or similarity function error - return None
            pass

        return None

    def _format_item_response(self, item: ItemMasterManufacturer) -> Dict[str, Any]:
        """Format item and manufacturer data into structured response."""
        manufacturer_data = None
        if item.manufacturer:
            manufacturer_data = {
                "manufacturer_code": item.manufacturer.manufacturer_code,
                "manufacturer_name": item.manufacturer.manufacturer_name,
            }

        return {
            "id": item.id,
            "part_numbers": {
                "hers_number": item.hers_number,
                "manufacturer_part_number": item.manufacturer_part_number,
                "oem_part_number": item.oem_part_number,
                "oem_model_number": item.oem_model_number,
                "oem_serial_number": item.oem_serial_number,
                "drawing_number": item.drawing_number,
                "tag_number": item.tag_number,
                "assembly_number": item.assembly_number,
            },
            "material_info": {
                "material_status": item.material_status,
                "material_number": item.material_number,
            },
            "manufacturer": manufacturer_data,
            "source": "database"
        }

    async def search_all(
        self,
        db: AsyncSession,
        query: str,
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """
        Search across all part number columns with partial match.
        Used for general search functionality.
        """
        search_pattern = f"%{query.upper()}%"

        search_conditions = []
        for col_name in self.SEARCH_COLUMNS:
            column = getattr(ItemMasterManufacturer, col_name)
            search_conditions.append(column.ilike(search_pattern))

        sql_query = (
            select(ItemMasterManufacturer)
            .options(selectinload(ItemMasterManufacturer.manufacturer))
            .where(or_(*search_conditions))
            .limit(limit)
        )

        result = await db.execute(sql_query)
        items = result.scalars().all()

        return [self._format_item_response(item) for item in items]
