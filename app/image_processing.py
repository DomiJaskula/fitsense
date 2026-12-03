"""Local image processing for wardrobe uploads."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageOps, ImageStat, UnidentifiedImageError

BACKGROUND_THRESHOLD = 42
CORNER_CONSISTENCY_THRESHOLD = 72


class PlainBackgroundRemovalError(ValueError):
    """Raised when an image does not have a reliably removable plain background."""


def remove_plain_background(image_path: str | Path) -> bytes:
    """Return a transparent PNG by removing a consistent edge-connected background."""
    try:
        with Image.open(image_path) as source:
            source.load()
            image = ImageOps.exif_transpose(source).convert("RGBA")
    except (OSError, UnidentifiedImageError) as exc:
        raise PlainBackgroundRemovalError(
            "The image could not be opened for background removal."
        ) from exc

    if image.width < 2 or image.height < 2:
        raise PlainBackgroundRemovalError(
            "The image is too small for background removal."
        )

    colors = _corner_colors(image)
    background = tuple(
        sorted(color[channel] for color in colors)[len(colors) // 2]
        for channel in range(3)
    )
    if any(
        max(abs(color[channel] - background[channel]) for channel in range(3))
        > CORNER_CONSISTENCY_THRESHOLD
        for color in colors
    ):
        raise PlainBackgroundRemovalError(
            "Use a photo with a plain, evenly lit background around the clothing."
        )

    processed = Image.new("RGBA", image.size)
    processed.paste(image.convert("RGB"))
    fill_color = (0, 0, 0, 0)
    corners = (
        (0, 0),
        (image.width - 1, 0),
        (0, image.height - 1),
        (image.width - 1, image.height - 1),
    )
    for point in corners:
        if processed.getpixel(point)[3] != 0:
            ImageDraw.floodfill(
                processed,
                point,
                fill_color,
                thresh=BACKGROUND_THRESHOLD,
            )

    output = BytesIO()
    processed.save(output, format="PNG", optimize=True)
    return output.getvalue()


def _corner_colors(image: Image.Image) -> list[tuple[int, int, int]]:
    patch_size = min(12, image.width, image.height)
    origins = (
        (0, 0),
        (image.width - patch_size, 0),
        (0, image.height - patch_size),
        (image.width - patch_size, image.height - patch_size),
    )
    colors = []
    for left, top in origins:
        patch = image.crop((left, top, left + patch_size, top + patch_size))
        median = ImageStat.Stat(patch.convert("RGB")).median
        colors.append(tuple(round(value) for value in median[:3]))
    return colors
