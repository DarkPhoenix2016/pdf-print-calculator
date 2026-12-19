"""SQLite persistence layer for print types and configurable printing prices."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

from app.models import DEFAULT_PRICES, DEFAULT_PRINT_TYPES, PrintSide


def get_default_db_path() -> Path:
    """Return a writable per-user path for the SQLite settings database."""
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data:
        base_dir = Path(local_app_data) / "PDFPrintCalculator"
    else:
        base_dir = Path.home() / ".pdf_print_calculator"
    return base_dir / "settings.db"


class PriceSettingsRepository:
    """Manages print types and printing price settings stored in SQLite."""

    def __init__(self, db_path: str | os.PathLike[str] | None = None) -> None:
        self.db_path = Path(db_path) if db_path is not None else get_default_db_path()
        self.init_db()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def init_db(self) -> None:
        """Create schema and seed built-in print types and default prices."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS print_types (
                    name TEXT PRIMARY KEY,
                    is_default INTEGER NOT NULL DEFAULT 0,
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS price_settings (
                    print_side TEXT NOT NULL,
                    print_type TEXT NOT NULL,
                    price_per_paper REAL NOT NULL CHECK (price_per_paper >= 0),
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (print_side, print_type)
                )
                """
            )

            # Seed built-in print types
            for idx, name in enumerate(DEFAULT_PRINT_TYPES):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO print_types
                        (name, is_default, sort_order, created_at)
                    VALUES (?, 1, ?, ?)
                    """,
                    (name, idx, now),
                )

            # Ensure any pre-existing price_settings types are registered in print_types
            existing_rows = conn.execute(
                "SELECT DISTINCT print_type FROM price_settings"
            ).fetchall()
            next_order = len(DEFAULT_PRINT_TYPES)
            for row in existing_rows:
                pt_name = str(row["print_type"])
                conn.execute(
                    """
                    INSERT OR IGNORE INTO print_types
                        (name, is_default, sort_order, created_at)
                    VALUES (?, 0, ?, ?)
                    """,
                    (pt_name, next_order, now),
                )
                next_order += 1

            # Seed built-in default prices
            for (side, print_type), default_price in DEFAULT_PRICES.items():
                conn.execute(
                    """
                    INSERT OR IGNORE INTO price_settings
                        (print_side, print_type, price_per_paper, updated_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (side.value, print_type, default_price, now),
                )

    # ------------------------------------------------------------------
    # Print Type Management
    # ------------------------------------------------------------------
    def get_print_types(self) -> list[str]:
        """Return all print types in display order."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT name FROM print_types ORDER BY sort_order ASC, name COLLATE NOCASE ASC"
            ).fetchall()
        return [str(row["name"]) for row in rows]

    def is_default_print_type(self, name: str) -> bool:
        """Return True if the print type is one of the built-in defaults."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT is_default FROM print_types WHERE name = ?",
                (name,),
            ).fetchone()
        return bool(row and row["is_default"])

    def add_print_type(
        self,
        name: str,
        single_side_price: float = 0.0,
        double_side_price: float = 0.0,
    ) -> str:
        """Create a new custom print type along with its Single/Double side prices."""
        cleaned = " ".join(name.strip().split())
        if not cleaned:
            raise ValueError("Print type name cannot be empty.")
        if single_side_price < 0 or double_side_price < 0:
            raise ValueError("Price per paper cannot be negative.")

        single_rounded = round(float(single_side_price), 2)
        double_rounded = round(float(double_side_price), 2)
        now = datetime.now(timezone.utc).isoformat()

        with self._connect() as conn:
            duplicate = conn.execute(
                "SELECT name FROM print_types WHERE LOWER(name) = LOWER(?)",
                (cleaned,),
            ).fetchone()
            if duplicate is not None:
                raise ValueError(f"Print type '{duplicate['name']}' already exists.")

            max_row = conn.execute(
                "SELECT COALESCE(MAX(sort_order), -1) AS max_order FROM print_types"
            ).fetchone()
            next_order = int(max_row["max_order"]) + 1

            conn.execute(
                """
                INSERT INTO print_types (name, is_default, sort_order, created_at)
                VALUES (?, 0, ?, ?)
                """,
                (cleaned, next_order, now),
            )
            for side, price in (
                (PrintSide.SINGLE, single_rounded),
                (PrintSide.DOUBLE, double_rounded),
            ):
                conn.execute(
                    """
                    INSERT INTO price_settings
                        (print_side, print_type, price_per_paper, updated_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(print_side, print_type)
                    DO UPDATE SET
                        price_per_paper = excluded.price_per_paper,
                        updated_at = excluded.updated_at
                    """,
                    (side.value, cleaned, price, now),
                )
        return cleaned

    def delete_print_type(self, name: str) -> None:
        """Delete a custom print type and its associated prices."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT is_default FROM print_types WHERE name = ?",
                (name,),
            ).fetchone()
            if row is None:
                raise ValueError(f"Print type '{name}' does not exist.")
            if row["is_default"]:
                raise ValueError(f"Built-in print type '{name}' cannot be deleted.")

            conn.execute("DELETE FROM price_settings WHERE print_type = ?", (name,))
            conn.execute("DELETE FROM print_types WHERE name = ?", (name,))

    # ------------------------------------------------------------------
    # Price Settings CRUD
    # ------------------------------------------------------------------
    def get_price_combinations(self) -> list[tuple[PrintSide, str]]:
        """Return ordered (PrintSide, print_type) pairs across all print types."""
        print_types = self.get_print_types()
        return [
            (side, pt)
            for side in (PrintSide.SINGLE, PrintSide.DOUBLE)
            for pt in print_types
        ]

    def get_price(self, print_side: PrintSide, print_type: str) -> float:
        """Fetch the saved price per paper for a (print_side, print_type) pair."""
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT price_per_paper
                FROM price_settings
                WHERE print_side = ? AND print_type = ?
                """,
                (print_side.value, print_type),
            ).fetchone()
        if row is not None:
            return round(float(row["price_per_paper"]), 2)
        return DEFAULT_PRICES.get((print_side, print_type), 0.00)

    def get_all_prices(self) -> dict[tuple[PrintSide, str], float]:
        """Return all configured prices ordered by (Single Side..., Double Side...)."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT print_side, print_type, price_per_paper FROM price_settings"
            ).fetchall()

        db_values: dict[tuple[str, str], float] = {
            (str(row["print_side"]), str(row["print_type"])): round(
                float(row["price_per_paper"]), 2
            )
            for row in rows
        }

        result: dict[tuple[PrintSide, str], float] = {}
        for side, print_type in self.get_price_combinations():
            result[(side, print_type)] = db_values.get(
                (side.value, print_type),
                DEFAULT_PRICES.get((side, print_type), 0.00),
            )
        return result

    def set_price(
        self,
        print_side: PrintSide,
        print_type: str,
        price_per_paper: float,
    ) -> float:
        """Insert or update the price per paper for a specific combination."""
        if price_per_paper < 0:
            raise ValueError("Price per paper cannot be negative.")
        rounded = round(float(price_per_paper), 2)
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO price_settings
                    (print_side, print_type, price_per_paper, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(print_side, print_type)
                DO UPDATE SET
                    price_per_paper = excluded.price_per_paper,
                    updated_at = excluded.updated_at
                """,
                (print_side.value, print_type, rounded, now),
            )
        return rounded

    def reset_price(self, print_side: PrintSide, print_type: str) -> float:
        """Reset a built-in combination back to its default example price."""
        if (print_side, print_type) not in DEFAULT_PRICES:
            raise ValueError(
                f"No default example price defined for {print_side.value} / {print_type}."
            )
        default_value = DEFAULT_PRICES[(print_side, print_type)]
        return self.set_price(print_side, print_type, default_value)

    def reset_all_prices(self) -> dict[tuple[PrintSide, str], float]:
        """Reset all built-in combinations back to default example prices."""
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            for (side, print_type), default_price in DEFAULT_PRICES.items():
                conn.execute(
                    """
                    INSERT INTO price_settings
                        (print_side, print_type, price_per_paper, updated_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(print_side, print_type)
                    DO UPDATE SET
                        price_per_paper = excluded.price_per_paper,
                        updated_at = excluded.updated_at
                    """,
                    (side.value, print_type, default_price, now),
                )
        return self.get_all_prices()
