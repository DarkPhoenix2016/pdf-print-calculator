"""Pure calculation logic for PDF page adjustment, paper usage, and printing cost."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Mapping, Sequence

from app.models import (
    CalculationSummary,
    DocumentCalculation,
    PAGES_PER_SIDE_OPTIONS,
    PdfDocument,
    PdfPrintOverride,
    PrintOptions,
    PrintSide,
)


def adjust_page_count(page_count: int) -> int:
    """Adjust an odd page count to the next even number.

    Step 1:
        P_adjusted = P + 1  if P is odd
        P_adjusted = P      if P is even (including 0)
    """
    if page_count < 0:
        raise ValueError("Page count cannot be negative.")
    if page_count == 0:
        return 0
    return page_count + 1 if page_count % 2 == 1 else page_count


def calculate_paper_count(
    page_count: int,
    pages_per_side: int,
    print_side: PrintSide,
) -> int:
    """Calculate whole sheets of paper required for a single PDF.

    Step 1: Adjust odd page count to next even number.
    Step 2: Divide adjusted pages by (PagesPerSide * Sides), rounding up
            to a whole physical sheet when not evenly divisible.
    """
    if pages_per_side not in PAGES_PER_SIDE_OPTIONS:
        raise ValueError(
            f"Unsupported pages_per_side={pages_per_side}. "
            f"Expected one of {PAGES_PER_SIDE_OPTIONS}."
        )
    adjusted = adjust_page_count(page_count)
    if adjusted == 0:
        return 0
    pages_per_paper = pages_per_side * print_side.sides_count
    return (adjusted + pages_per_paper - 1) // pages_per_paper


def calculate_document(
    document: PdfDocument,
    options: PrintOptions,
    price_per_paper: float = 0.0,
    override: PdfPrintOverride | None = None,
) -> DocumentCalculation:
    """Compute adjusted page count, paper count, and printing cost for a single PDF."""
    eff_side = override.print_side if override is not None else options.print_side
    eff_pps = override.pages_per_side if override is not None else options.pages_per_side
    eff_type = override.print_type if override is not None else options.print_type
    eff_price = override.price_per_paper if override is not None else price_per_paper

    adjusted = adjust_page_count(document.page_count)
    papers = calculate_paper_count(
        document.page_count,
        eff_pps,
        eff_side,
    )
    cost = calculate_total_cost(papers, eff_price)
    return DocumentCalculation(
        document=document,
        adjusted_pages=adjusted,
        pages_per_side=eff_pps,
        paper_count=papers,
        cost_per_paper=eff_price,
        cost=cost,
        print_side=eff_side,
        print_type=eff_type,
        is_custom_options=override is not None,
    )


def calculate_total_cost(total_papers: int, price_per_paper: float) -> float:
    """Compute TotalCost = TotalPapers * PricePerPaper using exact decimal arithmetic."""
    if total_papers < 0:
        raise ValueError("Total papers cannot be negative.")
    if price_per_paper < 0:
        raise ValueError("Price per paper cannot be negative.")
    cost = Decimal(total_papers) * Decimal(str(price_per_paper))
    return float(cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def calculate_summary(
    documents: Sequence[PdfDocument],
    options: PrintOptions,
    price_per_paper: float,
    overrides: Mapping[str, PdfPrintOverride] | None = None,
) -> CalculationSummary:
    """Calculate each PDF individually (honoring per-PDF overrides) and aggregate totals."""
    override_map = overrides or {}
    items = tuple(
        calculate_document(
            doc,
            options,
            price_per_paper,
            override=override_map.get(doc.file_path),
        )
        for doc in documents
    )
    total_pages = sum(item.document.page_count for item in items)
    total_adjusted_pages = sum(item.adjusted_pages for item in items)
    total_papers = sum(item.paper_count for item in items)

    total_cost_dec = sum(
        (Decimal(str(item.cost)) for item in items),
        Decimal("0.00"),
    )
    total_cost = float(total_cost_dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    unique_rates = {round(item.cost_per_paper, 2) for item in items}
    has_mixed_pricing = len(unique_rates) > 1 or (
        bool(items) and any(abs(item.cost_per_paper - price_per_paper) > 1e-6 for item in items)
    )

    return CalculationSummary(
        items=items,
        total_files=len(items),
        total_pages=total_pages,
        total_adjusted_pages=total_adjusted_pages,
        pages_per_paper=options.pages_per_paper,
        total_papers=total_papers,
        price_per_paper=price_per_paper,
        total_cost=total_cost,
        has_mixed_pricing=has_mixed_pricing,
    )
