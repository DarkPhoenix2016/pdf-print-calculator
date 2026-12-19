"""Unit tests for SQLite price settings persistence."""

from pathlib import Path

import pytest

from app.database import PriceSettingsRepository
from app.models import DEFAULT_PRICES, PrintSide, PrintType


def test_initial_defaults_seeded(tmp_path: Path) -> None:
    db_file = tmp_path / "settings.db"
    repo = PriceSettingsRepository(db_file)

    prices = repo.get_all_prices()
    assert prices == DEFAULT_PRICES
    assert repo.get_price(PrintSide.SINGLE, PrintType.COLOR_LASER) == 40.00
    assert repo.get_price(PrintSide.DOUBLE, PrintType.COLOR_INKJET) == 28.00


def test_prices_persist_across_reopen(tmp_path: Path) -> None:
    db_file = tmp_path / "settings.db"
    repo1 = PriceSettingsRepository(db_file)
    repo1.set_price(PrintSide.DOUBLE, PrintType.BLACK_AND_WHITE, 14.50)
    repo1.set_price(PrintSide.SINGLE, PrintType.COLOR_LASER, 45.75)

    # Re-open repository as if application restarted
    repo2 = PriceSettingsRepository(db_file)
    assert repo2.get_price(PrintSide.DOUBLE, PrintType.BLACK_AND_WHITE) == 14.50
    assert repo2.get_price(PrintSide.SINGLE, PrintType.COLOR_LASER) == 45.75
    # Unmodified combinations stay at default
    assert repo2.get_price(PrintSide.SINGLE, PrintType.COLOR_INKJET) == 30.00


def test_reset_single_and_all_prices(tmp_path: Path) -> None:
    db_file = tmp_path / "settings.db"
    repo = PriceSettingsRepository(db_file)
    repo.set_price(PrintSide.SINGLE, PrintType.BLACK_AND_WHITE, 25.00)
    repo.set_price(PrintSide.DOUBLE, PrintType.COLOR_LASER, 99.00)

    restored = repo.reset_price(PrintSide.SINGLE, PrintType.BLACK_AND_WHITE)
    assert restored == DEFAULT_PRICES[(PrintSide.SINGLE, PrintType.BLACK_AND_WHITE)]
    assert repo.get_price(PrintSide.DOUBLE, PrintType.COLOR_LASER) == 99.00

    all_restored = repo.reset_all_prices()
    assert all_restored == DEFAULT_PRICES


def test_negative_price_rejected(tmp_path: Path) -> None:
    repo = PriceSettingsRepository(tmp_path / "settings.db")
    with pytest.raises(ValueError):
        repo.set_price(PrintSide.SINGLE, PrintType.BLACK_AND_WHITE, -5.0)


def test_add_persist_and_delete_custom_print_types(tmp_path: Path) -> None:
    db_file = tmp_path / "settings.db"
    repo1 = PriceSettingsRepository(db_file)

    created = repo1.add_print_type("  Color - Glossy  ", 55.00, 50.50)
    assert created == "Color - Glossy"
    assert "Color - Glossy" in repo1.get_print_types()
    assert repo1.is_default_print_type("Color - Glossy") is False
    assert repo1.get_price(PrintSide.SINGLE, "Color - Glossy") == 55.00
    assert repo1.get_price(PrintSide.DOUBLE, "Color - Glossy") == 50.50

    # Duplicate (case-insensitive) and empty names rejected
    with pytest.raises(ValueError):
        repo1.add_print_type("color - glossy", 10.0, 10.0)
    with pytest.raises(ValueError):
        repo1.add_print_type("   ", 10.0, 10.0)

    # Survives close & reopen
    repo2 = PriceSettingsRepository(db_file)
    assert "Color - Glossy" in repo2.get_print_types()
    assert repo2.get_price(PrintSide.DOUBLE, "Color - Glossy") == 50.50

    # Built-in print types cannot be deleted
    with pytest.raises(ValueError):
        repo2.delete_print_type(PrintType.BLACK_AND_WHITE)

    # Custom print types can be deleted cleanly
    repo2.delete_print_type("Color - Glossy")
    assert "Color - Glossy" not in repo2.get_print_types()

