"""Focused UI behavior tests using lightweight page and service doubles."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator, Sequence
from datetime import datetime
from typing import NoReturn

import flet as ft

from app import ui
from app.schemas import ItemFilters, WardrobeItem


class EmptyWardrobe:
    """Wardrobe double that fails if empty inventory reaches the recommender."""

    ai_mode = "mock"

    def list_items(self, filters: ItemFilters | None = None) -> list[WardrobeItem]:
        return []

    def recommend_outfits(self, *args: object) -> NoReturn:
        raise AssertionError("Recommendations should not run for an empty wardrobe.")


class WardrobeWithItems(EmptyWardrobe):
    """Wardrobe double with sample items for the clothing-card layout."""

    def list_items(self, filters: ItemFilters | None = None) -> list[WardrobeItem]:
        return [
            WardrobeItem(
                id=item_id,
                name=f"Piece {item_id}",
                category="Top",
                color="Brown",
                season="Winter",
                formality="Casual",
                image_path=f"piece-{item_id}.jpg",
                created_at=datetime(2026, 1, 1),
            )
            for item_id in (1, 2)
        ]

    def get_item_image_bytes(self, item_id: int) -> bytes:
        return f"image-{item_id}".encode()


class FakePage:
    """Minimal Flet page surface used to construct the UI in tests."""

    def __init__(self) -> None:
        self.services = []
        self.controls: list[ft.Control] = []

    def add(self, *controls: ft.Control) -> None:
        self.controls.extend(controls)

    def update(self) -> None:
        pass

    def show_dialog(self, dialog: ft.Control) -> None:
        pass

    def pop_dialog(self) -> None:
        return None


def _walk_controls(roots: Sequence[ft.Control]) -> Iterator[ft.Control]:
    pending = list(roots)
    seen = set()
    while pending:
        control = pending.pop()
        if id(control) in seen:
            continue
        seen.add(id(control))
        yield control
        pending.extend(getattr(control, "controls", []) or [])
        pending.extend(getattr(control, "actions", []) or [])
        content = getattr(control, "content", None)
        if content is not None and not isinstance(content, str):
            pending.append(content)


def test_empty_wardrobe_shows_helpful_outfit_message(monkeypatch) -> None:
    monkeypatch.setattr(ui, "Wardrobe", EmptyWardrobe)
    page = FakePage()
    ui.main(page)

    controls = list(_walk_controls(page.controls))
    assert any(
        isinstance(control, ft.Text)
        and control.value == "Your wardrobe is ready for its first piece."
        for control in controls
    )
    recommender_tab = next(
        control
        for control in controls
        if isinstance(control, ft.OutlinedButton)
        and control.content == "Outfit Ideas"
    )
    recommender_tab.on_click(None)
    controls = list(_walk_controls(page.controls))
    generate_button = next(
        control
        for control in controls
        if isinstance(control, ft.FilledButton)
        and control.content == "Suggest outfits"
    )

    asyncio.run(generate_button.on_click(None))

    recommendations = next(
        control
        for control in controls
        if isinstance(control, ft.Column)
        and any(
            isinstance(child, ft.Container)
            and isinstance(child.content, ft.Text)
            and "Add at least two pieces" in child.content.value
            for child in control.controls
        )
    )
    assert recommendations.controls


def test_wardrobe_images_fit_uniform_frames_without_cropping(monkeypatch) -> None:
    monkeypatch.setattr(ui, "Wardrobe", WardrobeWithItems)
    page = FakePage()
    ui.main(page)

    frames = [
        control
        for control in _walk_controls(page.controls)
        if isinstance(control, ft.Container)
        and isinstance(control.content, ft.Image)
        and control.content.semantics_label in {"Piece 1", "Piece 2"}
    ]

    assert len(frames) == 2
    assert all((frame.width, frame.height) == (260, 260) for frame in frames)
    assert all(frame.content.fit == ft.BoxFit.CONTAIN for frame in frames)
