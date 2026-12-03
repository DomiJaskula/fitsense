"""Gemini-backed image tagging and outfit recommendations."""

from __future__ import annotations

import json
import mimetypes
from itertools import combinations
from pathlib import Path
from typing import TypeVar

import httpx
from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError

from app.config import GEMINI_API_KEY, GEMINI_MODEL
from app.schemas import (
    ItemMetadata,
    OutfitRecommendations,
    OutfitSuggestion,
    WardrobeItem,
)

T = TypeVar("T", bound=BaseModel)
API_TIMEOUT_MS = 30_000
SUPPORTED_IMAGE_TYPES = {
    ".bmp": "image/bmp",
    ".gif": "image/gif",
    ".jpeg": "image/jpeg",
    ".jpg": "image/jpeg",
    ".png": "image/png",
    ".tif": "image/tiff",
    ".tiff": "image/tiff",
    ".webp": "image/webp",
}


class AIServiceError(RuntimeError):
    """Raised when an AI request cannot be completed or validated."""


class AIServiceTimeoutError(AIServiceError):
    """Raised when a Gemini request exceeds its configured timeout."""


class InvalidImageError(ValueError):
    """Raised when an image is missing, empty, or unsupported."""


class AIService:
    """Analyze clothing and recommend outfits using Gemini or local mock mode."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str | None = None,
        *,
        client: genai.Client | None = None,
    ) -> None:
        key = GEMINI_API_KEY if api_key is None else api_key.strip()
        self.model = model or GEMINI_MODEL
        self._client = client
        if self._client is None and key:
            self._client = genai.Client(
                api_key=key,
                http_options=types.HttpOptions(timeout=API_TIMEOUT_MS),
            )

    @property
    def mock_mode(self) -> bool:
        """Whether this service uses deterministic local responses."""
        return self._client is None

    def analyze_image(self, image_path: str | Path) -> ItemMetadata:
        """Return validated clothing metadata for an image."""
        path, image_bytes, mime_type = self._read_image(image_path)
        if self.mock_mode:
            name = path.stem.replace("_", " ").replace("-", " ").strip().title()
            return ItemMetadata(
                name=name or "Clothing item",
                category="Other",
                color="Unknown",
                season="All season",
                formality="Casual",
            )

        prompt = (
            "Identify the main clothing item in this image. Return only structured "
            "metadata: a concise name, category, primary color, suitable season, "
            "and formality. Use short descriptive values."
        )
        response = self._generate(
            [
                prompt,
                types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
            ],
            ItemMetadata,
        )
        return self._validate_response(response, ItemMetadata)

    @classmethod
    def validate_image_file(cls, image_path: str | Path) -> None:
        """Validate an image file without making an AI request."""
        cls._read_image(image_path)

    def recommend_outfits(
        self,
        items: list[WardrobeItem],
        occasion: str,
        weather: str,
        temperature: float,
    ) -> OutfitRecommendations:
        """Return two or three distinct outfit ideas using only available items."""
        if len({item.id for item in items}) < 2:
            raise ValueError("At least two wardrobe items are needed for outfit ideas.")
        if not occasion.strip() or not weather.strip():
            raise ValueError("Occasion and weather must not be empty.")

        if self.mock_mode:
            return self._mock_recommendations(items, occasion, weather, temperature)

        inventory = [
            item.model_dump(mode="json")
            for item in items
        ]
        prompt = (
            "Suggest two or three distinct outfits for the requested occasion and "
            "weather. Use only item IDs from the supplied wardrobe. Keep each outfit "
            "practical for the temperature, and include a brief explanation.\n"
            f"Occasion: {occasion}\n"
            f"Weather: {weather}\n"
            f"Temperature: {temperature:g} C\n"
            f"Wardrobe JSON: {json.dumps(inventory, ensure_ascii=False)}"
        )
        response = self._generate(prompt, OutfitRecommendations)
        recommendations = self._validate_response(response, OutfitRecommendations)

        available_ids = {item.id for item in items}
        unknown_ids = {
            item_id
            for suggestion in recommendations.suggestions
            for item_id in suggestion.item_ids
            if item_id not in available_ids
        }
        if unknown_ids:
            raise AIServiceError(
                "Gemini returned item IDs that are not in the supplied wardrobe."
            )
        return recommendations

    def _generate(
        self,
        contents: str | list[str | types.Part],
        schema: type[T],
    ) -> types.GenerateContentResponse:
        """Call Gemini with a JSON response schema and translate API failures."""
        if self._client is None:
            raise AIServiceError("Gemini client is unavailable.")
        try:
            return self._client.models.generate_content(
                model=self.model,
                contents=contents,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=schema,
                ),
            )
        except (httpx.TimeoutException, TimeoutError) as exc:
            raise AIServiceTimeoutError(
                f"Gemini request timed out after {API_TIMEOUT_MS // 1000} seconds."
            ) from exc
        except genai.errors.APIError as exc:
            raise AIServiceError(f"Gemini request failed: {exc}") from exc

    @staticmethod
    def _validate_response(
        response: types.GenerateContentResponse, schema: type[T]
    ) -> T:
        """Parse and validate structured output returned by the Gemini SDK."""
        parsed = getattr(response, "parsed", None)
        try:
            if isinstance(parsed, schema):
                return parsed
            if isinstance(parsed, dict):
                return schema.model_validate(parsed)
            response_text = getattr(response, "text", None)
            if not isinstance(response_text, str) or not response_text.strip():
                raise AIServiceError("Gemini returned an empty structured response.")
            return schema.model_validate_json(response_text)
        except ValidationError as exc:
            raise AIServiceError(
                "Gemini returned data that did not match the required schema."
            ) from exc

    @staticmethod
    def _read_image(image_path: str | Path) -> tuple[Path, bytes, str]:
        """Read a supported, non-empty image file for tagging."""
        path = Path(image_path).expanduser()
        mime_type = SUPPORTED_IMAGE_TYPES.get(path.suffix.lower())
        if mime_type is None:
            raise InvalidImageError(
                f"Unsupported image format: {path.suffix or '(no extension)'}."
            )
        try:
            image_bytes = path.read_bytes()
        except OSError as exc:
            raise InvalidImageError(f"Could not read image file: {path}") from exc
        if not image_bytes:
            raise InvalidImageError(f"Image file is empty: {path}")
        if not AIService._has_valid_signature(path.suffix.lower(), image_bytes):
            raise InvalidImageError(f"File does not contain a valid {mime_type} image.")
        return path, image_bytes, mime_type

    @staticmethod
    def _has_valid_signature(suffix: str, data: bytes) -> bool:
        """Reject files whose contents do not match their declared image format."""
        if suffix in {".jpg", ".jpeg"}:
            return data.startswith(b"\xff\xd8\xff")
        if suffix == ".png":
            return data.startswith(b"\x89PNG\r\n\x1a\n")
        if suffix == ".gif":
            return data.startswith((b"GIF87a", b"GIF89a"))
        if suffix == ".webp":
            return len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP"
        if suffix == ".bmp":
            return data.startswith(b"BM")
        if suffix in {".tif", ".tiff"}:
            return data.startswith((b"II*\x00", b"MM\x00*"))
        return False

    @staticmethod
    def _mock_recommendations(
        items: list[WardrobeItem],
        occasion: str,
        weather: str,
        temperature: float,
    ) -> OutfitRecommendations:
        """Build repeatable, schema-valid suggestions without an API key."""
        ids = list(dict.fromkeys(item.id for item in items))
        pairs = list(combinations(ids, 2))
        outfit_ids: list[tuple[int, ...]] = pairs[:3]
        if len(outfit_ids) < 2:
            outfit_ids.append((ids[0],))

        suggestions = [
            OutfitSuggestion(
                item_ids=list(item_ids),
                explanation=(
                    f"Mock suggestion for {occasion}; suitable for {weather} "
                    f"weather at {temperature:g} C."
                ),
            )
            for item_ids in outfit_ids
        ]
        return OutfitRecommendations(suggestions=suggestions)
