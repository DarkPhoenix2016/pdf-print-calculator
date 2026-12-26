"""Domain models, constants, and enumerations for PDF Print Calculator."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class PrintSide(str, Enum):
    SINGLE = "Single Side"
    DOUBLE = "Double Side"

    @property
    def sides_count(self) -> int:
        return 1 if self is PrintSide.SINGLE else 2

    @property
    def display_label(self) -> str:
        if self is PrintSide.DOUBLE:
            return "Double Side (Duplex)"
        return "Single Side"


class PrintType:
    """Built-in print type names (custom print types can also be created by users)."""

    COLOR_LASER = "Color - Laser"
    COLOR_INKJET = "Color - Ink Jet"
    BLACK_AND_WHITE = "Black & White"


DEFAULT_PRINT_TYPES: tuple[str, ...] = (
    PrintType.COLOR_LASER,
    PrintType.COLOR_INKJET,
    PrintType.BLACK_AND_WHITE,
)

PAGES_PER_SIDE_OPTIONS: tuple[int, ...] = (1, 2, 4, 8, 16, 32)

DEFAULT_PRINT_SIDE = PrintSide.SINGLE
DEFAULT_PAGES_PER_SIDE = 1
DEFAULT_PRINT_TYPE = PrintType.BLACK_AND_WHITE

# Default example prices (LKR per paper) for built-in print types
DEFAULT_PRICES: dict[tuple[PrintSide, str], float] = {
    (PrintSide.SINGLE, PrintType.COLOR_LASER): 40.00,
    (PrintSide.SINGLE, PrintType.COLOR_INKJET): 30.00,
    (PrintSide.SINGLE, PrintType.BLACK_AND_WHITE): 10.00,
    (PrintSide.DOUBLE, PrintType.COLOR_LASER): 38.00,
    (PrintSide.DOUBLE, PrintType.COLOR_INKJET): 28.00,
    (PrintSide.DOUBLE, PrintType.BLACK_AND_WHITE): 10.00,
}


@dataclass(frozen=True)
class PdfDocument:
    """Represents a loaded PDF file and its actual page count."""

    file_path: str
    file_name: str
    page_count: int


@dataclass(frozen=True)
class PrintOptions:
    """Selected printing configuration."""

    print_side: PrintSide = DEFAULT_PRINT_SIDE
    pages_per_side: int = DEFAULT_PAGES_PER_SIDE
    print_type: str = DEFAULT_PRINT_TYPE

    @property
    def pages_per_paper(self) -> int:
        return self.pages_per_side * self.print_side.sides_count


@dataclass(frozen=True)
class PdfPrintOverride:
    """Optional per-PDF override for print side, pages per side, print type, and price."""

    print_side: PrintSide
    pages_per_side: int
    print_type: str
    price_per_paper: float
    manual_price_override: bool = False

    @property
    def pages_per_paper(self) -> int:
        return self.pages_per_side * self.print_side.sides_count

    @property
    def short_summary(self) -> str:
        side_short = "Double" if self.print_side is PrintSide.DOUBLE else "Single"
        return f"{side_short} • {self.pages_per_side}/side • {self.print_type}"


@dataclass(frozen=True)
class DocumentCalculation:
    """Per-PDF calculated printing metrics."""

    document: PdfDocument
    adjusted_pages: int
    pages_per_side: int
    paper_count: int
    cost_per_paper: float = 0.0
    cost: float = 0.0
    print_side: PrintSide = DEFAULT_PRINT_SIDE
    print_type: str = DEFAULT_PRINT_TYPE
    is_custom_options: bool = False


@dataclass(frozen=True)
class CalculationSummary:
    """Aggregated calculation results across all loaded PDFs."""

    items: tuple[DocumentCalculation, ...]
    total_files: int
    total_pages: int
    total_adjusted_pages: int
    pages_per_paper: int
    total_papers: int
    price_per_paper: float
    total_cost: float
    has_mixed_pricing: bool = False
