"""SQLite persistence for wardrobe items."""

from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock

from app.config import DATABASE_PATH
from app.schemas import ItemFilters, ItemMetadata, WardrobeItem


class Database:
    """Create and query the local wardrobe database."""

    def __init__(self, path: str | Path = DATABASE_PATH) -> None:
        raw_path = str(path)
        self.path = (
            raw_path if raw_path == ":memory:" else str(Path(raw_path).expanduser())
        )
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)

        self._connection = sqlite3.connect(self.path, check_same_thread=False)
        self._connection.row_factory = sqlite3.Row
        self._lock = RLock()
        self.initialize()

    def initialize(self) -> None:
        """Create the wardrobe table and its browsing index if absent."""
        with self._lock, self._connection:
            self._connection.execute(
                """
                CREATE TABLE IF NOT EXISTS wardrobe_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    color TEXT NOT NULL,
                    season TEXT NOT NULL,
                    formality TEXT NOT NULL,
                    image_path TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            self._connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_wardrobe_items_filters
                ON wardrobe_items (category, color, season, formality)
                """
            )

    def add_item(
        self, metadata: ItemMetadata, image_path: str | Path
    ) -> WardrobeItem:
        """Insert an item and return the persisted record."""
        stored_path = str(image_path)
        if not stored_path.strip():
            raise ValueError("image_path must not be empty.")

        created_at = datetime.now(UTC)
        values = metadata.model_dump()
        with self._lock, self._connection:
            cursor = self._connection.execute(
                """
                INSERT INTO wardrobe_items
                    (name, category, color, season, formality, image_path, created_at)
                VALUES
                    (:name, :category, :color, :season, :formality, :image_path, :created_at)
                """,
                {
                    **values,
                    "image_path": stored_path,
                    "created_at": created_at.isoformat(),
                },
            )
            item_id = cursor.lastrowid

        if item_id is None:
            raise sqlite3.DatabaseError("SQLite did not return an ID for the new item.")
        return WardrobeItem(
            id=item_id,
            **values,
            image_path=stored_path,
            created_at=created_at,
        )

    def get_item(self, item_id: int) -> WardrobeItem | None:
        """Return one item by ID, or ``None`` if it does not exist."""
        with self._lock:
            row = self._connection.execute(
                "SELECT * FROM wardrobe_items WHERE id = ?",
                (item_id,),
            ).fetchone()
        return self._to_item(row) if row is not None else None

    def list_items(self, filters: ItemFilters | None = None) -> list[WardrobeItem]:
        """Return items matching all supplied exact-match filters."""
        filters = filters or ItemFilters()
        clauses: list[str] = []
        parameters: list[str] = []
        for field in ("category", "color", "season", "formality"):
            value = getattr(filters, field)
            if value is not None:
                clauses.append(f"{field} = ?")
                parameters.append(value)

        query = "SELECT * FROM wardrobe_items"
        if clauses:
            query += " WHERE " + " AND ".join(clauses)
        query += " ORDER BY created_at DESC, id DESC"

        with self._lock:
            rows = self._connection.execute(query, parameters).fetchall()
        return [self._to_item(row) for row in rows]

    def update_item(
        self, item_id: int, metadata: ItemMetadata, image_path: str | Path
    ) -> WardrobeItem | None:
        """Update an item's metadata and image path, returning the updated record."""
        stored_path = str(image_path)
        if not stored_path.strip():
            raise ValueError("image_path must not be empty.")

        with self._lock, self._connection:
            cursor = self._connection.execute(
                """
                UPDATE wardrobe_items
                SET name = ?, category = ?, color = ?, season = ?, formality = ?,
                    image_path = ?
                WHERE id = ?
                """,
                (
                    metadata.name,
                    metadata.category,
                    metadata.color,
                    metadata.season,
                    metadata.formality,
                    stored_path,
                    item_id,
                ),
            )
            if cursor.rowcount == 0:
                return None
            row = self._connection.execute(
                "SELECT * FROM wardrobe_items WHERE id = ?",
                (item_id,),
            ).fetchone()
        return self._to_item(row) if row is not None else None

    def delete_item(self, item_id: int) -> bool:
        """Delete one item and report whether it existed."""
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "DELETE FROM wardrobe_items WHERE id = ?",
                (item_id,),
            )
        return cursor.rowcount > 0

    def close(self) -> None:
        """Close the underlying SQLite connection."""
        with self._lock:
            self._connection.close()

    @staticmethod
    def _to_item(row: sqlite3.Row) -> WardrobeItem:
        """Convert a SQLite row to the public validated item model."""
        return WardrobeItem(
            id=row["id"],
            name=row["name"],
            category=row["category"],
            color=row["color"],
            season=row["season"],
            formality=row["formality"],
            image_path=row["image_path"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )
