"""Business operations for clothing files, database records, and AI services."""

from __future__ import annotations

import re
import tempfile
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from app.ai_service import AIService
from app.config import IMAGE_DIR
from app.database import Database
from app.image_processing import remove_plain_background
from app.schemas import ItemFilters, ItemMetadata, OutfitRecommendations, WardrobeItem

SUPPORTED_IMAGE_SUFFIXES = {
    ".bmp",
    ".gif",
    ".jpeg",
    ".jpg",
    ".png",
    ".tif",
    ".tiff",
    ".webp",
}


class WardrobeStorageError(RuntimeError):
    """Raised when managed image storage cannot be safely updated."""


class Wardrobe:
    """Coordinate wardrobe file storage, persistence, and AI operations."""

    def __init__(
        self,
        database: Database | None = None,
        ai_service: AIService | None = None,
        image_dir: str | Path = IMAGE_DIR,
    ) -> None:
        self.database = database or Database()
        self.ai_service = ai_service or AIService()
        self.image_dir = Path(image_dir).expanduser().resolve()
        self.image_dir.mkdir(parents=True, exist_ok=True)

    @property
    def ai_mode(self) -> str:
        """Return the active AI mode for user-facing status."""
        return "mock" if self.ai_service.mock_mode else "live"

    def analyze_image(self, image_path: str | Path) -> ItemMetadata:
        """Analyze an uploaded image through the configured AI service."""
        return self.ai_service.analyze_image(image_path)

    def analyze_image_bytes(self, filename: str, image_data: bytes) -> ItemMetadata:
        """Analyze an uploaded image supplied as bytes, such as a browser upload."""
        with self._temporary_image(filename, image_data) as image_path:
            return self.analyze_image(image_path)

    def add_item(
        self,
        image_path: str | Path,
        metadata: ItemMetadata | None = None,
    ) -> WardrobeItem:
        """Copy an image, obtain metadata if needed, and persist the item."""
        item_metadata = metadata or self.ai_service.analyze_image(image_path)
        stored_path = self._copy_image(image_path)
        try:
            return self.database.add_item(item_metadata, stored_path)
        except Exception as exc:
            try:
                stored_path.unlink(missing_ok=True)
            except OSError as cleanup_error:
                raise WardrobeStorageError(
                    "Adding the wardrobe item failed and its copied image "
                    f"could not be cleaned up: {cleanup_error}"
                ) from exc
            raise

    def add_item_from_bytes(
        self,
        filename: str,
        image_data: bytes,
        metadata: ItemMetadata | None = None,
    ) -> WardrobeItem:
        """Add a browser-uploaded image while keeping temporary files in this layer."""
        with self._temporary_image(filename, image_data) as image_path:
            return self.add_item(image_path, metadata)

    def get_item(self, item_id: int) -> WardrobeItem | None:
        """Return one wardrobe item by ID."""
        return self.database.get_item(item_id)

    def get_item_image_bytes(self, item_id: int) -> bytes:
        """Read a managed item image for rendering in the UI."""
        item = self.database.get_item(item_id)
        if item is None:
            raise LookupError(f"Wardrobe item {item_id} does not exist.")

        image_path = self._managed_path(item.image_path)
        try:
            return image_path.read_bytes()
        except OSError as exc:
            raise WardrobeStorageError(
                f"Could not read the image for wardrobe item {item_id}: {exc}"
            ) from exc

    def list_items(self, filters: ItemFilters | None = None) -> list[WardrobeItem]:
        """Return wardrobe items matching all supplied filters."""
        return self.database.list_items(filters)

    def update_item(
        self,
        item_id: int,
        metadata: ItemMetadata | None = None,
        image_path: str | Path | None = None,
    ) -> WardrobeItem | None:
        """Update metadata and optionally replace the stored image."""
        existing = self.database.get_item(item_id)
        if existing is None:
            return None
        if metadata is None and image_path is None:
            raise ValueError("Provide metadata, a replacement image, or both.")

        updated_metadata = metadata
        if updated_metadata is None and image_path is not None:
            updated_metadata = self.ai_service.analyze_image(image_path)
        new_path = self._copy_image(image_path) if image_path is not None else None
        current_path = new_path or Path(existing.image_path)
        try:
            if updated_metadata is None:
                raise ValueError("Provide metadata or a replacement image.")
            updated = self.database.update_item(
                item_id, updated_metadata, current_path
            )
        except Exception as exc:
            if new_path is not None:
                self._cleanup_after_failure(new_path, exc)
            raise

        if updated is None:
            if new_path is not None:
                new_path.unlink(missing_ok=True)
            return None
        if new_path is not None:
            self._delete_managed_file(existing.image_path)
        return updated

    def delete_item(self, item_id: int) -> bool:
        """Delete a database record and its managed image, if present."""
        item = self.database.get_item(item_id)
        if item is None:
            return False
        image_path = self._managed_path(item.image_path)
        if not self.database.delete_item(item_id):
            return False
        try:
            image_path.unlink(missing_ok=True)
        except OSError as exc:
            raise WardrobeStorageError(
                f"Wardrobe item {item_id} was deleted, but its image could not "
                f"be removed: {exc}"
            ) from exc
        return True

    def recommend_outfits(
        self,
        occasion: str,
        weather: str,
        temperature: float,
    ) -> OutfitRecommendations:
        """Recommend outfits using the current wardrobe inventory."""
        return self.ai_service.recommend_outfits(
            self.database.list_items(),
            occasion,
            weather,
            temperature,
        )

    def _copy_image(self, source_path: str | Path) -> Path:
        """Copy a supported upload into managed storage under a unique name."""
        source = Path(source_path).expanduser()
        suffix = source.suffix.lower()
        if suffix not in SUPPORTED_IMAGE_SUFFIXES:
            raise ValueError(f"Unsupported image format: {suffix or '(no extension)'}.")
        if not source.is_file():
            raise FileNotFoundError(f"Image file does not exist: {source}")
        self.ai_service.validate_image_file(source)

        destination = self.image_dir / f"{uuid.uuid4().hex}.png"
        try:
            processed_image = remove_plain_background(source)
            destination.write_bytes(processed_image)
        except OSError as exc:
            destination.unlink(missing_ok=True)
            raise WardrobeStorageError(
                f"Could not save processed image into wardrobe storage: {exc}"
            ) from exc
        return destination

    @staticmethod
    @contextmanager
    def _temporary_image(filename: str, image_data: bytes) -> Iterator[Path]:
        """Yield validated-name temporary storage for an in-memory image upload."""
        suffix = Path(filename).suffix.lower()
        if suffix not in SUPPORTED_IMAGE_SUFFIXES:
            raise ValueError(f"Unsupported image format: {suffix or '(no extension)'}.")
        if not image_data:
            raise ValueError("Image file is empty.")

        stem = re.sub(r"[^A-Za-z0-9_-]+", "_", Path(filename).stem).strip("_")
        safe_name = f"{stem[:80] or 'upload'}{suffix}"
        with tempfile.TemporaryDirectory(prefix="ai-wardrobe-") as directory:
            image_path = Path(directory) / safe_name
            image_path.write_bytes(image_data)
            yield image_path

    def _managed_path(self, stored_path: str | Path) -> Path:
        """Resolve a database path and ensure it belongs to managed storage."""
        path = Path(stored_path).expanduser().resolve()
        if not path.is_relative_to(self.image_dir):
            raise WardrobeStorageError(
                "Refusing to delete an image outside the managed image directory."
            )
        return path

    def _delete_managed_file(self, stored_path: str | Path) -> None:
        """Remove a stored image only if it is inside the managed directory."""
        path = self._managed_path(stored_path)
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            raise WardrobeStorageError(
                f"Could not remove managed image {path}: {exc}"
            ) from exc

    def _cleanup_after_failure(self, path: Path, original_error: Exception) -> None:
        """Remove a newly copied image without hiding the original failure."""
        try:
            path.unlink(missing_ok=True)
        except OSError as cleanup_error:
            raise WardrobeStorageError(
                f"Update failed and copied image {path} could not be removed: "
                f"{cleanup_error}"
            ) from original_error
