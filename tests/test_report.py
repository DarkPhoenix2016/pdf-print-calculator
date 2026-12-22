"""Unit tests for report HTML generation, per-PDF costs, and page-range helpers."""

from __future__ import annotations

from datetime import datetime
import pytest

from app.calculator import calculate_summary
from app.models import PdfDocument, PrintOptions, PrintSide, PrintType
from app.report import (
    ReportContentMode,
    ReportRenderOptions,
    build_report_html,
    build_summary_text,
    compute_booklet_spreads,
    filter_page_sequence,
    parse_page_range,
)


def _sample_summary():
    docs = [
        PdfDocument("/tmp/Proposal.pdf", "Proposal.pdf", 15),
        PdfDocument("/tmp/Notes.pdf", "Notes.pdf", 48),
        PdfDocument("/tmp/Report.pdf", "Report.pdf", 7),
    ]
    options = PrintOptions(
        print_side=PrintSide.DOUBLE,
        pages_per_side=2,
        print_type=PrintType.BLACK_AND_WHITE,
    )
    summary = calculate_summary(docs, options, price_per_paper=10.00)
    return summary, options


def test_per_pdf_cost_fields_match_summary_total() -> None:
    summary, _ = _sample_summary()
    # 15->16 (4 papers * 10 = 40), 48->48 (12 * 10 = 120), 7->8 (2 * 10 = 20)
    assert [item.cost_per_paper for item in summary.items] == [10.00, 10.00, 10.00]
    assert [item.cost for item in summary.items] == [40.00, 120.00, 20.00]
    assert sum(item.cost for item in summary.items) == summary.total_cost == 180.00


def test_report_html_contains_all_required_columns_and_sum_row() -> None:
    summary, options = _sample_summary()
    html = build_report_html(
        summary,
        options,
        generated_at=datetime(2026, 12, 22, 14, 0),
    )

    # Required column headers
    assert "Name (PDF File)" in html
    assert "Page Count" in html
    assert "Paper Count" in html
    assert "Cost Per Paper (LKR)" in html
    assert "Cost for PDF (LKR)" in html

    # Row data for each PDF
    assert "Proposal.pdf" in html
    assert "Notes.pdf" in html
    assert "Report.pdf" in html
    assert "40.00" in html
    assert "120.00" in html
    assert "20.00" in html

    # Final sum row across all PDFs
    assert "Total (3 PDF Files)" in html
    assert "70" in html
    assert "18" in html
    assert "LKR 180.00" in html


def test_report_html_supports_grayscale_save_ink_and_content_modes() -> None:
    summary, options = _sample_summary()

    gray_html = build_report_html(
        summary,
        options,
        render_options=ReportRenderOptions(grayscale=True),
    )
    assert "#eff6ff" not in gray_html
    assert "#dcfce7" not in gray_html

    ink_html = build_report_html(
        summary,
        options,
        render_options=ReportRenderOptions(save_ink=True),
    )
    assert "background-color: #ffffff;" in ink_html

    table_only = build_report_html(
        summary,
        options,
        render_options=ReportRenderOptions(content_mode=ReportContentMode.TABLE_ONLY),
    )
    assert "table class=\"summary\"" not in table_only
    assert "Total (3 PDF Files)" in table_only

    detailed = build_report_html(
        summary,
        options,
        render_options=ReportRenderOptions(content_mode=ReportContentMode.DETAILED),
    )
    assert "Adjusted Pages" in detailed
    assert "Pages / Side" in detailed


def test_build_summary_text_includes_per_pdf_cost_and_total() -> None:
    summary, options = _sample_summary()
    text = build_summary_text(summary, options, manual_price_override=True)
    assert "Proposal.pdf" in text
    assert "Cost: LKR 40.00" in text
    assert "Cost: LKR 120.00" in text
    assert "Total Cost: LKR 180.00" in text
    assert "(Manual Override)" in text


@pytest.mark.parametrize(
    ("spec", "max_pages", "expected"),
    [
        ("1", 5, [1]),
        ("1 - 4", 5, [1, 2, 3, 4]),
        ("1-3, 5", 5, [1, 2, 3, 5]),
        ("3-1", 5, [3, 2, 1]),
        ("2, 2, 1-3", 5, [2, 1, 3]),
    ],
)
def test_parse_page_range_valid(spec: str, max_pages: int, expected: list[int]) -> None:
    assert parse_page_range(spec, max_pages) == expected


@pytest.mark.parametrize(
    ("spec", "max_pages"),
    [
        ("", 5),
        ("0", 5),
        ("1-6", 5),
        ("a-b", 5),
        ("1,,2", 5),
        ("1-2-3", 5),
    ],
)
def test_parse_page_range_invalid(spec: str, max_pages: int) -> None:
    with pytest.raises(ValueError):
        parse_page_range(spec, max_pages)


def test_filter_page_sequence_odd_even_and_reverse() -> None:
    assert filter_page_sequence([1, 2, 3, 4, 5], subset="odd") == [1, 3, 5]
    assert filter_page_sequence([1, 2, 3, 4, 5], subset="even") == [2, 4]
    assert filter_page_sequence([1, 2, 3, 4], subset="all", reverse=True) == [4, 3, 2, 1]


def test_compute_booklet_spreads() -> None:
    # 5 pages pads to 8 -> 2 physical sheets (4 sides)
    assert compute_booklet_spreads(5, binding="left", subset="both") == [
        (None, 1),
        (2, None),
        (None, 3),
        (4, 5),
    ]
    assert compute_booklet_spreads(4, binding="left", subset="front") == [(4, 1)]
    assert compute_booklet_spreads(4, binding="right", subset="front") == [(1, 4)]
