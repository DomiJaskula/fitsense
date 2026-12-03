"""Tests for wardrobe orchestration using local mock AI and temporary storage."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from PIL import Image, ImageDraw

from app.ai_service import AIService, AIServiceTimeoutError
from app.database import Database
from app.image_processing import PlainBackgroundRemovalError
from app.schemas import ItemFilters, ItemMetadata
from app.wardrobe import Wardrobe


@pytest.fixture
def wardrobe(tmp_path: Path) -> Wardrobe:
    """Create an isolated in-memory wardrobe with local mock AI."""
    database = Database(":memory:")
    return Wardrobe(
        database=database,
        ai_service=AIService(api_key=""),
        image_dir=tmp_path / "images",
    )


def create_image(directory: Path, name: str) -> Path:
    """Write a small clothing image on a removable plain background."""
    path = directory / name
    path.parent.mkdir(parents=True, exist_ok=True)
    image = Image.new("RGB", (64, 64), "white")
    ImageDraw.Draw(image).rectangle((18, 8, 45, 55), fill=(120, 70, 30))
    image.save(path)
    return path


def assert_transparent_wardrobe_image(image_data: bytes) -> None:
    """Verify uploads become PNGs with the plain background removed."""
    with Image.open(BytesIO(image_data)) as image:
        assert image.format == "PNG"
        assert image.mode == "RGBA"
        assert image.getpixel((0, 0))[3] == 0
        assert image.getpixel((30, 30))[3] == 255


def test_add_item_uses_mock_tagging_and_copies_image(
    wardrobe: Wardrobe, tmp_path: Path
) -> None:
    source = create_image(tmp_path / "uploads", "navy_blazer.png")

    item = wardrobe.add_item(source)

    stored_path = Path(item.image_path)
    assert item.name == "Navy Blazer"
    assert item.category == "Other"
    assert stored_path.parent == wardrobe.image_dir
    assert stored_path.is_file()
    assert stored_path.suffix == ".png"
    assert_transparent_wardrobe_image(stored_path.read_bytes())
    assert wardrobe.get_item(item.id) == item


def test_add_item_rejects_non_plain_background(
    wardrobe: Wardrobe, tmp_path: Path
) -> None:
    source = tmp_path / "busy-background.png"
    image = Image.new("RGB", (64, 64), "white")
    ImageDraw.Draw(image).rectangle((0, 0, 31, 63), fill="blue")
    image.save(source)

    with pytest.raises(PlainBackgroundRemovalError, match="plain, evenly lit"):
        wardrobe.add_item(
            source,
            ItemMetadata(
                name="Brown jacket",
                category="Outerwear",
                color="Brown",
                season="Winter",
                formality="Casual",
            ),
        )

    assert wardrobe.list_items() == []
    assert list(wardrobe.image_dir.iterdir()) == []


def test_add_item_rejects_invalid_image_contents(
    wardrobe: Wardrobe, tmp_path: Path
) -> None:
    source = tmp_path / "not-an-image.png"
    source.write_bytes(b"not an image")

    with pytest.raises(ValueError, match="valid image"):
        wardrobe.add_item(source)

    assert wardrobe.list_items() == []
    assert list(wardrobe.image_dir.iterdir()) == []


def test_add_item_from_bytes_supports_browser_uploads(
    wardrobe: Wardrobe, tmp_path: Path
) -> None:
    image = create_image(tmp_path, "cream-knit.png")
    image_data = image.read_bytes()

    metadata = wardrobe.analyze_image_bytes("cream-knit.png", image_data)
    item = wardrobe.add_item_from_bytes("cream-knit.png", image_data, metadata)

    stored_path = Path(item.image_path)
    assert item.name == "Cream Knit"
    assert_transparent_wardrobe_image(stored_path.read_bytes())
    assert list(wardrobe.image_dir.iterdir()) == [stored_path]


def test_list_items_filters_by_all_requested_fields(
    wardrobe: Wardrobe, tmp_path: Path
) -> None:
    first = wardrobe.add_item(
        create_image(tmp_path, "blue-shirt.png"),
        ItemMetadata(
            name="Blue shirt",
            category="Top",
            color="Blue",
            season="Summer",
            formality="Casual",
        ),
    )
    wardrobe.add_item(
        create_image(tmp_path, "blue-coat.png"),
        ItemMetadata(
            name="Blue coat",
            category="Outerwear",
            color="Blue",
            season="Winter",
            formality="Formal",
        ),
    )

    result = wardrobe.list_items(ItemFilters(category="Top", color="Blue"))

    assert result == [first]


def test_delete_item_removes_database_record_and_image(
    wardrobe: Wardrobe, tmp_path: Path
) -> None:
    item = wardrobe.add_item(create_image(tmp_path, "shirt.jpg"))
    stored_path = Path(item.image_path)
    assert stored_path.exists()

    assert wardrobe.delete_item(item.id)

    assert wardrobe.get_item(item.id) is None
    assert not stored_path.exists()
    assert not wardrobe.delete_item(item.id)


def test_item_image_can_be_loaded_and_metadata_edited(
    wardrobe: Wardrobe, tmp_path: Path
) -> None:
    source = create_image(tmp_path, "black-jeans.png")
    item = wardrobe.add_item(source)
    updated_metadata = ItemMetadata(
        name="Black denim jeans",
        category="Pants",
        color="Black",
        season="All-season",
        formality="Casual",
    )

    image_data = wardrobe.get_item_image_bytes(item.id)
    updated = wardrobe.update_item(item.id, updated_metadata)

    assert_transparent_wardrobe_image(image_data)
    assert updated is not None
    assert updated.name == "Black denim jeans"
    assert updated.image_path == item.image_path
    assert Path(updated.image_path).is_file()


def test_outfit_recommendations_work_in_mock_mode(
    wardrobe: Wardrobe, tmp_path: Path
) -> None:
    for name in ("shirt.png", "trousers.png", "jacket.png"):
        wardrobe.add_item(create_image(tmp_path, name))

    result = wardrobe.recommend_outfits("University lecture", "Cloudy", 16)

    assert 2 <= len(result.suggestions) <= 3
    available_ids = {item.id for item in wardrobe.list_items()}
    assert all(
        set(suggestion.item_ids) <= available_ids
        for suggestion in result.suggestions
    )
    assert len({frozenset(s.item_ids) for s in result.suggestions}) == len(
        result.suggestions
    )


def test_gemini_timeout_is_reported_as_service_timeout(tmp_path: Path) -> None:
    client = Mock()
    client.models.generate_content.side_effect = httpx.ReadTimeout("timed out")
    service = AIService(api_key="", client=client)
    image = create_image(tmp_path, "jacket.png")

    with pytest.raises(AIServiceTimeoutError, match="timed out"):
        service.analyze_image(image)
