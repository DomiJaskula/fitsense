"""Validated data models shared by the application layers."""

from __future__ import annotations

from datetime import datetime
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ItemMetadata(BaseModel):
    """Descriptive metadata for one clothing item."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    category: str = Field(min_length=1, max_length=60)
    color: str = Field(min_length=1, max_length=60)
    season: str = Field(min_length=1, max_length=60)
    formality: str = Field(min_length=1, max_length=60)


class WardrobeItem(ItemMetadata):
    """A clothing item as stored in the wardrobe database."""

    id: int = Field(gt=0)
    image_path: str = Field(min_length=1, max_length=1024)
    created_at: datetime


class ItemFilters(BaseModel):
    """Optional exact-match filters for browsing wardrobe items."""

    category: str | None = None
    color: str | None = None
    season: str | None = None
    formality: str | None = None

    @field_validator("category", "color", "season", "formality")
    @classmethod
    def normalize_optional_filter(cls, value: str | None) -> str | None:
        """Treat empty filter strings as unset and trim surrounding whitespace."""
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None


class OutfitSuggestion(BaseModel):
    """One recommended outfit, referring to wardrobe item IDs."""

    item_ids: list[int] = Field(min_length=1)
    explanation: str = Field(min_length=1, max_length=500)

    @field_validator("item_ids")
    @classmethod
    def require_unique_item_ids(cls, value: list[int]) -> list[int]:
        """Prevent duplicate clothing items within a suggested outfit."""
        if len(value) != len(set(value)):
            raise ValueError("An outfit cannot contain duplicate item IDs.")
        return value


class OutfitRecommendations(BaseModel):
    """Structured AI response containing two or three outfit ideas."""

    suggestions: list[OutfitSuggestion] = Field(min_length=2, max_length=3)

    @model_validator(mode="after")
    def require_distinct_suggestions(self) -> Self:
        """Reject repeated combinations in an AI response."""
        combinations = [
            frozenset(suggestion.item_ids) for suggestion in self.suggestions
        ]
        if len(combinations) != len(set(combinations)):
            raise ValueError("Outfit suggestions must use distinct combinations.")
        return self
