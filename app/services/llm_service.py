"""LLM service for Ollama integration."""
import json
from typing import Any, Dict, Optional

import httpx

from app.config import get_settings

settings = get_settings()


class LLMService:
    """Service for interacting with Ollama LLM."""

    def __init__(self):
        """Initialize LLM service."""
        self.base_url = settings.ollama_base_url
        self.model = settings.ollama_model
        self.max_retries = settings.max_retries

    async def generate(
        self,
        prompt: str,
        temperature: float = 0.3,
        json_mode: bool = True
    ) -> Optional[Dict[str, Any]]:
        """
        Generate response from Ollama LLM with retry logic.

        Args:
            prompt: The prompt to send to the LLM
            temperature: Sampling temperature (0.0 to 1.0)
            json_mode: Whether to expect JSON response

        Returns:
            Parsed JSON response or None on failure
        """
        retry_count = 0
        last_error = None

        while retry_count < self.max_retries:
            try:
                async with httpx.AsyncClient(timeout=60.0) as client:
                    payload = {
                        "model": self.model,
                        "prompt": prompt,
                        "stream": False,
                        "temperature": temperature,
                    }

                    response = await client.post(
                        f"{self.base_url}/api/generate",
                        json=payload
                    )
                    response.raise_for_status()
                    result = response.json()

                    raw_response = result.get("response", "")

                    # Try to parse as JSON
                    if json_mode:
                        # Try direct JSON parse first
                        try:
                            return json.loads(raw_response)
                        except json.JSONDecodeError:
                            # Try to extract JSON from markdown code blocks
                            import re
                            json_match = re.search(
                                r"```(?:json)?\s*([\s\S]*?)\s*```",
                                raw_response
                            )
                            if json_match:
                                return json.loads(json_match.group(1))
                            # Try to find raw JSON object
                            json_match = re.search(
                                r"\{[\s\S]*\}",
                                raw_response
                            )
                            if json_match:
                                return json.loads(json_match.group(0))

                    return {"raw_response": raw_response}

            except httpx.TimeoutException as e:
                last_error = f"Timeout: {e}"
                retry_count += 1
            except httpx.HTTPStatusError as e:
                last_error = f"HTTP error: {e.response.status_code}"
                retry_count += 1
            except Exception as e:
                last_error = str(e)
                retry_count += 1

            # Exponential backoff
            if retry_count < self.max_retries:
                import asyncio
                await asyncio.sleep(2 ** retry_count * 0.5)

        return None

    async def extract_structured_data(self, text: str) -> Optional[Dict[str, Any]]:
        """
        Extract structured data from text using LLM.

        Args:
            text: Raw text to analyze

        Returns:
            Structured data dictionary or None on failure
        """
        prompt = f"""Extract manufacturer information from the following text.
Return ONLY valid JSON (no markdown, no explanation):

Text: {text}

Expected fields:
- manufacturer_name: string or null
- part_number: string or null
- part_type: hers_number|manufacturer_part_number|oem_part_number|oem_model_number|oem_serial_number|drawing_number|tag_number|material_number|unknown
- specifications: object with any additional details found
- confidence: 0.0 to 1.0

Response format:
{{
    "manufacturer_name": "...",
    "part_number": "...",
    "part_type": "...",
    "specifications": {{}},
    "confidence": 0.0
}}"""

        return await self.generate(prompt, temperature=0.2, json_mode=True)

    async def health_check(self) -> bool:
        """Check if Ollama service is available."""
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                response = await client.get(f"{self.base_url}/api/tags")
                return response.status_code == 200
        except Exception:
            return False
