"""Batch PDF printing engine, N-up sheet composition, and summary integration."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
import math
from pathlib import Path
from typing import Callable, Iterable, Sequence

from PySide6.QtCore import QMarginsF, QRectF, QSize, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QPageLayout,
    QPageSize,
    QPainter,
    QPdfWriter,
    QPen,
)
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPrintSupport import QPrinter

from app import APP_NAME
from app.calculator import adjust_page_count, calculate_paper_count, calculate_total_cost
from app.models import (
    CalculationSummary,
    DocumentCalculation,
    PdfDocument,
    PdfPrintOverride,
    PrintOptions,
    PrintSide,
)
from app.report import ReportContentMode, ReportRenderOptions, parse_page_range
from app.ui.print_dialog import (
    BUILTIN_PDF_PRINTER_ID,
    PrintJobConfig,
    ReportDocumentRenderer,
)
from app.win_print import IS_WINDOWS, print_images_to_windows_printer

ProgressCallback = Callable[[int, int, str], None]
CancelCheck = Callable[[], bool]


@dataclass
class BatchPrintItem:
    """Single PDF entry inside the Batch Print queue with optional per-PDF overrides."""

    document: PdfDocument
    included: bool = True
    copies: int = 1
    page_range: str = ""  # empty => all pages
    orientation_mode: str = "auto"  # "auto" | "portrait" | "landscape"
    print_override: PdfPrintOverride | None = None
    driver_devmode: bytes | None = None
    driver_printer_name: str = ""
    driver_summary: str = ""
    driver_is_duplex: bool | None = None
    driver_is_grayscale: bool | None = None

    def effective_print_side(self, default_side: PrintSide) -> PrintSide:
        return (
            self.print_override.print_side
            if self.print_override is not None
            else default_side
        )

    def effective_pages_per_side(self, default_pps: int) -> int:
        return (
            self.print_override.pages_per_side
            if self.print_override is not None
            else default_pps
        )

    def effective_print_type(self, default_type: str) -> str:
        return (
            self.print_override.print_type
            if self.print_override is not None
            else default_type
        )

    def effective_price(self, default_price: float) -> float:
        return (
            self.print_override.price_per_paper
            if self.print_override is not None
            else default_price
        )

    def resolved_pages(self) -> list[int]:
        """Return 1-based page numbers selected for this PDF."""
        total = self.document.page_count
        if total <= 0:
            return []
        if not self.page_range.strip():
            return list(range(1, total + 1))
        return parse_page_range(self.page_range, total)

    def clear_driver_override(self) -> None:
        self.driver_devmode = None
        self.driver_printer_name = ""
        self.driver_summary = ""
        self.driver_is_duplex = None
        self.driver_is_grayscale = None

    def has_driver_override_for(self, printer_name: str) -> bool:
        return (
            self.driver_devmode is not None
            and bool(printer_name)
            and self.driver_printer_name == printer_name
        )


@dataclass
class BatchPrintSettings:
    """Shared batch-level print settings."""

    printer_name: str = BUILTIN_PDF_PRINTER_ID
    print_side: PrintSide = PrintSide.SINGLE
    pages_per_side: int = 1
    scaling_mode: str = "shrink"  # "shrink" | "fit" | "actual"
    grayscale: bool = False
    include_summary_page: bool = True
    page_size_id: QPageSize.PageSizeId = QPageSize.PageSizeId.A4
    dpi: int = 300
    global_devmode: bytes | None = None
    global_driver_printer_name: str = ""
    global_driver_summary: str = ""
    global_driver_is_duplex: bool | None = None

    def clear_global_driver_override(self) -> None:
        self.global_devmode = None
        self.global_driver_printer_name = ""
        self.global_driver_summary = ""
        self.global_driver_is_duplex = None

    def has_global_driver_for(self, printer_name: str) -> bool:
        return (
            self.global_devmode is not None
            and bool(printer_name)
            and self.global_driver_printer_name == printer_name
        )


@dataclass(frozen=True)
class BatchPrintResult:
    """Outcome summary of an executed batch print job."""

    printed_pdfs: int
    total_physical_sides: int
    summary_printed: bool
    cancelled: bool = False
    output_pdf_path: str = ""


def nup_grid_for(pages_per_side: int, is_landscape: bool) -> tuple[int, int]:
    """Return optimal (columns, rows) grid for N-up compositing."""
    portrait_grids = {
        1: (1, 1),
        2: (1, 2),
        4: (2, 2),
        8: (2, 4),
        16: (4, 4),
        32: (4, 8),
    }
    cols, rows = portrait_grids.get(pages_per_side, (1, 1))
    if is_landscape and rows > cols:
        return (rows, cols)
    return (cols, rows)


def calculate_batch_summary(
    items: Sequence[BatchPrintItem],
    options: PrintOptions,
    price_per_paper: float,
) -> CalculationSummary:
    """Calculate the summary receipt across all included BatchPrintItems.

    Respects per-item print overrides (Side, Pages/Side, Print Type, Price),
    page ranges, and copy counts so the auto-printed summary matches actual
    sheets consumed and exact pricing.
    """
    calc_items: list[DocumentCalculation] = []
    for entry in items:
        if not entry.included:
            continue
        try:
            selected_pages = len(entry.resolved_pages())
        except ValueError:
            selected_pages = entry.document.page_count

        eff_side = entry.effective_print_side(options.print_side)
        eff_pps = entry.effective_pages_per_side(options.pages_per_side)
        eff_type = entry.effective_print_type(options.print_type)
        eff_price = entry.effective_price(price_per_paper)

        copies = max(1, entry.copies)
        adj_per_copy = adjust_page_count(selected_pages)
        papers_per_copy = calculate_paper_count(selected_pages, eff_pps, eff_side)
        total_item_pages = selected_pages * copies
        total_item_adj = adj_per_copy * copies
        total_item_papers = papers_per_copy * copies
        item_cost = calculate_total_cost(total_item_papers, eff_price)

        display_name = entry.document.file_name
        if copies > 1:
            display_name = f"{display_name} (×{copies})"

        doc_view = PdfDocument(
            file_path=entry.document.file_path,
            file_name=display_name,
            page_count=total_item_pages,
        )
        calc_items.append(
            DocumentCalculation(
                document=doc_view,
                adjusted_pages=total_item_adj,
                pages_per_side=eff_pps,
                paper_count=total_item_papers,
                cost_per_paper=eff_price,
                cost=item_cost,
                print_side=eff_side,
                print_type=eff_type,
                is_custom_options=entry.print_override is not None,
            )
        )

    total_pages = sum(i.document.page_count for i in calc_items)
    total_adjusted = sum(i.adjusted_pages for i in calc_items)
    total_papers = sum(i.paper_count for i in calc_items)
    total_cost_dec = sum(
        (Decimal(str(i.cost)) for i in calc_items),
        Decimal("0.00"),
    )
    total_cost = float(total_cost_dec.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    unique_rates = {round(i.cost_per_paper, 2) for i in calc_items}
    has_mixed_pricing = len(unique_rates) > 1 or (
        bool(calc_items)
        and any(abs(i.cost_per_paper - price_per_paper) > 1e-6 for i in calc_items)
    )

    return CalculationSummary(
        items=tuple(calc_items),
        total_files=len(calc_items),
        total_pages=total_pages,
        total_adjusted_pages=total_adjusted,
        pages_per_paper=options.pages_per_paper,
        total_papers=total_papers,
        price_per_paper=price_per_paper,
        total_cost=total_cost,
        has_mixed_pricing=has_mixed_pricing,
    )


class PdfSheetComposer:
    """Renders real PDF pages via QPdfDocument with N-up, scaling, and grayscale."""

    def __init__(self, pdf_path: str) -> None:
        self._pdf_path = pdf_path
        self._doc = QPdfDocument()
        status = self._doc.load(pdf_path)
        if status != QPdfDocument.Error.None_:
            raise RuntimeError(f"Could not open PDF '{Path(pdf_path).name}' for rendering.")

    @property
    def page_count(self) -> int:
        return self._doc.pageCount()

    def close(self) -> None:
        self._doc.close()

    def page_size_inches(self, zero_based_page: int) -> tuple[float, float]:
        if zero_based_page < 0 or zero_based_page >= self.page_count:
            return (8.27, 11.69)
        pt = self._doc.pagePointSize(zero_based_page)
        return (max(1.0, pt.width() / 72.0), max(1.0, pt.height() / 72.0))

    def is_auto_landscape(self, selected_pages: Sequence[int], pages_per_side: int) -> bool:
        if not selected_pages:
            return False
        w, h = self.page_size_inches(selected_pages[0] - 1)
        if pages_per_side in (2, 8):
            # 2-up portrait PDFs fit best side-by-side on Landscape
            return w <= h
        return w > h

    def sheet_side_count(self, selected_pages: Sequence[int], pages_per_side: int) -> int:
        if not selected_pages:
            return 0
        pps = max(1, pages_per_side)
        return math.ceil(len(selected_pages) / pps)

    def render_sheet_side_image(
        self,
        selected_pages: Sequence[int],
        side_index: int,
        width_px: int,
        height_px: int,
        pages_per_side: int = 1,
        scaling_mode: str = "shrink",
        grayscale: bool = False,
        draw_cell_borders: bool = False,
    ) -> QImage:
        """Composite one physical sheet side (1-up or N-up) into a crisp QImage."""
        w = max(64, int(width_px))
        h = max(64, int(height_px))
        canvas = QImage(w, h, QImage.Format.Format_RGB32)
        canvas.fill(QColor("#ffffff"))

        pps = max(1, pages_per_side)
        start = side_index * pps
        chunk = list(selected_pages[start : start + pps])
        if not chunk:
            return canvas

        is_landscape = w > h
        cols, rows = nup_grid_for(pps, is_landscape)
        margin = int(min(w, h) * (0.025 if pps > 1 else 0.0))
        gap = int(min(w, h) * 0.015) if pps > 1 else 0

        inner_w = max(16, w - 2 * margin - gap * (cols - 1))
        inner_h = max(16, h - 2 * margin - gap * (rows - 1))
        cell_w = inner_w / cols
        cell_h = inner_h / rows

        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        for slot, one_based_page in enumerate(chunk):
            page_idx = one_based_page - 1
            if page_idx < 0 or page_idx >= self.page_count:
                continue

            row = slot // cols
            col = slot % cols
            cell_x = margin + col * (cell_w + gap)
            cell_y = margin + row * (cell_h + gap)

            pt_size = self._doc.pagePointSize(page_idx)
            pw = max(1.0, pt_size.width())
            ph = max(1.0, pt_size.height())
            aspect = pw / ph

            if scaling_mode == "actual" and pps == 1:
                # 1:1 point-to-sheet ratio relative to A4/sheet DPI approximation
                # Fit cleanly if actual would exceed sheet bounds
                fit_scale = min(cell_w / pw, cell_h / ph)
                draw_w = min(cell_w, pw * fit_scale)
                draw_h = min(cell_h, ph * fit_scale)
            else:
                if (cell_w / max(1.0, cell_h)) > aspect:
                    draw_h = cell_h
                    draw_w = draw_h * aspect
                else:
                    draw_w = cell_w
                    draw_h = draw_w / aspect

            render_w = max(16, int(round(draw_w)))
            render_h = max(16, int(round(draw_h)))
            page_img = self._doc.render(page_idx, QSize(render_w, render_h))
            if not page_img.isNull():
                dest_x = cell_x + (cell_w - draw_w) / 2.0
                dest_y = cell_y + (cell_h - draw_h) / 2.0
                painter.drawImage(QRectF(dest_x, dest_y, draw_w, draw_h), page_img)

            if draw_cell_borders and pps > 1:
                painter.setPen(QPen(QColor("#cbd5e1"), max(1.0, min(w, h) * 0.0015)))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(QRectF(cell_x, cell_y, cell_w, cell_h))

        painter.end()

        if grayscale:
            canvas = canvas.convertToFormat(QImage.Format.Format_Grayscale8).convertToFormat(
                QImage.Format.Format_RGB32
            )
        return canvas


def _build_summary_renderer(
    summary: CalculationSummary,
    options: PrintOptions,
    settings: BatchPrintSettings,
    manual_price_override: bool,
) -> ReportDocumentRenderer:
    renderer = ReportDocumentRenderer(
        summary=summary,
        print_options=options,
        manual_price_override=manual_price_override,
    )
    cfg = PrintJobConfig(
        page_size_id=settings.page_size_id,
        orientation_mode="portrait",
        sizing_mode="size",
        size_option="shrink",
        grayscale=settings.grayscale,
        content_mode=ReportContentMode.FULL,
        include_header_footer=True,
        dpi=settings.dpi,
    )
    renderer.rebuild(cfg)
    return renderer


def _resolve_item_orientation(
    item: BatchPrintItem,
    composer: PdfSheetComposer,
    selected_pages: Sequence[int],
    pages_per_side: int,
) -> QPageLayout.Orientation:
    if item.orientation_mode == "landscape":
        return QPageLayout.Orientation.Landscape
    if item.orientation_mode == "portrait":
        return QPageLayout.Orientation.Portrait
    if composer.is_auto_landscape(selected_pages, pages_per_side):
        return QPageLayout.Orientation.Landscape
    return QPageLayout.Orientation.Portrait


def _iter_item_sheet_images(
    composer: PdfSheetComposer,
    item: BatchPrintItem,
    selected_pages: Sequence[int],
    settings: BatchPrintSettings,
    target_w: int,
    target_h: int,
    is_duplex: bool,
) -> Iterable[QImage]:
    """Yield physical sheet-side QImages for all copies of one PDF item."""
    eff_pps = item.effective_pages_per_side(settings.pages_per_side)
    side_count = composer.sheet_side_count(selected_pages, eff_pps)
    if side_count <= 0:
        return

    grayscale = (
        item.driver_is_grayscale
        if item.driver_is_grayscale is not None
        else settings.grayscale
    )
    copies = max(1, item.copies)

    for copy_idx in range(copies):
        for side_idx in range(side_count):
            yield composer.render_sheet_side_image(
                selected_pages=selected_pages,
                side_index=side_idx,
                width_px=target_w,
                height_px=target_h,
                pages_per_side=eff_pps,
                scaling_mode=settings.scaling_mode,
                grayscale=grayscale,
                draw_cell_borders=eff_pps > 1,
            )
        # In duplex mode, pad odd-sided copy with 1 blank page so next copy starts on front
        if is_duplex and (side_count % 2 == 1) and (copy_idx < copies - 1):
            blank = QImage(target_w, target_h, QImage.Format.Format_RGB32)
            blank.fill(QColor("#ffffff"))
            yield blank


def execute_batch_print(
    items: Sequence[BatchPrintItem],
    settings: BatchPrintSettings,
    print_options: PrintOptions,
    price_per_paper: float,
    manual_price_override: bool = False,
    output_pdf_path: str = "",
    on_progress: ProgressCallback | None = None,
    is_cancelled: CancelCheck | None = None,
) -> BatchPrintResult:
    """Execute the batch print job for all included PDFs plus optional end Summary Report."""
    active_items = [item for item in items if item.included]
    if not active_items:
        raise ValueError("Select at least one PDF file to batch print.")

    # Pre-validate all page ranges before starting any printer job
    resolved_map: dict[int, list[int]] = {}
    for idx, item in enumerate(active_items):
        pages = item.resolved_pages()
        if not pages:
            raise ValueError(f"'{item.document.file_name}' has no printable pages.")
        resolved_map[idx] = pages

    total_steps = len(active_items) + (1 if settings.include_summary_page else 0)
    summary = calculate_batch_summary(active_items, print_options, price_per_paper)

    # Mode A: Built-in combined PDF output (all batch PDFs + end summary in one PDF)
    if settings.printer_name == BUILTIN_PDF_PRINTER_ID:
        if not output_pdf_path:
            raise ValueError("An output PDF path is required for built-in PDF export.")
        return _execute_batch_to_pdf(
            active_items=active_items,
            resolved_map=resolved_map,
            settings=settings,
            print_options=print_options,
            summary=summary,
            manual_price_override=manual_price_override,
            output_pdf_path=output_pdf_path,
            total_steps=total_steps,
            on_progress=on_progress,
            is_cancelled=is_cancelled,
        )

    # Mode B: Real system printer (each PDF as its own job + summary job at end)
    printed_pdfs = 0
    total_sides = 0
    summary_printed = False

    for idx, item in enumerate(active_items):
        if is_cancelled and is_cancelled():
            return BatchPrintResult(
                printed_pdfs=printed_pdfs,
                total_physical_sides=total_sides,
                summary_printed=False,
                cancelled=True,
            )

        if on_progress:
            on_progress(idx + 1, total_steps, f"Printing {item.document.file_name}...")

        selected_pages = resolved_map[idx]
        composer = PdfSheetComposer(item.document.file_path)
        try:
            use_devmode = (
                item.driver_devmode
                if item.has_driver_override_for(settings.printer_name)
                else (
                    settings.global_devmode
                    if settings.has_global_driver_for(settings.printer_name)
                    else None
                )
            )
            eff_side = item.effective_print_side(settings.print_side)
            effective_duplex = (
                item.driver_is_duplex
                if item.driver_is_duplex is not None
                else (
                    eff_side is PrintSide.DOUBLE
                    if item.print_override is not None
                    else (
                        settings.global_driver_is_duplex
                        if settings.global_driver_is_duplex is not None
                        else (eff_side is PrintSide.DOUBLE)
                    )
                )
            )

            if IS_WINDOWS and use_devmode is not None:
                def _image_gen(
                    page_w: int,
                    page_h: int,
                    dpi_x: int,
                    dpi_y: int,
                    _c: PdfSheetComposer = composer,
                    _item: BatchPrintItem = item,
                    _pages: list[int] = selected_pages,
                    _dup: bool = effective_duplex,
                ) -> Iterable[QImage]:
                    scale = min(1.0, 300.0 / max(72.0, float(max(dpi_x, dpi_y))))
                    rw = max(200, int(round(page_w * scale)))
                    rh = max(200, int(round(page_h * scale)))
                    return _iter_item_sheet_images(
                        _c, _item, _pages, settings, rw, rh, _dup
                    )

                pages_sent = print_images_to_windows_printer(
                    printer_name=settings.printer_name,
                    doc_title=item.document.file_name,
                    page_images_factory=_image_gen,
                    devmode_bytes=use_devmode,
                    force_single_copy_in_devmode=True,
                )
                total_sides += pages_sent
            else:
                pages_sent = _print_item_via_qprinter(
                    composer=composer,
                    item=item,
                    selected_pages=selected_pages,
                    settings=settings,
                    is_duplex=effective_duplex,
                )
                total_sides += pages_sent

            printed_pdfs += 1
        finally:
            composer.close()

    # Auto-print summary report at end of batch
    if settings.include_summary_page:
        if is_cancelled and is_cancelled():
            return BatchPrintResult(
                printed_pdfs=printed_pdfs,
                total_physical_sides=total_sides,
                summary_printed=False,
                cancelled=True,
            )

        if on_progress:
            on_progress(total_steps, total_steps, "Printing Batch Summary Report...")

        summary_renderer = _build_summary_renderer(
            summary, print_options, settings, manual_price_override
        )
        summary_pages = _print_summary_to_printer(
            renderer=summary_renderer,
            settings=settings,
        )
        total_sides += summary_pages
        summary_printed = True

    return BatchPrintResult(
        printed_pdfs=printed_pdfs,
        total_physical_sides=total_sides,
        summary_printed=summary_printed,
        cancelled=False,
    )


def _print_item_via_qprinter(
    composer: PdfSheetComposer,
    item: BatchPrintItem,
    selected_pages: Sequence[int],
    settings: BatchPrintSettings,
    is_duplex: bool,
) -> int:
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setPrinterName(settings.printer_name)
    printer.setDocName(item.document.file_name)
    printer.setResolution(min(settings.dpi, 300))

    eff_pps = item.effective_pages_per_side(settings.pages_per_side)
    orientation = _resolve_item_orientation(
        item, composer, selected_pages, eff_pps
    )
    layout = QPageLayout(
        QPageSize(settings.page_size_id),
        orientation,
        QMarginsF(0.0, 0.0, 0.0, 0.0),
        QPageLayout.Unit.Inch,
    )
    printer.setPageLayout(layout)
    printer.setFullPage(True)
    printer.setDuplex(
        QPrinter.DuplexMode.DuplexLongSide
        if is_duplex
        else QPrinter.DuplexMode.DuplexNone
    )
    printer.setColorMode(
        QPrinter.ColorMode.GrayScale
        if settings.grayscale
        else QPrinter.ColorMode.Color
    )

    painter = QPainter()
    if not painter.begin(printer):
        raise RuntimeError(
            f"Unable to start print job '{item.document.file_name}' on '{settings.printer_name}'."
        )

    sent = 0
    try:
        paper_rect = QRectF(printer.paperRect(QPrinter.Unit.DevicePixel))
        rw = max(200, int(round(paper_rect.width())))
        rh = max(200, int(round(paper_rect.height())))
        target_rect = QRectF(0.0, 0.0, paper_rect.width(), paper_rect.height())

        for idx, img in enumerate(
            _iter_item_sheet_images(
                composer, item, selected_pages, settings, rw, rh, is_duplex
            )
        ):
            if idx > 0:
                printer.newPage()
            painter.drawImage(target_rect, img)
            sent += 1
    finally:
        painter.end()
    return sent


def _print_summary_to_printer(
    renderer: ReportDocumentRenderer,
    settings: BatchPrintSettings,
) -> int:
    printer = QPrinter(QPrinter.PrinterMode.HighResolution)
    printer.setPrinterName(settings.printer_name)
    printer.setDocName(f"{APP_NAME} - Batch Summary Report")
    printer.setPageLayout(renderer.page_layout)
    printer.setFullPage(True)
    printer.setResolution(settings.dpi)
    printer.setDuplex(QPrinter.DuplexMode.DuplexNone)
    printer.setColorMode(
        QPrinter.ColorMode.GrayScale
        if settings.grayscale
        else QPrinter.ColorMode.Color
    )

    painter = QPainter()
    if not painter.begin(printer):
        raise RuntimeError(
            f"Unable to print Batch Summary Report on '{settings.printer_name}'."
        )

    sent = 0
    try:
        paper_rect = QRectF(printer.paperRect(QPrinter.Unit.DevicePixel))
        target_rect = QRectF(0.0, 0.0, paper_rect.width(), paper_rect.height())
        for sheet_idx in range(renderer.sheet_count):
            if sheet_idx > 0:
                printer.newPage()
            renderer.render_sheet(painter, sheet_idx, target_rect, fill_white=False)
            sent += 1
    finally:
        painter.end()
    return sent


def _execute_batch_to_pdf(
    active_items: Sequence[BatchPrintItem],
    resolved_map: dict[int, list[int]],
    settings: BatchPrintSettings,
    print_options: PrintOptions,
    summary: CalculationSummary,
    manual_price_override: bool,
    output_pdf_path: str,
    total_steps: int,
    on_progress: ProgressCallback | None,
    is_cancelled: CancelCheck | None,
) -> BatchPrintResult:
    writer = QPdfWriter(output_pdf_path)
    writer.setTitle(f"{APP_NAME} - Batch Print Output")
    writer.setCreator(APP_NAME)
    render_dpi = min(settings.dpi, 200)
    writer.setResolution(render_dpi)
    writer.setPageLayout(
        QPageLayout(
            QPageSize(settings.page_size_id),
            QPageLayout.Orientation.Portrait,
            QMarginsF(0.0, 0.0, 0.0, 0.0),
            QPageLayout.Unit.Inch,
        )
    )

    painter = QPainter()
    if not painter.begin(writer):
        raise RuntimeError(f"Unable to write batch PDF '{output_pdf_path}'.")

    printed_pdfs = 0
    total_sides = 0
    summary_printed = False
    is_duplex = settings.print_side is PrintSide.DOUBLE

    try:
        for idx, item in enumerate(active_items):
            if is_cancelled and is_cancelled():
                return BatchPrintResult(
                    printed_pdfs=printed_pdfs,
                    total_physical_sides=total_sides,
                    summary_printed=False,
                    cancelled=True,
                    output_pdf_path=output_pdf_path,
                )

            if on_progress:
                on_progress(idx + 1, total_steps, f"Adding {item.document.file_name}...")

            selected_pages = resolved_map[idx]
            composer = PdfSheetComposer(item.document.file_path)
            try:
                eff_pps = item.effective_pages_per_side(settings.pages_per_side)
                eff_duplex = item.effective_print_side(settings.print_side) is PrintSide.DOUBLE
                orientation = _resolve_item_orientation(
                    item, composer, selected_pages, eff_pps
                )
                page_layout = QPageLayout(
                    QPageSize(settings.page_size_id),
                    orientation,
                    QMarginsF(0.0, 0.0, 0.0, 0.0),
                    QPageLayout.Unit.Inch,
                )

                size_px = page_layout.fullRectPixels(render_dpi)
                rw = max(200, size_px.width())
                rh = max(200, size_px.height())

                for img in _iter_item_sheet_images(
                    composer, item, selected_pages, settings, rw, rh, eff_duplex
                ):
                    if total_sides > 0:
                        writer.setPageLayout(page_layout)
                        writer.newPage()
                    else:
                        writer.setPageLayout(page_layout)
                    target = QRectF(0.0, 0.0, float(writer.width()), float(writer.height()))
                    painter.drawImage(target, img)
                    total_sides += 1
                printed_pdfs += 1
            finally:
                composer.close()

        if settings.include_summary_page:
            if on_progress:
                on_progress(total_steps, total_steps, "Appending Batch Summary Report...")
            summary_renderer = _build_summary_renderer(
                summary, print_options, settings, manual_price_override
            )
            summary_layout = QPageLayout(
                QPageSize(settings.page_size_id),
                QPageLayout.Orientation.Portrait,
                QMarginsF(0.0, 0.0, 0.0, 0.0),
                QPageLayout.Unit.Inch,
            )
            for sheet_idx in range(summary_renderer.sheet_count):
                writer.setPageLayout(summary_layout)
                if total_sides > 0:
                    writer.newPage()
                target = QRectF(0.0, 0.0, float(writer.width()), float(writer.height()))
                summary_renderer.render_sheet(painter, sheet_idx, target, fill_white=False)
                total_sides += 1
            summary_printed = True
    finally:
        painter.end()

    return BatchPrintResult(
        printed_pdfs=printed_pdfs,
        total_physical_sides=total_sides,
        summary_printed=summary_printed,
        cancelled=False,
        output_pdf_path=output_pdf_path,
    )
