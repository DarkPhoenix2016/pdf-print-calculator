"""Printable report HTML generation, text summary, and print page-range helpers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from html import escape
import re
from typing import Sequence

from app import APP_NAME, APP_VERSION, CURRENCY_CODE
from app.calculator import calculate_total_cost
from app.models import CalculationSummary, PrintOptions


class ReportContentMode(str, Enum):
    """Selectable content layouts for the printable report."""

    FULL = "Full Table & Summary"
    TABLE_ONLY = "Table & Totals Only"
    DETAILED = "Detailed (with Adjusted Pages)"


@dataclass(frozen=True)
class ReportRenderOptions:
    """Visual and structural rendering options for the printable report."""

    grayscale: bool = False
    save_ink: bool = False
    content_mode: ReportContentMode = ReportContentMode.FULL
    manual_price_override: bool = False
    include_header_footer: bool = True


def _item_cost(paper_count: int, price_per_paper: float, cached_cost: float) -> float:
    """Return per-PDF cost, computing it if not already populated."""
    if cached_cost > 0 or paper_count == 0 or price_per_paper == 0:
        return cached_cost
    return calculate_total_cost(paper_count, price_per_paper)


def build_report_html(
    summary: CalculationSummary,
    options: PrintOptions,
    render_options: ReportRenderOptions | None = None,
    generated_at: datetime | None = None,
) -> str:
    """Generate clean HTML suitable for Qt QTextDocument preview and printing.

    Table columns always include:
      - Name (PDF File)
      - Page Count
      - Paper Count
      - Cost Per Paper
      - Cost for PDF
    followed by a final Sum/Total row across all listed PDF files.
    """
    opts = render_options if render_options is not None else ReportRenderOptions()
    timestamp = (generated_at or datetime.now()).strftime("%Y-%m-%d %H:%M")

    # Resolve palette for normal, grayscale, and save-ink modes
    if opts.save_ink:
        heading_color = "#1f2937" if opts.grayscale else "#1e293b"
        text_color = "#374151"
        muted_color = "#6b7280"
        th_bg = "#ffffff"
        th_text = "#111827"
        border_color = "#9ca3af"
        row_border = "#d1d5db"
        alt_bg = "#ffffff"
        opts_bg = "#ffffff"
        total_bg = "#ffffff"
        total_text = "#111827"
        total_border = "#374151"
    elif opts.grayscale:
        heading_color = "#111827"
        text_color = "#111827"
        muted_color = "#4b5563"
        th_bg = "#e5e7eb"
        th_text = "#111827"
        border_color = "#9ca3af"
        row_border = "#d1d5db"
        alt_bg = "#f9fafb"
        opts_bg = "#f3f4f6"
        total_bg = "#e5e7eb"
        total_text = "#111827"
        total_border = "#6b7280"
    else:
        heading_color = "#1e3a8a"
        text_color = "#0f172a"
        muted_color = "#64748b"
        th_bg = "#eff6ff"
        th_text = "#1e3a8a"
        border_color = "#cbd5e1"
        row_border = "#e2e8f0"
        alt_bg = "#f8fafc"
        opts_bg = "#f8fafc"
        total_bg = "#dcfce7"
        total_text = "#14532d"
        total_border = "#86efac"

    detailed = opts.content_mode is ReportContentMode.DETAILED
    table_only = opts.content_mode is ReportContentMode.TABLE_ONLY

    rows_html: list[str] = []
    any_custom = any(item.is_custom_options for item in summary.items)
    for idx, item in enumerate(summary.items, start=1):
        row_bg = alt_bg if idx % 2 == 0 else "#ffffff"
        unit_rate = (
            item.cost_per_paper
            if (item.is_custom_options or item.cost_per_paper > 0)
            else summary.price_per_paper
        )
        pdf_cost = _item_cost(item.paper_count, unit_rate, item.cost)
        name_cell = escape(item.document.file_name)
        if item.is_custom_options:
            side_lbl = "Double Side" if item.print_side.sides_count == 2 else "Single Side"
            sub_text = f"{side_lbl} • {item.pages_per_side}/side • {item.print_type}"
            name_cell += (
                f"<div style='font-size:7.5pt;color:{muted_color};margin-top:1px;'>"
                f"{escape(sub_text)}</div>"
            )
        if detailed:
            rows_html.append(
                f"<tr style='background-color:{row_bg};'>"
                f"<td style='text-align:center;'>{idx}</td>"
                f"<td>{name_cell}</td>"
                f"<td style='text-align:center;'>{item.document.page_count:,}</td>"
                f"<td style='text-align:center;'>{item.adjusted_pages:,}</td>"
                f"<td style='text-align:center;'>{item.pages_per_side}</td>"
                f"<td style='text-align:center;font-weight:700;'>{item.paper_count:,}</td>"
                f"<td style='text-align:right;'>{unit_rate:,.2f}</td>"
                f"<td style='text-align:right;font-weight:600;'>{pdf_cost:,.2f}</td>"
                f"</tr>"
            )
        else:
            rows_html.append(
                f"<tr style='background-color:{row_bg};'>"
                f"<td style='text-align:center;'>{idx}</td>"
                f"<td>{name_cell}</td>"
                f"<td style='text-align:center;'>{item.document.page_count:,}</td>"
                f"<td style='text-align:center;font-weight:700;'>{item.paper_count:,}</td>"
                f"<td style='text-align:right;'>{unit_rate:,.2f}</td>"
                f"<td style='text-align:right;font-weight:600;'>{pdf_cost:,.2f}</td>"
                f"</tr>"
            )

    file_word = "PDF File" if summary.total_files == 1 else "PDF Files"
    total_label = f"Total ({summary.total_files:,} {file_word})"

    if detailed:
        table_header = (
            "<tr>"
            "<th style='width:5%;text-align:center;'>#</th>"
            "<th style='width:31%;text-align:left;'>Name (PDF File)</th>"
            "<th style='width:9%;text-align:center;'>Page Count</th>"
            "<th style='width:10%;text-align:center;'>Adjusted Pages</th>"
            "<th style='width:9%;text-align:center;'>Pages / Side</th>"
            "<th style='width:10%;text-align:center;'>Paper Count</th>"
            f"<th style='width:12%;text-align:right;'>Cost Per Paper ({CURRENCY_CODE})</th>"
            f"<th style='width:14%;text-align:right;'>Cost for PDF ({CURRENCY_CODE})</th>"
            "</tr>"
        )
        total_row = (
            f"<tr class='total-row'>"
            f"<td colspan='2' style='text-align:left;font-weight:700;'>{total_label}</td>"
            f"<td style='text-align:center;font-weight:700;'>{summary.total_pages:,}</td>"
            f"<td style='text-align:center;font-weight:700;'>{summary.total_adjusted_pages:,}</td>"
            f"<td style='text-align:center;'>&mdash;</td>"
            f"<td style='text-align:center;font-weight:700;'>{summary.total_papers:,}</td>"
            f"<td style='text-align:right;'>&mdash;</td>"
            f"<td style='text-align:right;font-weight:700;'>{CURRENCY_CODE} {summary.total_cost:,.2f}</td>"
            f"</tr>"
        )
    else:
        table_header = (
            "<tr>"
            "<th style='width:6%;text-align:center;'>#</th>"
            "<th style='width:38%;text-align:left;'>Name (PDF File)</th>"
            "<th style='width:12%;text-align:center;'>Page Count</th>"
            "<th style='width:12%;text-align:center;'>Paper Count</th>"
            f"<th style='width:16%;text-align:right;'>Cost Per Paper ({CURRENCY_CODE})</th>"
            f"<th style='width:16%;text-align:right;'>Cost for PDF ({CURRENCY_CODE})</th>"
            "</tr>"
        )
        total_row = (
            f"<tr class='total-row'>"
            f"<td colspan='2' style='text-align:left;font-weight:700;'>{total_label}</td>"
            f"<td style='text-align:center;font-weight:700;'>{summary.total_pages:,}</td>"
            f"<td style='text-align:center;font-weight:700;'>{summary.total_papers:,}</td>"
            f"<td style='text-align:right;'>&mdash;</td>"
            f"<td style='text-align:right;font-weight:700;'>{CURRENCY_CODE} {summary.total_cost:,.2f}</td>"
            f"</tr>"
        )

    override_note = " (Manual Override)" if opts.manual_price_override else ""

    header_block = ""
    if opts.include_header_footer:
        header_block = (
            f"<h1>{escape(APP_NAME)} &mdash; Print Summary Report</h1>"
            f"<div class='meta'>Generated: {escape(timestamp)} &nbsp;|&nbsp; Version {escape(APP_VERSION)}</div>"
        )

    options_block = ""
    if not table_only:
        prefix = "Default " if any_custom else ""
        custom_note = (
            " &nbsp;&nbsp;|&nbsp;&nbsp; <i>Custom per-PDF options applied</i>"
            if any_custom
            else ""
        )
        options_block = (
            "<table class='opts-table' width='100%' cellspacing='0' cellpadding='7'>"
            "<tr><td>"
            f"<b>{prefix}Print Side:</b> {escape(options.print_side.display_label)} &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>Pages per Side:</b> {options.pages_per_side} &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>Print Type:</b> {escape(options.print_type)} &nbsp;&nbsp;|&nbsp;&nbsp; "
            f"<b>Cost Per Paper:</b> {CURRENCY_CODE} {summary.price_per_paper:,.2f}{override_note}{custom_note}"
            "</td></tr></table>"
        )

    summary_block = ""
    if not table_only:
        rate_display = (
            "Mixed (per-PDF)"
            if summary.has_mixed_pricing
            else f"{summary.price_per_paper:,.2f}"
        )
        ppp_display = "Per-PDF" if any_custom else str(summary.pages_per_paper)
        summary_block = f"""
        <table class="summary" align="right" width="52%" cellspacing="0" cellpadding="6">
          <tr>
            <td>Total PDF Files</td>
            <td style="text-align:right;font-weight:600;">{summary.total_files:,}</td>
          </tr>
          <tr>
            <td>Total Page Count</td>
            <td style="text-align:right;font-weight:600;">{summary.total_pages:,}</td>
          </tr>
          <tr>
            <td>Adjusted Pages (Even)</td>
            <td style="text-align:right;font-weight:600;">{summary.total_adjusted_pages:,}</td>
          </tr>
          <tr>
            <td>Pages per Paper</td>
            <td style="text-align:right;font-weight:600;">{ppp_display}</td>
          </tr>
          <tr>
            <td><b>Total Paper Count</b></td>
            <td style="text-align:right;font-weight:700;">{summary.total_papers:,}</td>
          </tr>
          <tr>
            <td>Cost Per Paper ({CURRENCY_CODE}){override_note if not summary.has_mixed_pricing else ''}</td>
            <td style="text-align:right;font-weight:600;">{rate_display}</td>
          </tr>
          <tr class="total-row">
            <td><b>Grand Total Cost</b></td>
            <td style="text-align:right;font-weight:700;">{CURRENCY_CODE} {summary.total_cost:,.2f}</td>
          </tr>
        </table>
        """

    return f"""
    <html>
    <head>
      <style>
        body {{
          font-family: 'Segoe UI', Arial, sans-serif;
          color: {text_color};
          font-size: 9.5pt;
          margin: 0;
          padding: 0;
        }}
        h1 {{
          color: {heading_color};
          margin: 0 0 3px 0;
          font-size: 14.5pt;
        }}
        .meta {{
          color: {muted_color};
          margin-bottom: 10px;
          font-size: 8.5pt;
        }}
        table.opts-table {{
          width: 100%;
          border-collapse: collapse;
          margin-bottom: 14px;
          border: 1px solid {border_color};
          background-color: {opts_bg};
        }}
        table.opts-table td {{
          padding: 7px 10px;
          font-size: 9pt;
          border: 1px solid {border_color};
        }}
        table.report {{
          width: 100%;
          border-collapse: collapse;
          margin-bottom: 16px;
          border: 1px solid {border_color};
        }}
        table.report th {{
          background-color: {th_bg};
          color: {th_text};
          border: 1px solid {border_color};
          padding: 6px 7px;
          font-size: 9pt;
          font-weight: 700;
        }}
        table.report td {{
          border: 1px solid {row_border};
          padding: 6px 7px;
          font-size: 9pt;
        }}
        tr.total-row td {{
          background-color: {total_bg};
          color: {total_text};
          border: 1px solid {total_border};
          font-size: 9.5pt;
          padding: 7px 7px;
        }}
        table.summary {{
          border-collapse: collapse;
          border: 1px solid {border_color};
        }}
        table.summary td {{
          border: 1px solid {border_color};
          padding: 5px 9px;
          font-size: 9pt;
        }}
      </style>
    </head>
    <body>
      {header_block}
      {options_block}
      <table class="report" width="100%" cellspacing="0" cellpadding="6">
        <thead>
          {table_header}
        </thead>
        <tbody>
          {''.join(rows_html)}
          {total_row}
        </tbody>
      </table>
      {summary_block}
    </body>
    </html>
    """


def build_summary_text(
    summary: CalculationSummary,
    options: PrintOptions,
    manual_price_override: bool = False,
) -> str:
    """Build a plain-text summary suitable for clipboard export."""
    override_note = " (Manual Override)" if manual_price_override else ""
    lines = [
        f"{APP_NAME} - Print Summary",
        f"Options: {options.print_side.value} | {options.pages_per_side} pages/side | {options.print_type}",
        f"Cost Per Paper: {CURRENCY_CODE} {summary.price_per_paper:,.2f}{override_note}",
        "-" * 64,
    ]
    for idx, item in enumerate(summary.items, start=1):
        unit_rate = (
            item.cost_per_paper
            if (item.is_custom_options or item.cost_per_paper > 0)
            else summary.price_per_paper
        )
        pdf_cost = _item_cost(item.paper_count, unit_rate, item.cost)
        opt_tag = (
            f" [{item.print_side.value}, {item.pages_per_side}/side, {item.print_type}]"
            if item.is_custom_options
            else ""
        )
        lines.append(
            f"{idx}. {item.document.file_name}{opt_tag} | "
            f"Pages: {item.document.page_count} | "
            f"Papers: {item.paper_count} | "
            f"Cost/Paper: {CURRENCY_CODE} {unit_rate:,.2f} | "
            f"Cost: {CURRENCY_CODE} {pdf_cost:,.2f}"
        )
    lines.extend(
        [
            "-" * 64,
            f"Total Files: {summary.total_files}",
            f"Total Pages: {summary.total_pages} (Adjusted: {summary.total_adjusted_pages})",
            f"Total Papers: {summary.total_papers}",
            f"Cost Per Paper: {CURRENCY_CODE} {summary.price_per_paper:,.2f}{override_note}",
            f"Total Cost: {CURRENCY_CODE} {summary.total_cost:,.2f}",
        ]
    )
    return "\n".join(lines)


def parse_page_range(spec: str, max_pages: int) -> list[int]:
    """Parse a user page-range string like '1-3, 5, 7 - 9' into 1-based page numbers.

    Preserves user order while removing duplicate page numbers.
    Raises ValueError on malformed syntax or out-of-range page numbers.
    """
    if max_pages < 1:
        raise ValueError("Document has no printable pages.")

    cleaned = spec.strip()
    if not cleaned:
        raise ValueError("Please enter at least one page number or range (e.g. 1-3, 5).")

    pages: list[int] = []
    seen: set[int] = set()

    for raw_part in cleaned.split(","):
        part = raw_part.strip()
        if not part:
            raise ValueError(f"Invalid empty entry in page range '{spec}'.")

        if "-" in part:
            match = re.fullmatch(r"(\d+)\s*-\s*(\d+)", part)
            if not match:
                raise ValueError(f"Invalid page range segment: '{part}'.")
            start = int(match.group(1))
            end = int(match.group(2))
            if start < 1 or end < 1 or start > max_pages or end > max_pages:
                raise ValueError(
                    f"Page range '{part}' is outside valid pages (1 - {max_pages})."
                )
            step = 1 if start <= end else -1
            for num in range(start, end + step, step):
                if num not in seen:
                    pages.append(num)
                    seen.add(num)
        else:
            if not part.isdigit():
                raise ValueError(f"Invalid page number: '{part}'.")
            num = int(part)
            if num < 1 or num > max_pages:
                raise ValueError(
                    f"Page {num} is outside valid pages (1 - {max_pages})."
                )
            if num not in seen:
                pages.append(num)
                seen.add(num)

    if not pages:
        raise ValueError("No valid pages selected.")
    return pages


def filter_page_sequence(
    pages: Sequence[int],
    subset: str = "all",
    reverse: bool = False,
) -> list[int]:
    """Apply odd/even subset and reverse ordering to a 1-based page list."""
    subset_key = subset.lower().strip()
    if subset_key == "odd":
        result = [p for p in pages if p % 2 == 1]
    elif subset_key == "even":
        result = [p for p in pages if p % 2 == 0]
    else:
        result = list(pages)

    if reverse:
        result.reverse()
    return result


def compute_booklet_spreads(
    total_pages: int,
    binding: str = "left",
    subset: str = "both",
) -> list[tuple[int | None, int | None]]:
    """Compute 2-up saddle-stitch booklet spreads (1-based page numbers, None for blank).

    Each tuple represents (left_page, right_page) on a physical landscape sheet.
    """
    if total_pages <= 0:
        return []

    padded = ((total_pages + 3) // 4) * 4
    spreads: list[tuple[int | None, int | None]] = []

    def _page_or_none(num: int) -> int | None:
        return num if 1 <= num <= total_pages else None

    sheet_pairs = padded // 4
    for idx in range(sheet_pairs):
        front_left = _page_or_none(padded - 2 * idx)
        front_right = _page_or_none(2 * idx + 1)
        back_left = _page_or_none(2 * idx + 2)
        back_right = _page_or_none(padded - 2 * idx - 1)

        if binding.lower() == "right":
            front = (front_right, front_left)
            back = (back_right, back_left)
        else:
            front = (front_left, front_right)
            back = (back_left, back_right)

        subset_key = subset.lower().strip()
        if subset_key == "front":
            spreads.append(front)
        elif subset_key == "back":
            spreads.append(back)
        else:
            spreads.append(front)
            spreads.append(back)

    return spreads
