"""Flet desktop interface for FitSense."""

from __future__ import annotations

import asyncio

import flet as ft
from pydantic import ValidationError

from app.ai_service import AIServiceError, AIServiceTimeoutError, InvalidImageError
from app.image_processing import PlainBackgroundRemovalError
from app.schemas import ItemFilters, ItemMetadata, OutfitSuggestion, WardrobeItem
from app.wardrobe import Wardrobe, WardrobeStorageError

BACKGROUND = "#F5EFE6"
SURFACE = "#FCF9F4"
BORDER = "#E3D7C8"
ACCENT = "#8B5E3C"
LATTE = "#ECE3D6"
LATTE_TEXT = "#4A3728"
INK = "#2C211B"
MUTED = "#6F5D50"
ERROR = "#9A493E"
IMAGE_EXTENSIONS = ["bmp", "gif", "jpeg", "jpg", "png", "tif", "tiff", "webp"]


def main(page: ft.Page) -> None:
    """Build and start the desktop UI."""
    wardrobe = Wardrobe()
    page.title = "FitSense"
    page.theme = ft.Theme(color_scheme_seed=ACCENT)
    page.theme_mode = ft.ThemeMode.LIGHT
    page.bgcolor = BACKGROUND
    page.padding = 0

    primary_button_style = ft.ButtonStyle(
        bgcolor=ACCENT,
        color=SURFACE,
        padding=ft.Padding.symmetric(horizontal=18, vertical=12),
    )
    secondary_button_style = ft.ButtonStyle(
        bgcolor=LATTE,
        color=LATTE_TEXT,
        side=ft.BorderSide(width=1, color=BORDER),
        padding=ft.Padding.symmetric(horizontal=16, vertical=10),
    )

    file_picker = ft.FilePicker()
    page.services.append(file_picker)

    selected_image_path: str | None = None
    selected_image_name: str | None = None
    selected_image_bytes: bytes | None = None

    def show_message(message: str, *, error: bool = False) -> None:
        page.show_dialog(
            ft.SnackBar(
                content=ft.Text(message, color=SURFACE),
                bgcolor=ERROR if error else ACCENT,
                duration=4000,
            )
        )

    def friendly_error(exc: Exception, action: str) -> str:
        if isinstance(exc, AIServiceTimeoutError):
            return f"Gemini took too long to {action}. Please try again."
        if isinstance(exc, AIServiceError):
            details = str(exc).casefold()
            if "503" in details or "unavailable" in details:
                return "Gemini is temporarily busy. Please try again shortly."
            if "404" in details or "not_found" in details:
                return (
                    "The configured Gemini model is unavailable. Check "
                    "GEMINI_MODEL in your .env file."
                )
            if "401" in details or "403" in details or "permission_denied" in details:
                return (
                    "Gemini rejected the API key or its permissions. Check "
                    "GEMINI_API_KEY in your .env file."
                )
            return (
                f"Gemini could not {action}. Check your API key and model, "
                f"then try again. Details: {exc}"
            )
        if isinstance(exc, InvalidImageError):
            return (
                "Choose a valid, non-empty image in JPG, PNG, GIF, WebP, "
                "BMP, or TIFF format."
            )
        if isinstance(exc, PlainBackgroundRemovalError):
            return str(exc)
        if isinstance(exc, WardrobeStorageError):
            return (
                f"FitSense could not {action} because local image storage is "
                f"unavailable. Check data/images and its permissions. Details: {exc}"
            )
        if isinstance(exc, OSError):
            return f"FitSense could not {action} because a local file is unavailable."
        return f"Could not {action}: {exc}"

    category_filter = ft.Dropdown(
        label="Category",
        value="",
        options=[ft.DropdownOption(key="", text="All categories")],
        on_select=lambda _event: refresh_items(),
        filled=True,
        fill_color=SURFACE,
        border_color=BORDER,
        focused_border_color=ACCENT,
        color=INK,
        col={"xs": 12, "sm": 6, "md": 3},
    )
    season_filter = ft.Dropdown(
        label="Season",
        value="",
        options=[ft.DropdownOption(key="", text="All seasons")],
        on_select=lambda _event: refresh_items(),
        filled=True,
        fill_color=SURFACE,
        border_color=BORDER,
        focused_border_color=ACCENT,
        color=INK,
        col={"xs": 12, "sm": 6, "md": 3},
    )
    color_filter = ft.Dropdown(
        label="Color",
        value="",
        options=[ft.DropdownOption(key="", text="All colors")],
        on_select=lambda _event: refresh_items(),
        filled=True,
        fill_color=SURFACE,
        border_color=BORDER,
        focused_border_color=ACCENT,
        color=INK,
        col={"xs": 12, "sm": 6, "md": 3},
    )
    formality_filter = ft.Dropdown(
        label="Formality",
        value="",
        options=[ft.DropdownOption(key="", text="All levels")],
        on_select=lambda _event: refresh_items(),
        filled=True,
        fill_color=SURFACE,
        border_color=BORDER,
        focused_border_color=ACCENT,
        color=INK,
        col={"xs": 12, "sm": 6, "md": 3},
    )

    item_grid = ft.GridView(
        expand=True,
        max_extent=320,
        child_aspect_ratio=0.76,
        spacing=16,
        run_spacing=16,
        padding=4,
    )
    item_count = ft.Text("0 pieces", size=13, color=MUTED)
    empty_state_title = ft.Text(
        "Your wardrobe is ready for its first piece.",
        size=16,
        color=MUTED,
        text_align=ft.TextAlign.CENTER,
    )
    empty_state_description = ft.Text(
        "Add a clothing photo above to get started.",
        size=13,
        color=MUTED,
        text_align=ft.TextAlign.CENTER,
    )
    empty_state = ft.Container(
        content=ft.Column(
            [
                ft.Icon(ft.Icons.CHECKROOM_OUTLINED, size=34, color=MUTED),
                empty_state_title,
                empty_state_description,
            ],
            horizontal_alignment=ft.CrossAxisAlignment.CENTER,
            spacing=8,
        ),
        alignment=ft.Alignment(0, 0),
        expand=True,
        visible=False,
    )

    selected_file_label = ft.Text("No image selected", size=13, color=MUTED)
    selected_image_preview = ft.Image(
        src="",
        width=78,
        height=108,
        fit=ft.BoxFit.CONTAIN,
        border_radius=10,
        visible=False,
        error_content=ft.Icon(ft.Icons.IMAGE_OUTLINED, color=MUTED),
        semantics_label="Selected clothing photo",
    )
    name_field = ft.TextField(
        label="Item name",
        expand=True,
        filled=True,
        fill_color=SURFACE,
        border_color=BORDER,
        focused_border_color=ACCENT,
        color=INK,
    )
    category_field = ft.TextField(
        label="Category",
        expand=True,
        filled=True,
        fill_color=SURFACE,
        border_color=BORDER,
        focused_border_color=ACCENT,
        color=INK,
    )
    color_field = ft.TextField(
        label="Color",
        expand=True,
        filled=True,
        fill_color=SURFACE,
        border_color=BORDER,
        focused_border_color=ACCENT,
        color=INK,
    )
    season_field = ft.TextField(
        label="Season",
        expand=True,
        filled=True,
        fill_color=SURFACE,
        border_color=BORDER,
        focused_border_color=ACCENT,
        color=INK,
    )
    formality_field = ft.TextField(
        label="Formality",
        expand=True,
        filled=True,
        fill_color=SURFACE,
        border_color=BORDER,
        focused_border_color=ACCENT,
        color=INK,
    )
    metadata_form = ft.Container(
        content=ft.Column(
            [
                ft.Text("Review the details", size=16, weight=ft.FontWeight.W_600),
                ft.ResponsiveRow(
                    controls=[
                        ft.Container(content=name_field, col={"xs": 12, "md": 6}),
                        ft.Container(content=category_field, col={"xs": 12, "md": 6}),
                        ft.Container(content=color_field, col={"xs": 12, "md": 4}),
                        ft.Container(content=season_field, col={"xs": 12, "md": 4}),
                        ft.Container(content=formality_field, col={"xs": 12, "md": 4}),
                    ],
                    spacing=12,
                    run_spacing=0,
                ),
            ],
            spacing=12,
        ),
        visible=False,
    )
    analyze_progress = ft.ProgressRing(visible=False, width=20, height=20)
    save_progress = ft.ProgressRing(visible=False, width=20, height=20)
    analyze_button = ft.OutlinedButton(
        "Auto-fill details",
        style=secondary_button_style,
        disabled=True,
    )
    save_button = ft.FilledButton(
        "Save to wardrobe",
        icon=ft.Icons.ADD,
        style=primary_button_style,
        visible=False,
    )

    def handle_image_selection(event: ft.FilePickerResultEvent) -> None:
        nonlocal selected_image_path, selected_image_name, selected_image_bytes
        if not event.files:
            return
        selected_file = event.files[0]
        selected_image_path = selected_file.path
        selected_image_name = selected_file.name
        selected_image_bytes = selected_file.bytes
        preview_source = selected_image_path or selected_image_bytes
        if preview_source is None:
            show_message("The selected image could not be read.", error=True)
            return

        selected_file_label.value = selected_image_name
        selected_image_preview.src = preview_source
        selected_image_preview.visible = True
        analyze_button.disabled = False
        metadata_form.visible = False
        save_button.visible = False
        page.update()

    file_picker.on_result = handle_image_selection

    async def analyze_selected_image(_event: object) -> None:
        if selected_image_path is None and (
            selected_image_name is None or selected_image_bytes is None
        ):
            show_message("Choose a clothing photo first.", error=True)
            return
        analyze_button.disabled = True
        analyze_progress.visible = True
        page.update()
        try:
            if selected_image_path is not None:
                metadata = await asyncio.to_thread(
                    wardrobe.analyze_image, selected_image_path
                )
            else:
                metadata = await asyncio.to_thread(
                    wardrobe.analyze_image_bytes,
                    selected_image_name,
                    selected_image_bytes,
                )
            name_field.value = metadata.name
            category_field.value = metadata.category
            color_field.value = metadata.color
            season_field.value = metadata.season
            formality_field.value = metadata.formality
            metadata_form.visible = True
            save_button.visible = True
            show_message("Details are ready. Review them before saving.")
        except Exception as exc:
            show_message(friendly_error(exc, "analyze this photo"), error=True)
        finally:
            analyze_button.disabled = False
            analyze_progress.visible = False
            page.update()

    async def save_item(_event: object) -> None:
        nonlocal selected_image_path, selected_image_name, selected_image_bytes
        if selected_image_path is None and (
            selected_image_name is None or selected_image_bytes is None
        ):
            show_message("Choose a clothing photo first.", error=True)
            return
        try:
            metadata = ItemMetadata(
                name=name_field.value,
                category=category_field.value,
                color=color_field.value,
                season=season_field.value,
                formality=formality_field.value,
            )
        except ValidationError as exc:
            show_message(f"Please complete the item details: {exc}", error=True)
            return

        save_button.disabled = True
        save_progress.visible = True
        page.update()
        try:
            if selected_image_path is not None:
                await asyncio.to_thread(
                    wardrobe.add_item, selected_image_path, metadata
                )
            else:
                await asyncio.to_thread(
                    wardrobe.add_item_from_bytes,
                    selected_image_name,
                    selected_image_bytes,
                    metadata,
                )
            selected_image_preview.visible = False
            selected_file_label.value = "No image selected"
            metadata_form.visible = False
            save_button.visible = False
            analyze_button.disabled = True
            selected_image_path = None
            selected_image_name = None
            selected_image_bytes = None
            if refresh_items(show_errors=False):
                show_message("Item added to your wardrobe.")
            else:
                show_message(
                    "Item added, but the wardrobe could not be refreshed.",
                    error=True,
                )
        except Exception as exc:
            show_message(friendly_error(exc, "add this item"), error=True)
        finally:
            save_button.disabled = False
            save_progress.visible = False
            page.update()

    analyze_button.on_click = analyze_selected_image
    save_button.on_click = save_item

    async def delete_item(item: WardrobeItem) -> None:
        try:
            deleted = await asyncio.to_thread(wardrobe.delete_item, item.id)
            if deleted:
                if refresh_items(show_errors=False):
                    show_message(f"{item.name} was removed.")
                else:
                    show_message(
                        f"{item.name} was removed, but the wardrobe could not "
                        "be refreshed.",
                        error=True,
                    )
            else:
                show_message("This item was already removed.", error=True)
        except Exception as exc:
            show_message(friendly_error(exc, "delete this item"), error=True)

    def item_image(item: WardrobeItem, width: int, height: int) -> ft.Control:
        try:
            image_data = wardrobe.get_item_image_bytes(item.id)
        except (LookupError, WardrobeStorageError) as exc:
            show_message(friendly_error(exc, "load this item's photo"), error=True)
            image_content: ft.Control = ft.Icon(
                ft.Icons.IMAGE_OUTLINED,
                size=34,
                color=MUTED,
            )
        else:
            image_content = ft.Image(
                src=image_data,
                width=width,
                height=height,
                fit=ft.BoxFit.CONTAIN,
                border_radius=10,
                semantics_label=item.name,
                error_content=ft.Icon(ft.Icons.IMAGE_OUTLINED, color=MUTED),
            )
        return ft.Container(
            content=image_content,
            bgcolor=LATTE,
            alignment=ft.Alignment(0, 0),
            width=width,
            height=height,
            border_radius=10,
        )

    def edit_item(item: WardrobeItem) -> None:
        name_input = ft.TextField(
            label="Item name",
            value=item.name,
            filled=True,
            fill_color=SURFACE,
            border_color=BORDER,
            focused_border_color=ACCENT,
            color=INK,
        )
        category_input = ft.TextField(
            label="Category",
            value=item.category,
            filled=True,
            fill_color=SURFACE,
            border_color=BORDER,
            focused_border_color=ACCENT,
            color=INK,
        )
        color_input = ft.TextField(
            label="Color",
            value=item.color,
            filled=True,
            fill_color=SURFACE,
            border_color=BORDER,
            focused_border_color=ACCENT,
            color=INK,
        )
        season_input = ft.TextField(
            label="Season",
            value=item.season,
            filled=True,
            fill_color=SURFACE,
            border_color=BORDER,
            focused_border_color=ACCENT,
            color=INK,
        )
        formality_input = ft.TextField(
            label="Formality",
            value=item.formality,
            filled=True,
            fill_color=SURFACE,
            border_color=BORDER,
            focused_border_color=ACCENT,
            color=INK,
        )

        async def save_changes(_event: object) -> None:
            try:
                metadata = ItemMetadata(
                    name=name_input.value,
                    category=category_input.value,
                    color=color_input.value,
                    season=season_input.value,
                    formality=formality_input.value,
                )
            except ValidationError as exc:
                show_message(f"Please complete the item details: {exc}", error=True)
                return

            try:
                updated = await asyncio.to_thread(
                    wardrobe.update_item, item.id, metadata
                )
                page.pop_dialog()
                if updated is None:
                    show_message("This item no longer exists.", error=True)
                    return
                if refresh_items(show_errors=False):
                    show_message(f"{updated.name} was updated.")
                else:
                    show_message(
                        f"{updated.name} was updated, but the wardrobe could not "
                        "be refreshed.",
                        error=True,
                    )
            except Exception as exc:
                show_message(friendly_error(exc, "save these changes"), error=True)

        page.show_dialog(
            ft.AlertDialog(
                modal=True,
                bgcolor=SURFACE,
                title=ft.Text(f"Edit {item.name}", color=INK),
                content=ft.Column(
                    [
                        name_input,
                        category_input,
                        color_input,
                        season_input,
                        formality_input,
                    ],
                    tight=True,
                    spacing=8,
                    scroll=ft.ScrollMode.AUTO,
                ),
                actions=[
                    ft.TextButton(
                        "Cancel",
                        style=secondary_button_style,
                        on_click=lambda _event: page.pop_dialog(),
                    ),
                    ft.FilledButton(
                        "Save changes",
                        style=primary_button_style,
                        on_click=save_changes,
                    ),
                ],
                actions_alignment=ft.MainAxisAlignment.END,
            )
        )

    def item_card(item: WardrobeItem) -> ft.Control:
        tags = ft.Row(
            controls=[
                ft.Container(
                    content=ft.Text(label, size=11, color=LATTE_TEXT),
                    bgcolor=LATTE,
                    border_radius=20,
                    padding=ft.Padding.symmetric(horizontal=9, vertical=5),
                )
                for label in (item.category, item.color, item.season, item.formality)
            ],
            wrap=True,
            spacing=5,
            run_spacing=5,
        )
        return ft.Card(
            content=ft.Container(
                content=ft.Column(
                    [
                        item_image(item, 260, 260),
                        ft.Row(
                            [
                                ft.Text(
                                    item.name,
                                    size=16,
                                    weight=ft.FontWeight.W_600,
                                    color=INK,
                                    expand=True,
                                    max_lines=1,
                                    overflow=ft.TextOverflow.ELLIPSIS,
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.EDIT_OUTLINED,
                                    icon_color=ACCENT,
                                    tooltip="Edit item",
                                    on_click=lambda _event: edit_item(item),
                                ),
                                ft.IconButton(
                                    icon=ft.Icons.DELETE_OUTLINE,
                                    icon_color=ERROR,
                                    tooltip="Delete item",
                                    on_click=lambda _event: page.run_task(
                                        delete_item, item
                                    ),
                                ),
                            ],
                            vertical_alignment=ft.CrossAxisAlignment.CENTER,
                            spacing=4,
                        ),
                        tags,
                    ],
                    spacing=10,
                    tight=True,
                ),
                padding=16,
                bgcolor=SURFACE,
                border_radius=14,
                border=ft.Border.all(1, BORDER),
            ),
            elevation=0,
        )

    def _set_filter_options(
        control: ft.Dropdown,
        values: set[str],
        all_label: str,
    ) -> None:
        selected = control.value
        options = [ft.DropdownOption(key="", text=all_label)]
        options.extend(
            ft.DropdownOption(key=value, text=value)
            for value in sorted(values, key=str.casefold)
        )
        control.options = options
        if selected not in {option.key for option in options}:
            control.value = ""

    def refresh_items(
        _event: object | None = None,
        *,
        show_errors: bool = True,
    ) -> bool:
        try:
            all_items = wardrobe.list_items()
            _set_filter_options(
                category_filter,
                {item.category for item in all_items},
                "All categories",
            )
            _set_filter_options(
                season_filter,
                {item.season for item in all_items},
                "All seasons",
            )
            _set_filter_options(
                color_filter,
                {item.color for item in all_items},
                "All colors",
            )
            _set_filter_options(
                formality_filter,
                {item.formality for item in all_items},
                "All levels",
            )

            filters = ItemFilters(
                category=category_filter.value or None,
                season=season_filter.value or None,
                color=color_filter.value or None,
                formality=formality_filter.value or None,
            )
            items = wardrobe.list_items(filters) if all_items else []
        except Exception as exc:
            item_grid.controls = []
            item_grid.visible = False
            empty_state.visible = False
            if show_errors:
                show_message(friendly_error(exc, "load the wardrobe"), error=True)
            page.update()
            return False

        item_grid.controls = [item_card(item) for item in items]
        item_count.value = f"{len(items)} {'piece' if len(items) == 1 else 'pieces'}"
        if not all_items:
            empty_state_title.value = "Your wardrobe is ready for its first piece."
            empty_state_description.value = "Add a clothing photo above to get started."
        elif not items:
            empty_state_title.value = "No items match these filters."
            empty_state_description.value = "Reset filters or choose different options."
        empty_state.visible = not items
        item_grid.visible = bool(items)
        page.update()
        return True

    def reset_filters(_event: object) -> None:
        for control in (
            category_filter,
            season_filter,
            color_filter,
            formality_filter,
        ):
            control.value = ""
        refresh_items()

    filter_bar = ft.ResponsiveRow(
        controls=[
            category_filter,
            season_filter,
            color_filter,
            formality_filter,
        ],
        spacing=12,
        run_spacing=0,
    )
    add_card = ft.Container(
        content=ft.Column(
            [
                ft.Row(
                    [
                        ft.Container(
                            content=ft.Icon(
                                ft.Icons.ADD_PHOTO_ALTERNATE_OUTLINED,
                                color=ACCENT,
                                size=20,
                            ),
                            bgcolor=LATTE,
                            border_radius=12,
                            padding=10,
                        ),
                        ft.Column(
                            [
                                ft.Text(
                                    "Add a piece",
                                    size=18,
                                    weight=ft.FontWeight.W_600,
                                    color=INK,
                                ),
                                ft.Text(
                                    "Upload a clothing photo on a plain, contrasting "
                                    "background to auto-fill details and remove it.",
                                    size=13,
                                    color=MUTED,
                                ),
                            ],
                            spacing=3,
                            expand=True,
                        ),
                    ],
                    spacing=12,
                ),
                ft.Row(
                    [
                        ft.OutlinedButton(
                            "Choose photo",
                            icon=ft.Icons.ADD_PHOTO_ALTERNATE_OUTLINED,
                            style=secondary_button_style,
                            action=ft.PickFiles(
                                file_picker,
                                dialog_title="Choose a clothing photo",
                                file_type=ft.FilePickerFileType.IMAGE,
                                allowed_extensions=IMAGE_EXTENSIONS,
                                allow_multiple=False,
                                with_data=True,
                            ),
                        ),
                        selected_image_preview,
                        selected_file_label,
                        analyze_button,
                        analyze_progress,
                        save_button,
                        save_progress,
                    ],
                    wrap=True,
                    run_spacing=10,
                    vertical_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                metadata_form,
            ],
            spacing=16,
        ),
        bgcolor=SURFACE,
        border_radius=14,
        padding=20,
        border=ft.Border.all(1, BORDER),
    )
    wardrobe_view = ft.Column(
        [
            add_card,
            ft.Row(
                [
                    ft.Column(
                        [
                            ft.Text(
                                "Your wardrobe",
                                size=22,
                                weight=ft.FontWeight.W_600,
                                color=INK,
                            ),
                            item_count,
                        ],
                        spacing=2,
                    ),
                    ft.OutlinedButton(
                        "Reset filters",
                        icon=ft.Icons.TUNE_ROUNDED,
                        style=secondary_button_style,
                        on_click=reset_filters,
                    ),
                ],
                alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                vertical_alignment=ft.CrossAxisAlignment.CENTER,
            ),
            filter_bar,
            empty_state,
            item_grid,
        ],
        spacing=16,
        expand=True,
    )

    occasion_field = ft.Dropdown(
        label="Occasion",
        value="University Lecture",
        editable=True,
        options=[
            ft.DropdownOption(key=value, text=value)
            for value in ("University Lecture", "Casual", "Formal", "Sport", "Date")
        ],
        filled=True,
        fill_color=SURFACE,
        border_color=BORDER,
        focused_border_color=ACCENT,
        color=INK,
        col={"xs": 12, "md": 4},
    )
    weather_field = ft.Dropdown(
        label="Weather",
        value="Mild / Spring-Autumn",
        editable=True,
        options=[
            ft.DropdownOption(key=value, text=value)
            for value in (
                "Cold / Winter",
                "Mild / Spring-Autumn",
                "Hot / Summer",
            )
        ],
        filled=True,
        fill_color=SURFACE,
        border_color=BORDER,
        focused_border_color=ACCENT,
        color=INK,
        col={"xs": 12, "md": 5},
    )
    temperature_field = ft.TextField(
        label="Temperature (C)",
        value="16",
        keyboard_type=ft.KeyboardType.NUMBER,
        filled=True,
        fill_color=SURFACE,
        border_color=BORDER,
        focused_border_color=ACCENT,
        col={"xs": 12, "md": 3},
    )
    outfit_progress = ft.ProgressRing(visible=False, width=22, height=22)
    recommendations_column = ft.Column(spacing=14, scroll=ft.ScrollMode.AUTO, expand=True)

    def recommendation_card(
        suggestion: OutfitSuggestion,
        items_by_id: dict[int, WardrobeItem],
        index: int,
    ) -> ft.Control:
        matched_items = [
            items_by_id[item_id]
            for item_id in suggestion.item_ids
            if item_id in items_by_id
        ]
        item_tiles = [
            ft.Container(
                content=ft.Column(
                    [
                        item_image(item, 76, 92),
                        ft.Text(
                            item.name,
                            size=12,
                            color=INK,
                            width=100,
                            max_lines=2,
                            overflow=ft.TextOverflow.ELLIPSIS,
                        ),
                    ],
                    spacing=5,
                    horizontal_alignment=ft.CrossAxisAlignment.CENTER,
                ),
                padding=8,
                bgcolor=LATTE,
                border_radius=12,
            )
            for item in matched_items
        ]
        return ft.Container(
            content=ft.Column(
                [
                    ft.Row(
                        [
                            ft.Container(
                                content=ft.Text(
                                    f"Outfit {index}",
                                    size=11,
                                    weight=ft.FontWeight.W_600,
                                    color=LATTE_TEXT,
                                ),
                                bgcolor=LATTE,
                                border_radius=20,
                                padding=ft.Padding.symmetric(
                                    horizontal=10, vertical=6
                                ),
                            ),
                            ft.Text(
                                f"{len(matched_items)} items",
                                size=12,
                                color=MUTED,
                            ),
                        ],
                        alignment=ft.MainAxisAlignment.SPACE_BETWEEN,
                    ),
                    ft.Row(item_tiles, wrap=True, spacing=10, run_spacing=10),
                    ft.Text(
                        suggestion.explanation,
                        size=14,
                        color=INK,
                    ),
                ],
                spacing=14,
            ),
            bgcolor=SURFACE,
            border_radius=14,
            border=ft.Border.all(1, BORDER),
            padding=16,
        )

    async def generate_outfits(_event: object) -> None:
        try:
            temperature = float(temperature_field.value)
            occasion = occasion_field.value or ""
            weather = weather_field.value or ""
        except (TypeError, ValueError):
            show_message("Enter a valid temperature in degrees Celsius.", error=True)
            return
        if not occasion.strip() or not weather.strip():
            show_message("Enter both an occasion and weather conditions.", error=True)
            return

        generate_button.disabled = True
        outfit_progress.visible = True
        recommendations_column.controls.clear()
        recommendations_column.controls.append(
            ft.Text("Putting together your looks…", color=MUTED)
        )
        page.update()
        try:
            inventory = await asyncio.to_thread(wardrobe.list_items)
            if len(inventory) < 2:
                recommendations_column.controls = [
                    ft.Container(
                        content=ft.Text(
                            "Add at least two pieces to your wardrobe before "
                            "asking for outfit ideas.",
                            color=MUTED,
                        ),
                        bgcolor=SURFACE,
                        border_radius=12,
                        padding=16,
                    )
                ]
                return
            result = await asyncio.to_thread(
                wardrobe.recommend_outfits,
                occasion,
                weather,
                temperature,
            )
            items_by_id = {item.id: item for item in inventory}
            recommendations_column.controls = [
                recommendation_card(suggestion, items_by_id, index)
                for index, suggestion in enumerate(result.suggestions, start=1)
            ]
        except Exception as exc:
            recommendations_column.controls = [
                ft.Container(
                    content=ft.Text(
                        friendly_error(exc, "generate outfit ideas"),
                        color=ERROR,
                    ),
                    bgcolor="#F8EDE8",
                    border_radius=14,
                    border=ft.Border.all(1, BORDER),
                    padding=16,
                )
            ]
        finally:
            generate_button.disabled = False
            outfit_progress.visible = False
            page.update()

    generate_button = ft.FilledButton(
        "Suggest outfits",
        icon=ft.Icons.CHECKROOM_OUTLINED,
        style=primary_button_style,
        on_click=generate_outfits,
    )
    outfits_view = ft.Column(
        [
            ft.Container(
                content=ft.Column(
                    [
                        ft.Text(
                            "Plan an outfit",
                            size=22,
                            weight=ft.FontWeight.W_600,
                            color=INK,
                        ),
                        ft.Text(
                            "Choose an occasion and conditions; recommendations use "
                            "the pieces you already own.",
                            color=MUTED,
                            size=13,
                        ),
                        ft.ResponsiveRow(
                            controls=[
                                occasion_field,
                                weather_field,
                                temperature_field,
                            ],
                            spacing=12,
                            run_spacing=0,
                        ),
                        ft.Row([generate_button, outfit_progress], spacing=12),
                    ],
                    spacing=14,
                ),
                bgcolor=SURFACE,
                border_radius=14,
                padding=20,
                border=ft.Border.all(1, BORDER),
            ),
            recommendations_column,
        ],
        spacing=16,
        expand=True,
    )

    view_host = ft.Container(content=wardrobe_view, expand=True)
    navigation = ft.Row(spacing=8)

    def switch_view(index: int) -> None:
        view_host.content = wardrobe_view if index == 0 else outfits_view
        navigation.controls = [
            ft.FilledButton(
                "Wardrobe",
                icon=ft.Icons.CHECKROOM_OUTLINED,
                style=primary_button_style,
                on_click=lambda _event: switch_view(0),
            )
            if index == 0
            else ft.OutlinedButton(
                "Wardrobe",
                icon=ft.Icons.CHECKROOM_OUTLINED,
                style=secondary_button_style,
                on_click=lambda _event: switch_view(0),
            ),
            ft.FilledButton(
                "Outfit Ideas",
                icon=ft.Icons.CHECKROOM_OUTLINED,
                style=primary_button_style,
                on_click=lambda _event: switch_view(1),
            )
            if index == 1
            else ft.OutlinedButton(
                "Outfit Ideas",
                icon=ft.Icons.CHECKROOM_OUTLINED,
                style=secondary_button_style,
                on_click=lambda _event: switch_view(1),
            ),
        ]
        page.update()

    local_mode_note = ft.Text(
        "Local mode · Add a Gemini key to enable online suggestions.",
        size=11,
        color=MUTED,
        visible=wardrobe.ai_mode == "mock",
    )
    page.add(
        ft.Row(
            controls=[
                ft.Container(
                    content=ft.Column(
                        [
                            ft.Column(
                                [
                                    ft.Text(
                                        "FitSense",
                                        size=30,
                                        weight=ft.FontWeight.W_700,
                                        color=INK,
                                    ),
                                    ft.Text(
                                        "Personal wardrobe & daily outfit planner",
                                        size=14,
                                        color=MUTED,
                                    ),
                                ],
                                spacing=2,
                            ),
                            navigation,
                            view_host,
                            local_mode_note,
                        ],
                        spacing=18,
                        expand=True,
                    ),
                    max_width=1020,
                    expand=True,
                    padding=ft.Padding.symmetric(horizontal=24, vertical=24),
                )
            ],
            alignment=ft.MainAxisAlignment.CENTER,
            vertical_alignment=ft.CrossAxisAlignment.STRETCH,
            expand=True,
        )
    )

    switch_view(0)
    refresh_items()


def _run_app() -> None:
    """Run Flet using the entry point available in the installed version."""
    runner = getattr(ft, "run", None)
    if runner is None:
        runner = getattr(ft, "app", None)
    if not callable(runner):
        raise RuntimeError("The installed Flet version has no supported app runner.")
    runner(main)


if __name__ == "__main__":
    _run_app()
