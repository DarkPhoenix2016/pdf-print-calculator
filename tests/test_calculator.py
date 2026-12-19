"""Unit tests for PDF page adjustment and printing cost calculations."""

import pytest

from app.calculator import (
    adjust_page_count,
    calculate_paper_count,
    calculate_summary,
    calculate_total_cost,
)
from app.models import PdfDocument, PrintOptions, PrintSide, PrintType


@pytest.mark.parametrize(
    ("raw_pages", "expected"),
    [
        (0, 0),
        (1, 2),
        (2, 2),
        (7, 8),
        (15, 16),
        (48, 48),
        (99, 100),
    ],
)
def test_adjust_page_count(raw_pages: int, expected: int) -> None:
    assert adjust_page_count(raw_pages) == expected


def test_adjust_page_count_negative_raises() -> None:
    with pytest.raises(ValueError):
        adjust_page_count(-1)


@pytest.mark.parametrize(
    ("pages", "pps", "side", "expected_papers"),
    [
        # Spec worked example: 15 -> 16, Double Side (2), 2 pages/side => 16 / 4 = 4
        (15, 2, PrintSide.DOUBLE, 4),
        (48, 2, PrintSide.DOUBLE, 12),
        (7, 2, PrintSide.DOUBLE, 2),
        # Non-divisible adjusted pages round up to whole physical sheets
        (5, 2, PrintSide.DOUBLE, 2),   # 5 -> 6, ceil(6 / 4) = 2
        (1, 4, PrintSide.DOUBLE, 1),   # 1 -> 2, ceil(2 / 8) = 1
        (9, 4, PrintSide.DOUBLE, 2),   # 9 -> 10, ceil(10 / 8) = 2
        # Single-sided cases
        (15, 1, PrintSide.SINGLE, 16),
        (15, 2, PrintSide.SINGLE, 8),
        (15, 4, PrintSide.SINGLE, 4),
        (10, 4, PrintSide.SINGLE, 3),  # 10 -> 10, ceil(10 / 4) = 3
        # Higher pages per side (8, 16, 32)
        (15, 8, PrintSide.DOUBLE, 1),    # 15 -> 16, 16 / 16 = 1
        (33, 8, PrintSide.DOUBLE, 3),    # 33 -> 34, ceil(34 / 16) = 3
        (64, 16, PrintSide.DOUBLE, 2),   # 64 -> 64, 64 / 32 = 2
        (65, 32, PrintSide.DOUBLE, 2),   # 65 -> 66, ceil(66 / 64) = 2
        (64, 32, PrintSide.SINGLE, 2),   # 64 -> 64, 64 / 32 = 2
        (33, 32, PrintSide.SINGLE, 2),   # 33 -> 34, ceil(34 / 32) = 2
        (15, 32, PrintSide.DOUBLE, 1),   # 15 -> 16, ceil(16 / 64) = 1
        # Empty PDF
        (0, 2, PrintSide.DOUBLE, 0),
    ],
)
def test_calculate_paper_count(
    pages: int, pps: int, side: PrintSide, expected_papers: int
) -> None:
    assert calculate_paper_count(pages, pps, side) == expected_papers


@pytest.mark.parametrize("invalid_pps", [0, -1, 3, 6, 12, 33, 64])
def test_calculate_paper_count_rejects_unsupported_pages_per_side(
    invalid_pps: int,
) -> None:
    with pytest.raises(ValueError):
        calculate_paper_count(10, invalid_pps, PrintSide.SINGLE)


def test_calculate_summary_computes_per_pdf_individually() -> None:
    """Two 5-page PDFs must consume 2 + 2 = 4 sheets, not ceil(10/4) = 3."""
    docs = [
        PdfDocument("/tmp/a.pdf", "a.pdf", 5),
        PdfDocument("/tmp/b.pdf", "b.pdf", 5),
    ]
    options = PrintOptions(
        print_side=PrintSide.DOUBLE,
        pages_per_side=2,
        print_type=PrintType.BLACK_AND_WHITE,
    )
    summary = calculate_summary(docs, options, price_per_paper=10.00)

    assert summary.total_files == 2
    assert summary.total_pages == 10
    assert summary.total_adjusted_pages == 12
    assert summary.pages_per_paper == 4
    assert [item.paper_count for item in summary.items] == [2, 2]
    assert summary.total_papers == 4
    assert summary.total_cost == 40.00


def test_calculate_total_cost_precision() -> None:
    assert calculate_total_cost(3, 10.10) == 30.30
    assert calculate_total_cost(7, 38.55) == 269.85
    assert calculate_total_cost(0, 40.00) == 0.00
