"""Adobe-style Print Preview & Printer Options dialog for PDF Print Calculator."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import math
from pathlib import Path

from PySide6.QtCore import QMarginsF, QRectF, QSize, QSizeF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QGuiApplication,
    QPageLayout,
    QPageSize,
    QPainter,
    QPainterPath,
    QPdfWriter,
    QPen,
    QTextDocument,
)
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QStyle,
    QStyleOptionButton,
    QVBoxLayout,
    QWidget,
)

from app import APP_NAME
from app.models import CalculationSummary, PrintOptions
from app.report import (
    ReportContentMode,
    ReportRenderOptions,
    build_report_html,
    build_summary_text,
    compute_booklet_spreads,
    filter_page_sequence,
    parse_page_range,
)
from app.ui import icons

BUILTIN_PDF_PRINTER_ID = "__BUILTIN_PDF__"
BUILTIN_PDF_PRINTER_LABEL = "Save as PDF (Built-in)"

PAPER_SIZE_CHOICES: tuple[tuple[str, QPageSize.PageSizeId], ...] = (
    ("A4 (8.27 × 11.69 in)", QPageSize.PageSizeId.A4),
    ("Letter (8.50 × 11.00 in)", QPageSize.PageSizeId.Letter),
    ("Legal (8.50 × 14.00 in)", QPageSize.PageSizeId.Legal),
    ("A5 (5.83 × 8.27 in)", QPageSize.PageSizeId.A5),
    ("A3 (11.69 × 16.54 in)", QPageSize.PageSizeId.A3),
)

DUPLEX_CHOICES: tuple[tuple[str, QPrinter.DuplexMode], ...] = (
    ("None (Single-sided)", QPrinter.DuplexMode.DuplexNone),
    ("Flip on Long Edge (Book)", QPrinter.DuplexMode.DuplexLongSide),
    ("Flip on Short Edge (Calendar)", QPrinter.DuplexMode.DuplexShortSide),
)

DPI_CHOICES: tuple[tuple[str, int], ...] = (
    ("Draft (150 DPI)", 150),
    ("Normal (300 DPI)", 300),
    ("High (600 DPI)", 600),
)

_CANONICAL_DPI = 96.0


class TickCheckBox(QCheckBox):
    """QCheckBox that paints a crisp white checkmark when checked under custom QSS."""

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if not self.isChecked():
            return
        opt = QStyleOptionButton()
        self.initStyleOption(opt)
        ind = self.style().subElementRect(
            QStyle.SubElement.SE_CheckBoxIndicator, opt, self
        )
        if ind.isNull():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        path = QPainterPath()
        path.moveTo(ind.left() + ind.width() * 0.22, ind.top() + ind.height() * 0.52)
        path.lineTo(ind.left() + ind.width() * 0.43, ind.top() + ind.height() * 0.72)
        path.lineTo(ind.left() + ind.width() * 0.78, ind.top() + ind.height() * 0.28)
        pen = QPen(
            QColor("#ffffff"),
            2.0,
            Qt.PenStyle.SolidLine,
            Qt.PenCapStyle.RoundCap,
            Qt.PenJoinStyle.RoundJoin,
        )
        painter.setPen(pen)
        painter.drawPath(path)
        painter.end()


@dataclass
class PrintJobConfig:
    """Mutable print configuration shared across preview and actual print output."""

    page_size_id: QPageSize.PageSizeId = QPageSize.PageSizeId.A4
    margins_in: tuple[float, float, float, float] = (0.50, 0.50, 0.50, 0.50)  # L, T, R, B
    orientation_mode: str = "auto"  # "auto" | "portrait" | "landscape"
    sizing_mode: str = "size"  # "size" | "poster" | "multiple" | "booklet"
    size_option: str = "shrink"  # "fit" | "actual" | "shrink" | "custom"
    custom_scale_pct: int = 100
    choose_paper_by_size: bool = False
    poster_tile_scale_pct: int = 150
    poster_overlap_in: float = 0.05
    poster_cut_marks: bool = False
    multiple_pages_per_sheet: int = 2
    multiple_order: str = "horizontal"  # "horizontal" | "vertical"
    multiple_border: bool = True
    booklet_subset: str = "both"  # "both" | "front" | "back"
    booklet_binding: str = "left"  # "left" | "right"
    grayscale: bool = False
    save_ink: bool = False
    content_mode: ReportContentMode = ReportContentMode.FULL
    include_header_footer: bool = True
    duplex_mode: QPrinter.DuplexMode = QPrinter.DuplexMode.DuplexNone
    dpi: int = 300
    collate: bool = True


class ReportDocumentRenderer:
    """WYSIWYG paginator & renderer used by both the preview canvas and QPrinter."""

    def __init__(
        self,
        summary: CalculationSummary,
        print_options: PrintOptions,
        manual_price_override: bool = False,
        generated_at: datetime | None = None,
    ) -> None:
        self._summary = summary
        self._print_options = print_options
        self._manual_price_override = manual_price_override
        self._generated_at = generated_at or datetime.now()
        self._config = PrintJobConfig()
        self._doc = QTextDocument()
        self._page_layout = QPageLayout()
        self._logical_page_size = QSizeF(1.0, 1.0)
        self._full_sheet_size = QSizeF(1.0, 1.0)
        self._margin_left = 0.0
        self._margin_top = 0.0
        self._content_rect = QRectF()
        self._logical_pages = 1
        self._sheet_count = 1
        self._effective_scale_pct = 100
        self._poster_grid: tuple[int, int] = (1, 1)
        self._booklet_spreads: list[tuple[int | None, int | None]] = []
        self.rebuild(self._config)

    @property
    def page_layout(self) -> QPageLayout:
        return self._page_layout

    @property
    def logical_page_count(self) -> int:
        return self._logical_pages

    @property
    def sheet_count(self) -> int:
        return self._sheet_count

    @property
    def effective_scale_percent(self) -> int:
        return self._effective_scale_pct

    def sheet_dimensions_inches(self) -> tuple[float, float]:
        size_in = self._page_layout.fullRect(QPageLayout.Unit.Inch).size()
        return (size_in.width(), size_in.height())

    def _resolved_orientation(self, config: PrintJobConfig) -> QPageLayout.Orientation:
        if config.orientation_mode == "portrait":
            return QPageLayout.Orientation.Portrait
        if config.orientation_mode == "landscape":
            return QPageLayout.Orientation.Landscape

        # Auto orientation: landscape for booklet, 2/6-up multiple, or detailed narrow paper
        if config.sizing_mode == "booklet":
            return QPageLayout.Orientation.Landscape
        if config.sizing_mode == "multiple" and config.multiple_pages_per_sheet in (2, 6):
            return QPageLayout.Orientation.Landscape
        if (
            config.content_mode is ReportContentMode.DETAILED
            and config.page_size_id == QPageSize.PageSizeId.A5
        ):
            return QPageLayout.Orientation.Landscape
        return QPageLayout.Orientation.Portrait

    def rebuild(self, config: PrintJobConfig) -> None:
        """Rebuild the paginated QTextDocument and physical sheet layout."""
        self._config = config
        orientation = self._resolved_orientation(config)
        left, top, right, bottom = config.margins_in
        self._page_layout = QPageLayout(
            QPageSize(config.page_size_id),
            orientation,
            QMarginsF(left, top, right, bottom),
            QPageLayout.Unit.Inch,
        )

        full_in = self._page_layout.fullRect(QPageLayout.Unit.Inch)
        paint_in = self._page_layout.paintRect(QPageLayout.Unit.Inch)

        full_w = max(100.0, full_in.width() * _CANONICAL_DPI)
        full_h = max(100.0, full_in.height() * _CANONICAL_DPI)
        self._full_sheet_size = QSizeF(full_w, full_h)

        self._margin_left = max(0.0, paint_in.x() * _CANONICAL_DPI)
        self._margin_top = max(0.0, paint_in.y() * _CANONICAL_DPI)
        content_w = max(80.0, paint_in.width() * _CANONICAL_DPI)
        content_h = max(80.0, paint_in.height() * _CANONICAL_DPI)
        self._content_rect = QRectF(self._margin_left, self._margin_top, content_w, content_h)

        # For logical pagination, Booklet and Multiple lay out portrait logical pages
        if config.sizing_mode in ("booklet", "multiple"):
            portrait_layout = QPageLayout(
                QPageSize(config.page_size_id),
                QPageLayout.Orientation.Portrait,
                QMarginsF(left, top, right, bottom),
                QPageLayout.Unit.Inch,
            )
            p_paint = portrait_layout.paintRect(QPageLayout.Unit.Inch)
            logical_w = max(80.0, p_paint.width() * _CANONICAL_DPI)
            logical_h = max(80.0, p_paint.height() * _CANONICAL_DPI)
        else:
            logical_w = content_w
            logical_h = content_h

        self._logical_page_size = QSizeF(logical_w, logical_h)

        render_opts = ReportRenderOptions(
            grayscale=config.grayscale,
            save_ink=config.save_ink,
            content_mode=config.content_mode,
            manual_price_override=self._manual_price_override,
            include_header_footer=config.include_header_footer,
        )
        html = build_report_html(
            self._summary,
            self._print_options,
            render_options=render_opts,
            generated_at=self._generated_at,
        )

        self._doc = QTextDocument()
        self._doc.setDefaultFont(QFont("Segoe UI", 9))
        self._doc.setDocumentMargin(4.0)
        self._doc.setPageSize(self._logical_page_size)
        self._doc.setHtml(html)
        self._logical_pages = max(1, self._doc.pageCount())

        # Compute physical sheets & effective scale
        if config.sizing_mode == "size":
            self._sheet_count = self._logical_pages
            if config.size_option == "custom":
                self._effective_scale_pct = config.custom_scale_pct
            elif config.size_option == "fit":
                self._effective_scale_pct = self._compute_fit_scale_pct()
            elif config.size_option == "shrink":
                self._effective_scale_pct = min(100, self._compute_fit_scale_pct())
            else:
                self._effective_scale_pct = 100
        elif config.sizing_mode == "poster":
            scale = max(0.5, config.poster_tile_scale_pct / 100.0)
            overlap_px = max(0.0, config.poster_overlap_in * _CANONICAL_DPI)
            step_w = max(24.0, content_w - overlap_px)
            step_h = max(24.0, content_h - overlap_px)
            cols = max(1, math.ceil((logical_w * scale) / step_w))
            rows = max(1, math.ceil((logical_h * scale) / step_h))
            self._poster_grid = (cols, rows)
            self._sheet_count = self._logical_pages * cols * rows
            self._effective_scale_pct = config.poster_tile_scale_pct
        elif config.sizing_mode == "multiple":
            n_up = max(2, config.multiple_pages_per_sheet)
            self._sheet_count = max(1, math.ceil(self._logical_pages / n_up))
            cols, rows = self._multiple_grid(n_up)
            cell_w = content_w / cols
            cell_h = content_h / rows
            fit_ratio = min(cell_w / logical_w, cell_h / logical_h)
            self._effective_scale_pct = max(10, round(fit_ratio * 100))
        else:  # booklet
            self._booklet_spreads = compute_booklet_spreads(
                self._logical_pages,
                binding=config.booklet_binding,
                subset=config.booklet_subset,
            )
            self._sheet_count = max(1, len(self._booklet_spreads))
            cell_w = content_w / 2.0
            fit_ratio = min(cell_w / logical_w, content_h / logical_h)
            self._effective_scale_pct = max(10, round(fit_ratio * 100))

    def _compute_fit_scale_pct(self) -> int:
        ideal_w = max(1.0, self._doc.idealWidth())
        content_w = self._content_rect.width()
        if ideal_w > content_w:
            return max(25, round((content_w / ideal_w) * 100))
        return 100

    @staticmethod
    def _multiple_grid(n_up: int) -> tuple[int, int]:
        mapping = {2: (2, 1), 4: (2, 2), 6: (3, 2), 9: (3, 3)}
        return mapping.get(n_up, (2, 2))

    def _draw_logical_page(
        self,
        painter: QPainter,
        logical_index: int,
        dest_rect: QRectF,
        scale_override: float | None = None,
    ) -> None:
        """Render a single 0-based logical QTextDocument page into dest_rect."""
        if logical_index < 0 or logical_index >= self._logical_pages:
            return

        lw = self._logical_page_size.width()
        lh = self._logical_page_size.height()
        scale = (
            scale_override
            if scale_override is not None
            else min(dest_rect.width() / lw, dest_rect.height() / lh)
        )
        draw_w = lw * scale
        draw_h = lh * scale
        offset_x = dest_rect.x() + (dest_rect.width() - draw_w) / 2.0
        offset_y = dest_rect.y() + (dest_rect.height() - draw_h) / 2.0
        # Top-align in Size mode so normal pages start at top margin cleanly
        if self._config.sizing_mode == "size":
            offset_y = dest_rect.y()

        painter.save()
        painter.setClipRect(dest_rect)
        painter.translate(offset_x, offset_y)
        painter.scale(scale, scale)
        painter.translate(0.0, -logical_index * lh)
        clip = QRectF(0.0, logical_index * lh, lw, lh)
        self._doc.drawContents(painter, clip)
        painter.restore()

    def render_sheet(
        self,
        painter: QPainter,
        sheet_index: int,
        target_rect: QRectF,
        fill_white: bool = True,
    ) -> None:
        """Render 0-based physical sheet into target_rect (works for preview and QPrinter)."""
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        if fill_white:
            painter.fillRect(target_rect, QColor("#ffffff"))

        full_w = self._full_sheet_size.width()
        full_h = self._full_sheet_size.height()
        sx = target_rect.width() / full_w
        sy = target_rect.height() / full_h

        painter.translate(target_rect.x(), target_rect.y())
        painter.scale(sx, sy)

        mode = self._config.sizing_mode
        if mode == "size":
            scale = max(0.1, self._effective_scale_pct / 100.0)
            self._draw_logical_page(painter, sheet_index, self._content_rect, scale_override=scale)
        elif mode == "multiple":
            self._paint_multiple_sheet(painter, sheet_index)
        elif mode == "booklet":
            self._paint_booklet_sheet(painter, sheet_index)
        elif mode == "poster":
            self._paint_poster_sheet(painter, sheet_index)

        # Subtle page footer when headers/footers are enabled in Size mode
        if self._config.include_header_footer and mode == "size":
            # Use pixel size in canonical 96-DPI space so painter.scale(sx, sy)
            # does not double-scale the font on high-DPI QPrinter / QPdfWriter devices.
            footer_font = QFont("Segoe UI")
            footer_font.setPixelSize(11)
            painter.setFont(footer_font)
            painter.setPen(QColor("#64748b" if not self._config.grayscale else "#4b5563"))
            bottom_margin = max(
                18.0,
                self._full_sheet_size.height() - self._content_rect.bottom(),
            )
            footer_h = 16.0
            footer_y = self._full_sheet_size.height() - max(
                footer_h + 6.0, bottom_margin * 0.65
            )
            footer_rect = QRectF(
                self._content_rect.x(),
                footer_y,
                self._content_rect.width(),
                footer_h,
            )
            painter.drawText(
                footer_rect,
                Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                f"Page {sheet_index + 1} of {self._sheet_count}",
            )

        painter.restore()

    def _paint_multiple_sheet(self, painter: QPainter, sheet_index: int) -> None:
        n_up = max(2, self._config.multiple_pages_per_sheet)
        cols, rows = self._multiple_grid(n_up)
        gap = 10.0
        cell_w = (self._content_rect.width() - gap * (cols - 1)) / cols
        cell_h = (self._content_rect.height() - gap * (rows - 1)) / rows
        base_page = sheet_index * n_up

        for slot in range(n_up):
            page_idx = base_page + slot
            if page_idx >= self._logical_pages:
                break
            if self._config.multiple_order == "vertical":
                col = slot // rows
                row = slot % rows
            else:
                row = slot // cols
                col = slot % cols

            cell_rect = QRectF(
                self._content_rect.x() + col * (cell_w + gap),
                self._content_rect.y() + row * (cell_h + gap),
                cell_w,
                cell_h,
            )
            self._draw_logical_page(painter, page_idx, cell_rect)
            if self._config.multiple_border:
                painter.save()
                painter.setPen(QPen(QColor("#94a3b8"), 0.8))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawRect(cell_rect)
                painter.restore()

    def _paint_booklet_sheet(self, painter: QPainter, sheet_index: int) -> None:
        if sheet_index < 0 or sheet_index >= len(self._booklet_spreads):
            return
        left_page, right_page = self._booklet_spreads[sheet_index]
        gap = 14.0
        half_w = (self._content_rect.width() - gap) / 2.0
        left_rect = QRectF(
            self._content_rect.x(),
            self._content_rect.y(),
            half_w,
            self._content_rect.height(),
        )
        right_rect = QRectF(
            self._content_rect.x() + half_w + gap,
            self._content_rect.y(),
            half_w,
            self._content_rect.height(),
        )
        if left_page is not None:
            self._draw_logical_page(painter, left_page - 1, left_rect)
        if right_page is not None:
            self._draw_logical_page(painter, right_page - 1, right_rect)

        # Subtle center fold guide
        painter.save()
        fold_x = self._content_rect.x() + half_w + gap / 2.0
        pen = QPen(QColor("#cbd5e1"), 0.8, Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.drawLine(
            int(fold_x),
            int(self._content_rect.top()),
            int(fold_x),
            int(self._content_rect.bottom()),
        )
        painter.restore()

    def _paint_poster_sheet(self, painter: QPainter, sheet_index: int) -> None:
        cols, rows = self._poster_grid
        tiles_per_page = cols * rows
        logical_index = sheet_index // tiles_per_page
        tile_idx = sheet_index % tiles_per_page
        tile_row = tile_idx // cols
        tile_col = tile_idx % cols

        scale = max(0.5, self._config.poster_tile_scale_pct / 100.0)
        overlap_px = max(0.0, self._config.poster_overlap_in * _CANONICAL_DPI)
        step_w = max(24.0, self._content_rect.width() - overlap_px)
        step_h = max(24.0, self._content_rect.height() - overlap_px)
        lw = self._logical_page_size.width()
        lh = self._logical_page_size.height()

        painter.save()
        painter.setClipRect(self._content_rect)
        painter.translate(
            self._content_rect.x() - tile_col * step_w,
            self._content_rect.y() - tile_row * step_h,
        )
        painter.scale(scale, scale)
        painter.translate(0.0, -logical_index * lh)
        self._doc.drawContents(painter, QRectF(0.0, logical_index * lh, lw, lh))
        painter.restore()

        if self._config.poster_cut_marks:
            painter.save()
            painter.setPen(QPen(QColor("#64748b"), 0.8))
            r = self._content_rect
            mark = 10.0
            for cx, cy in (
                (r.left(), r.top()),
                (r.right(), r.top()),
                (r.left(), r.bottom()),
                (r.right(), r.bottom()),
            ):
                painter.drawLine(int(cx - mark), int(cy), int(cx + mark), int(cy))
                painter.drawLine(int(cx), int(cy - mark), int(cx), int(cy + mark))
            painter.restore()


class ReportPreviewCanvas(QWidget):
    """Crisp live page preview surface matching the Adobe Print dialog preview box."""

    def __init__(self, renderer: ReportDocumentRenderer, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._renderer = renderer
        self._current_sheet = 0
        self.setMinimumSize(210, 260)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_renderer(self, renderer: ReportDocumentRenderer) -> None:
        self._renderer = renderer
        self._current_sheet = 0
        self.update()

    def set_current_sheet(self, sheet_index: int) -> None:
        clamped = max(0, min(sheet_index, self._renderer.sheet_count - 1))
        if clamped != self._current_sheet:
            self._current_sheet = clamped
        self.update()

    @property
    def current_sheet(self) -> int:
        return self._current_sheet

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        avail = QRectF(self.rect()).adjusted(8.0, 6.0, -8.0, -6.0)
        w_in, h_in = self._renderer.sheet_dimensions_inches()
        aspect = w_in / max(0.1, h_in)

        if avail.width() / max(1.0, avail.height()) > aspect:
            page_h = avail.height()
            page_w = page_h * aspect
        else:
            page_w = avail.width()
            page_h = page_w / aspect

        page_rect = QRectF(
            avail.x() + (avail.width() - page_w) / 2.0,
            avail.y() + (avail.height() - page_h) / 2.0,
            page_w,
            page_h,
        )

        # Subtle paper drop shadow
        shadow_rect = page_rect.translated(2.0, 2.0)
        painter.fillRect(shadow_rect, QColor(15, 23, 42, 28))

        # Render live page contents
        self._renderer.render_sheet(painter, self._current_sheet, page_rect, fill_white=True)

        # Crisp dark page outline matching attached screenshot
        painter.setPen(QPen(QColor("#0f172a"), 1.6))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(page_rect)
        painter.end()


class PageSetupDialog(QDialog):
    """Lightweight Page Setup modal for paper size, orientation, and margins."""

    def __init__(self, config: PrintJobConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Page Setup")
        self.setModal(True)
        self.setMinimumWidth(360)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.paper_combo = QComboBox()
        for label, size_id in PAPER_SIZE_CHOICES:
            self.paper_combo.addItem(label, size_id)
        idx = self.paper_combo.findData(config.page_size_id)
        if idx >= 0:
            self.paper_combo.setCurrentIndex(idx)
        form.addRow("Paper Size:", self.paper_combo)

        self.orient_combo = QComboBox()
        self.orient_combo.addItem("Auto", "auto")
        self.orient_combo.addItem("Portrait", "portrait")
        self.orient_combo.addItem("Landscape", "landscape")
        o_idx = self.orient_combo.findData(config.orientation_mode)
        if o_idx >= 0:
            self.orient_combo.setCurrentIndex(o_idx)
        form.addRow("Orientation:", self.orient_combo)

        margins_grid = QGridLayout()
        margins_grid.setSpacing(8)
        left, top, right, bottom = config.margins_in

        self.left_spin = self._margin_spin(left)
        self.top_spin = self._margin_spin(top)
        self.right_spin = self._margin_spin(right)
        self.bottom_spin = self._margin_spin(bottom)

        margins_grid.addWidget(QLabel("Left (in):"), 0, 0)
        margins_grid.addWidget(self.left_spin, 0, 1)
        margins_grid.addWidget(QLabel("Right (in):"), 0, 2)
        margins_grid.addWidget(self.right_spin, 0, 3)
        margins_grid.addWidget(QLabel("Top (in):"), 1, 0)
        margins_grid.addWidget(self.top_spin, 1, 1)
        margins_grid.addWidget(QLabel("Bottom (in):"), 1, 2)
        margins_grid.addWidget(self.bottom_spin, 1, 3)

        form.addRow("Margins:", margins_grid)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    @staticmethod
    def _margin_spin(value: float) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setRange(0.10, 2.50)
        spin.setDecimals(2)
        spin.setSingleStep(0.05)
        spin.setValue(value)
        return spin

    def apply_to(self, config: PrintJobConfig) -> None:
        config.page_size_id = self.paper_combo.currentData()
        config.orientation_mode = self.orient_combo.currentData()
        config.margins_in = (
            self.left_spin.value(),
            self.top_spin.value(),
            self.right_spin.value(),
            self.bottom_spin.value(),
        )


class PrinterPropertiesDialog(QDialog):
    """Printer Properties modal for paper size, duplexing, color mode, and DPI."""

    def __init__(
        self,
        printer_name: str,
        config: PrintJobConfig,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Properties — {printer_name}")
        self.setModal(True)
        self.setMinimumWidth(380)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        printer_lbl = QLabel(printer_name)
        printer_lbl.setStyleSheet("font-weight: 600;")
        form.addRow("Printer:", printer_lbl)

        self.paper_combo = QComboBox()
        for label, size_id in PAPER_SIZE_CHOICES:
            self.paper_combo.addItem(label, size_id)
        p_idx = self.paper_combo.findData(config.page_size_id)
        if p_idx >= 0:
            self.paper_combo.setCurrentIndex(p_idx)
        form.addRow("Paper Size:", self.paper_combo)

        self.duplex_combo = QComboBox()
        for label, mode in DUPLEX_CHOICES:
            self.duplex_combo.addItem(label, mode)
        d_idx = self.duplex_combo.findData(config.duplex_mode)
        if d_idx >= 0:
            self.duplex_combo.setCurrentIndex(d_idx)
        form.addRow("Two-Sided (Duplex):", self.duplex_combo)

        self.dpi_combo = QComboBox()
        for label, dpi_val in DPI_CHOICES:
            self.dpi_combo.addItem(label, dpi_val)
        dpi_idx = self.dpi_combo.findData(config.dpi)
        if dpi_idx >= 0:
            self.dpi_combo.setCurrentIndex(dpi_idx)
        form.addRow("Print Quality:", self.dpi_combo)

        self.color_combo = QComboBox()
        self.color_combo.addItem("Color", False)
        self.color_combo.addItem("Grayscale (Black & White)", True)
        self.color_combo.setCurrentIndex(1 if config.grayscale else 0)
        form.addRow("Color Mode:", self.color_combo)

        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def apply_to(self, config: PrintJobConfig) -> None:
        config.page_size_id = self.paper_combo.currentData()
        config.duplex_mode = self.duplex_combo.currentData()
        config.dpi = int(self.dpi_combo.currentData())
        config.grayscale = bool(self.color_combo.currentData())


class AdvancedPrintDialog(QDialog):
    """Advanced print setup modal (DPI, collation, headers/footers, clipboard copy)."""

    def __init__(
        self,
        config: PrintJobConfig,
        summary_text: str,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Advanced Print Setup")
        self.setModal(True)
        self.setMinimumWidth(360)
        self._summary_text = summary_text

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.dpi_combo = QComboBox()
        for label, dpi_val in DPI_CHOICES:
            self.dpi_combo.addItem(label, dpi_val)
        dpi_idx = self.dpi_combo.findData(config.dpi)
        if dpi_idx >= 0:
            self.dpi_combo.setCurrentIndex(dpi_idx)
        form.addRow("Resolution:", self.dpi_combo)

        self.duplex_combo = QComboBox()
        for label, mode in DUPLEX_CHOICES:
            self.duplex_combo.addItem(label, mode)
        d_idx = self.duplex_combo.findData(config.duplex_mode)
        if d_idx >= 0:
            self.duplex_combo.setCurrentIndex(d_idx)
        form.addRow("Duplex Mode:", self.duplex_combo)

        layout.addLayout(form)

        self.collate_check = TickCheckBox("Collate multiple copies (1-2-3, 1-2-3)")
        self.collate_check.setChecked(config.collate)
        layout.addWidget(self.collate_check)

        self.header_footer_check = TickCheckBox("Include report title, timestamp, and page numbers")
        self.header_footer_check.setChecked(config.include_header_footer)
        layout.addWidget(self.header_footer_check)

        copy_btn = QPushButton("Copy Plain-Text Summary to Clipboard")
        copy_btn.setProperty("class", "secondary-btn")
        copy_btn.clicked.connect(self._copy_text)
        layout.addWidget(copy_btn)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _copy_text(self) -> None:
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self._summary_text)
            QMessageBox.information(
                self,
                "Copied",
                "Calculation summary copied to clipboard.",
            )

    def apply_to(self, config: PrintJobConfig) -> None:
        config.dpi = int(self.dpi_combo.currentData())
        config.duplex_mode = self.duplex_combo.currentData()
        config.collate = self.collate_check.isChecked()
        config.include_header_footer = self.header_footer_check.isChecked()


class PrintPreviewDialog(QDialog):
    """Print dialog with live print preview and full printer options."""

    def __init__(
        self,
        summary: CalculationSummary,
        print_options: PrintOptions,
        manual_price_override: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("PrintPreviewDialog")
        self.setWindowTitle("Print")
        self.setWindowIcon(icons.icon_printer("#2563eb", 24))
        self.resize(860, 620)
        self.setMinimumSize(780, 560)

        self._summary = summary
        self._print_options = print_options
        self._manual_price_override = manual_price_override
        self._config = PrintJobConfig()
        self._renderer = ReportDocumentRenderer(
            summary=summary,
            print_options=print_options,
            manual_price_override=manual_price_override,
        )
        self.last_status_message: str = ""

        self._apply_dialog_styles()
        self._build_ui()
        self._populate_printers()
        self._refresh_preview(reset_page=True)

    # ------------------------------------------------------------------
    # Scoped Dialog Styling
    # ------------------------------------------------------------------
    def _apply_dialog_styles(self) -> None:
        self.setStyleSheet(
            """
            QDialog#PrintPreviewDialog {
                background-color: #f3f4f6;
            }
            QFrame.print-section {
                background-color: #f8fafc;
                border: 1px solid #d1d5db;
                border-radius: 6px;
            }
            QFrame#PreviewPane {
                background-color: #f8fafc;
                border: 1px solid #d1d5db;
                border-radius: 6px;
            }
            QLabel.section-heading {
                font-size: 12.5px;
                font-weight: 700;
                color: #0f172a;
            }
            QPushButton.mode-btn {
                background-color: #ffffff;
                color: #1e293b;
                border: 1px solid #cbd5e1;
                border-radius: 5px;
                padding: 7px 10px;
                font-size: 12.5px;
                font-weight: 500;
            }
            QPushButton.mode-btn:hover {
                background-color: #eff6ff;
                border-color: #93c5fd;
            }
            QPushButton.mode-btn:checked {
                background-color: #eff6ff;
                color: #1d4ed8;
                border: 1.5px solid #2563eb;
                font-weight: 700;
            }
            QPushButton.tool-btn {
                background-color: #ffffff;
                color: #1e293b;
                border: 1px solid #cbd5e1;
                border-radius: 5px;
                padding: 5px 12px;
                font-size: 12.5px;
                font-weight: 500;
            }
            QPushButton.tool-btn:hover {
                background-color: #f1f5f9;
                border-color: #94a3b8;
            }
            QPushButton.nav-arrow-btn {
                background-color: #ffffff;
                color: #1e293b;
                border: 1px solid #cbd5e1;
                border-radius: 4px;
                min-width: 28px;
                max-width: 28px;
                min-height: 24px;
                max-height: 24px;
                font-weight: 700;
            }
            QPushButton.nav-arrow-btn:hover {
                background-color: #eff6ff;
                border-color: #93c5fd;
            }
            QPushButton.nav-arrow-btn:disabled {
                color: #94a3b8;
                background-color: #f8fafc;
            }
            QPushButton.more-toggle {
                background-color: transparent;
                border: none;
                color: #1e293b;
                font-size: 12.5px;
                font-weight: 600;
                text-align: left;
                padding: 2px 0px;
            }
            QPushButton.more-toggle:hover {
                color: #2563eb;
            }
            QRadioButton {
                spacing: 6px;
                color: #0f172a;
                font-size: 12.5px;
            }
            QRadioButton::indicator {
                width: 14px;
                height: 14px;
                border-radius: 8px;
                border: 1.5px solid #94a3b8;
                background-color: #ffffff;
            }
            QRadioButton::indicator:hover {
                border-color: #2563eb;
            }
            QRadioButton::indicator:checked {
                width: 7px;
                height: 7px;
                border-radius: 8px;
                border: 5px solid #2563eb;
                background-color: #ffffff;
            }
            """
        )

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(10)

        # Top printer & copies bar
        root.addWidget(self._build_top_bar())

        # Middle split: Left options | Right live print preview
        body = QHBoxLayout()
        body.setSpacing(10)

        left_col = QVBoxLayout()
        left_col.setSpacing(8)
        left_col.addWidget(self._build_pages_to_print_section())
        left_col.addWidget(self._build_sizing_section())
        left_col.addWidget(self._build_orientation_section())
        left_col.addWidget(self._build_report_options_section())
        left_col.addStretch()

        body.addLayout(left_col, stretch=56)
        body.addWidget(self._build_preview_panel(), stretch=44)
        root.addLayout(body, stretch=1)

        # Bottom action footer
        root.addLayout(self._build_footer())

    def _build_top_bar(self) -> QFrame:
        bar = QFrame()
        bar.setProperty("class", "print-section")
        layout = QVBoxLayout(bar)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        # Row 1: Printer selector + Properties + Advanced + Help
        row1 = QHBoxLayout()
        row1.setSpacing(8)

        printer_lbl = QLabel("Printer:")
        printer_lbl.setStyleSheet("font-weight: 600;")
        self.printer_combo = QComboBox()
        self.printer_combo.setMinimumWidth(260)
        self.printer_combo.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.printer_combo.currentIndexChanged.connect(self._on_printer_changed)

        self.properties_btn = QPushButton("Properties")
        self.properties_btn.setProperty("class", "tool-btn")
        self.properties_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.properties_btn.clicked.connect(self._open_properties_dialog)

        self.advanced_btn = QPushButton("Advanced")
        self.advanced_btn.setProperty("class", "tool-btn")
        self.advanced_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.advanced_btn.clicked.connect(self._open_advanced_dialog)

        self.help_btn = QPushButton("Help")
        self.help_btn.setProperty("class", "link-btn")
        self.help_btn.setIcon(icons.icon_info("#2563eb", 15))
        self.help_btn.setIconSize(QSize(15, 15))
        self.help_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.help_btn.clicked.connect(self._show_help)

        row1.addWidget(printer_lbl)
        row1.addWidget(self.printer_combo, stretch=1)
        row1.addWidget(self.properties_btn)
        row1.addWidget(self.advanced_btn)
        row1.addSpacing(12)
        row1.addWidget(self.help_btn)
        layout.addLayout(row1)

        # Row 2: Copies + Grayscale + Save ink/toner
        row2 = QHBoxLayout()
        row2.setSpacing(14)

        copies_box = QHBoxLayout()
        copies_box.setSpacing(6)
        copies_lbl = QLabel("Copies:")
        copies_lbl.setStyleSheet("font-weight: 600;")
        self.copies_spin = QSpinBox()
        self.copies_spin.setRange(1, 999)
        self.copies_spin.setValue(1)
        self.copies_spin.setFixedWidth(70)
        copies_box.addWidget(copies_lbl)
        copies_box.addWidget(self.copies_spin)

        self.grayscale_check = TickCheckBox("Print in grayscale (black and white)")
        self.grayscale_check.setCursor(Qt.CursorShape.PointingHandCursor)
        self.grayscale_check.toggled.connect(self._on_visual_option_changed)

        self.save_ink_check = TickCheckBox("Save ink/toner")
        self.save_ink_check.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_ink_check.toggled.connect(self._on_visual_option_changed)

        ink_info = QLabel()
        ink_info.setPixmap(icons.pixmap_info("#64748b", 15))
        ink_info.setToolTip(
            "Removes shaded table fills and uses clean outlines to reduce ink and toner consumption."
        )

        row2.addLayout(copies_box)
        row2.addSpacing(24)
        row2.addWidget(self.grayscale_check)
        row2.addWidget(self.save_ink_check)
        row2.addWidget(ink_info)
        row2.addStretch()
        layout.addLayout(row2)

        return bar

    def _build_pages_to_print_section(self) -> QFrame:
        box = QFrame()
        box.setProperty("class", "print-section")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(7)

        heading = QLabel("Pages to Print")
        heading.setProperty("class", "section-heading")
        layout.addWidget(heading)

        radio_row = QHBoxLayout()
        radio_row.setSpacing(14)

        self.pages_all_radio = QRadioButton("All")
        self.pages_all_radio.setChecked(True)
        self.pages_current_radio = QRadioButton("Current")
        self.pages_range_radio = QRadioButton("Pages")

        self.pages_group = QButtonGroup(self)
        self.pages_group.addButton(self.pages_all_radio)
        self.pages_group.addButton(self.pages_current_radio)
        self.pages_group.addButton(self.pages_range_radio)

        self.pages_range_edit = QLineEdit()
        self.pages_range_edit.setPlaceholderText("e.g. 1 - 3, 5")
        self.pages_range_edit.setEnabled(False)
        self.pages_range_edit.setFixedWidth(155)

        self.pages_range_radio.toggled.connect(self.pages_range_edit.setEnabled)

        radio_row.addWidget(self.pages_all_radio)
        radio_row.addWidget(self.pages_current_radio)
        radio_row.addWidget(self.pages_range_radio)
        radio_row.addWidget(self.pages_range_edit)
        radio_row.addStretch()
        layout.addLayout(radio_row)

        # Collapsible More Options
        self.more_options_btn = QPushButton("▸ More Options")
        self.more_options_btn.setProperty("class", "more-toggle")
        self.more_options_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.more_options_btn.setCheckable(True)
        self.more_options_btn.toggled.connect(self._toggle_more_options)
        layout.addWidget(self.more_options_btn)

        self.more_options_panel = QWidget()
        more_layout = QHBoxLayout(self.more_options_panel)
        more_layout.setContentsMargins(14, 2, 0, 2)
        more_layout.setSpacing(12)

        more_layout.addWidget(QLabel("Subset:"))
        self.subset_combo = QComboBox()
        self.subset_combo.addItem("All pages in range", "all")
        self.subset_combo.addItem("Odd pages only", "odd")
        self.subset_combo.addItem("Even pages only", "even")
        more_layout.addWidget(self.subset_combo)

        self.reverse_pages_check = TickCheckBox("Reverse pages")
        more_layout.addWidget(self.reverse_pages_check)
        more_layout.addStretch()

        self.more_options_panel.setVisible(False)
        layout.addWidget(self.more_options_panel)

        return box

    def _build_sizing_section(self) -> QFrame:
        box = QFrame()
        box.setProperty("class", "print-section")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(12, 9, 12, 10)
        layout.setSpacing(9)

        head_row = QHBoxLayout()
        head_row.setSpacing(6)
        heading = QLabel("Page Sizing & Handling")
        heading.setProperty("class", "section-heading")
        info_lbl = QLabel()
        info_lbl.setPixmap(icons.pixmap_info("#64748b", 15))
        info_lbl.setToolTip(
            "Choose how report pages scale or arrange on physical sheets (Size, Poster, Multiple N-up, or Booklet)."
        )
        head_row.addWidget(heading)
        head_row.addWidget(info_lbl)
        head_row.addStretch()
        layout.addLayout(head_row)

        # 4 Mode buttons matching attached screenshot
        mode_row = QHBoxLayout()
        mode_row.setSpacing(6)

        self.mode_size_btn = self._create_mode_button("Size", True)
        self.mode_poster_btn = self._create_mode_button("Poster", False)
        self.mode_multiple_btn = self._create_mode_button("Multiple", False)
        self.mode_booklet_btn = self._create_mode_button("Booklet", False)

        self.sizing_mode_group = QButtonGroup(self)
        self.sizing_mode_group.setExclusive(True)
        for idx, btn in enumerate(
            (
                self.mode_size_btn,
                self.mode_poster_btn,
                self.mode_multiple_btn,
                self.mode_booklet_btn,
            )
        ):
            self.sizing_mode_group.addButton(btn, idx)
            mode_row.addWidget(btn, stretch=1)

        self.sizing_mode_group.idClicked.connect(self._on_sizing_mode_changed)
        layout.addLayout(mode_row)

        # Sub-panels for each sizing mode
        self.sizing_stack = QStackedWidget()
        self.sizing_stack.addWidget(self._build_size_subpanel())
        self.sizing_stack.addWidget(self._build_poster_subpanel())
        self.sizing_stack.addWidget(self._build_multiple_subpanel())
        self.sizing_stack.addWidget(self._build_booklet_subpanel())
        layout.addWidget(self.sizing_stack)

        return box

    def _create_mode_button(self, label: str, checked: bool) -> QPushButton:
        btn = QPushButton(label)
        btn.setProperty("class", "mode-btn")
        btn.setCheckable(True)
        btn.setChecked(checked)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return btn

    def _build_size_subpanel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 2, 0, 0)
        layout.setSpacing(8)

        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(7)

        self.size_fit_radio = QRadioButton("Fit")
        self.size_actual_radio = QRadioButton("Actual size")
        self.size_shrink_radio = QRadioButton("Shrink oversized pages")
        self.size_shrink_radio.setChecked(True)
        self.size_custom_radio = QRadioButton("Custom Scale:")

        self.size_option_group = QButtonGroup(self)
        for rb in (
            self.size_fit_radio,
            self.size_actual_radio,
            self.size_shrink_radio,
            self.size_custom_radio,
        ):
            self.size_option_group.addButton(rb)
            rb.toggled.connect(self._on_size_option_changed)

        self.custom_scale_spin = QSpinBox()
        self.custom_scale_spin.setRange(25, 400)
        self.custom_scale_spin.setValue(100)
        self.custom_scale_spin.setFixedWidth(74)
        self.custom_scale_spin.setEnabled(False)
        self.custom_scale_spin.valueChanged.connect(self._on_size_option_changed)

        custom_row = QHBoxLayout()
        custom_row.setSpacing(6)
        custom_row.addWidget(self.size_custom_radio)
        custom_row.addWidget(self.custom_scale_spin)
        custom_row.addWidget(QLabel("%"))
        custom_row.addStretch()

        grid.addWidget(self.size_fit_radio, 0, 0)
        grid.addWidget(self.size_actual_radio, 0, 1)
        grid.addWidget(self.size_shrink_radio, 1, 0)
        grid.addLayout(custom_row, 1, 1)
        layout.addLayout(grid)

        self.paper_source_check = TickCheckBox("Choose paper source by PDF page size")
        self.paper_source_check.setCursor(Qt.CursorShape.PointingHandCursor)
        layout.addWidget(self.paper_source_check)

        return panel

    def _build_poster_subpanel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(8)

        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(QLabel("Tile Scale:"))
        self.poster_scale_spin = QSpinBox()
        self.poster_scale_spin.setRange(100, 400)
        self.poster_scale_spin.setValue(150)
        self.poster_scale_spin.setFixedWidth(72)
        self.poster_scale_spin.valueChanged.connect(self._on_layout_option_changed)
        row.addWidget(self.poster_scale_spin)
        row.addWidget(QLabel("%"))

        row.addSpacing(12)
        row.addWidget(QLabel("Overlap:"))
        self.poster_overlap_spin = QDoubleSpinBox()
        self.poster_overlap_spin.setRange(0.0, 1.0)
        self.poster_overlap_spin.setSingleStep(0.05)
        self.poster_overlap_spin.setValue(0.05)
        self.poster_overlap_spin.setFixedWidth(72)
        self.poster_overlap_spin.valueChanged.connect(self._on_layout_option_changed)
        row.addWidget(self.poster_overlap_spin)
        row.addWidget(QLabel("in"))
        row.addStretch()
        layout.addLayout(row)

        self.poster_cut_marks_check = TickCheckBox("Cut marks")
        self.poster_cut_marks_check.toggled.connect(self._on_layout_option_changed)
        layout.addWidget(self.poster_cut_marks_check)
        layout.addStretch()
        return panel

    def _build_multiple_subpanel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(8)

        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(QLabel("Pages per sheet:"))
        self.multiple_pps_combo = QComboBox()
        for count in (2, 4, 6, 9):
            self.multiple_pps_combo.addItem(str(count), count)
        self.multiple_pps_combo.currentIndexChanged.connect(self._on_layout_option_changed)
        row.addWidget(self.multiple_pps_combo)

        row.addSpacing(10)
        row.addWidget(QLabel("Page order:"))
        self.multiple_order_combo = QComboBox()
        self.multiple_order_combo.addItem("Horizontal", "horizontal")
        self.multiple_order_combo.addItem("Vertical", "vertical")
        self.multiple_order_combo.currentIndexChanged.connect(self._on_layout_option_changed)
        row.addWidget(self.multiple_order_combo)
        row.addStretch()
        layout.addLayout(row)

        self.multiple_border_check = TickCheckBox("Print page border")
        self.multiple_border_check.setChecked(True)
        self.multiple_border_check.toggled.connect(self._on_layout_option_changed)
        layout.addWidget(self.multiple_border_check)
        layout.addStretch()
        return panel

    def _build_booklet_subpanel(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 4, 0, 0)
        layout.setSpacing(8)

        row = QHBoxLayout()
        row.setSpacing(10)
        row.addWidget(QLabel("Booklet subset:"))
        self.booklet_subset_combo = QComboBox()
        self.booklet_subset_combo.addItem("Both sides", "both")
        self.booklet_subset_combo.addItem("Front side only", "front")
        self.booklet_subset_combo.addItem("Back side only", "back")
        self.booklet_subset_combo.currentIndexChanged.connect(self._on_layout_option_changed)
        row.addWidget(self.booklet_subset_combo)

        row.addSpacing(10)
        row.addWidget(QLabel("Binding:"))
        self.booklet_binding_combo = QComboBox()
        self.booklet_binding_combo.addItem("Left", "left")
        self.booklet_binding_combo.addItem("Right", "right")
        self.booklet_binding_combo.currentIndexChanged.connect(self._on_layout_option_changed)
        row.addWidget(self.booklet_binding_combo)
        row.addStretch()
        layout.addLayout(row)
        layout.addStretch()
        return panel

    def _build_orientation_section(self) -> QFrame:
        box = QFrame()
        box.setProperty("class", "print-section")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(7)

        heading = QLabel("Orientation:")
        heading.setProperty("class", "section-heading")
        layout.addWidget(heading)

        row = QHBoxLayout()
        row.setSpacing(24)

        self.orient_auto_radio = QRadioButton("Auto")
        self.orient_auto_radio.setChecked(True)
        self.orient_portrait_radio = QRadioButton("Portrait")
        self.orient_landscape_radio = QRadioButton("Landscape")

        self.orient_group = QButtonGroup(self)
        for rb in (
            self.orient_auto_radio,
            self.orient_portrait_radio,
            self.orient_landscape_radio,
        ):
            self.orient_group.addButton(rb)
            rb.toggled.connect(self._on_layout_option_changed)

        row.addWidget(self.orient_auto_radio)
        row.addWidget(self.orient_portrait_radio)
        row.addWidget(self.orient_landscape_radio)
        row.addStretch()
        layout.addLayout(row)
        return box

    def _build_report_options_section(self) -> QFrame:
        box = QFrame()
        box.setProperty("class", "print-section")
        layout = QVBoxLayout(box)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(7)

        heading = QLabel("Report Content & Export")
        heading.setProperty("class", "section-heading")
        layout.addWidget(heading)

        row = QHBoxLayout()
        row.setSpacing(8)

        self.content_mode_combo = QComboBox()
        for mode in ReportContentMode:
            self.content_mode_combo.addItem(mode.value, mode)
        self.content_mode_combo.currentIndexChanged.connect(self._on_layout_option_changed)

        self.save_pdf_btn = QPushButton("Save as PDF...")
        self.save_pdf_btn.setProperty("class", "tool-btn")
        self.save_pdf_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_pdf_btn.clicked.connect(self.export_to_pdf_dialog)

        row.addWidget(self.content_mode_combo, stretch=1)
        row.addWidget(self.save_pdf_btn)
        layout.addLayout(row)
        return box

    def _build_preview_panel(self) -> QFrame:
        pane = QFrame()
        pane.setObjectName("PreviewPane")
        layout = QVBoxLayout(pane)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        self.scale_label = QLabel("Scale: 100%")
        self.scale_label.setStyleSheet("color: #334155; font-size: 12px; font-weight: 500;")
        layout.addWidget(self.scale_label)

        self.dimensions_label = QLabel("8.27 x 11.69 Inches")
        self.dimensions_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.dimensions_label.setStyleSheet("color: #0f172a; font-size: 12.5px; font-weight: 500;")
        layout.addWidget(self.dimensions_label)

        self.preview_canvas = ReportPreviewCanvas(self._renderer)
        layout.addWidget(self.preview_canvas, stretch=1)

        # Bottom page navigation bar: <  [slider]  >
        nav_row = QHBoxLayout()
        nav_row.setSpacing(8)

        self.prev_page_btn = QPushButton("<")
        self.prev_page_btn.setProperty("class", "nav-arrow-btn")
        self.prev_page_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.prev_page_btn.clicked.connect(self._go_prev_page)

        self.page_slider = QSlider(Qt.Orientation.Horizontal)
        self.page_slider.setMinimum(1)
        self.page_slider.setMaximum(1)
        self.page_slider.setValue(1)
        self.page_slider.valueChanged.connect(self._on_slider_changed)

        self.next_page_btn = QPushButton(">")
        self.next_page_btn.setProperty("class", "nav-arrow-btn")
        self.next_page_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_page_btn.clicked.connect(self._go_next_page)

        nav_row.addWidget(self.prev_page_btn)
        nav_row.addWidget(self.page_slider, stretch=1)
        nav_row.addWidget(self.next_page_btn)
        layout.addLayout(nav_row)

        self.page_counter_label = QLabel("Page 1 of 1")
        self.page_counter_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.page_counter_label.setStyleSheet("color: #334155; font-size: 12.5px;")
        layout.addWidget(self.page_counter_label)

        return pane

    def _build_footer(self) -> QHBoxLayout:
        footer = QHBoxLayout()
        footer.setSpacing(10)

        self.page_setup_btn = QPushButton("Page Setup...")
        self.page_setup_btn.setProperty("class", "tool-btn")
        self.page_setup_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.page_setup_btn.clicked.connect(self._open_page_setup_dialog)

        self.print_btn = QPushButton("Print")
        self.print_btn.setProperty("class", "primary-btn")
        self.print_btn.setMinimumWidth(96)
        self.print_btn.setDefault(True)
        self.print_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.print_btn.clicked.connect(self._on_print_clicked)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setProperty("class", "secondary-btn")
        self.cancel_btn.setMinimumWidth(96)
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.reject)

        footer.addWidget(self.page_setup_btn)
        footer.addStretch()
        footer.addWidget(self.print_btn)
        footer.addWidget(self.cancel_btn)
        return footer

    # ------------------------------------------------------------------
    # Printer Discovery & Config Sync
    # ------------------------------------------------------------------
    def _populate_printers(self) -> None:
        self.printer_combo.blockSignals(True)
        self.printer_combo.clear()

        available = list(QPrinterInfo.availablePrinters())
        default_name = QPrinterInfo.defaultPrinterName()

        selected_idx = -1
        pdf_printer_idx = -1

        for info in available:
            name = info.printerName()
            if not name:
                continue
            self.printer_combo.addItem(name, name)
            idx = self.printer_combo.count() - 1
            if name == default_name:
                selected_idx = idx
            if "print to pdf" in name.lower():
                pdf_printer_idx = idx

        # Always append built-in direct PDF writer so PDF export works without drivers
        self.printer_combo.addItem(BUILTIN_PDF_PRINTER_LABEL, BUILTIN_PDF_PRINTER_ID)

        if selected_idx >= 0:
            self.printer_combo.setCurrentIndex(selected_idx)
        elif pdf_printer_idx >= 0:
            self.printer_combo.setCurrentIndex(pdf_printer_idx)
        else:
            self.printer_combo.setCurrentIndex(0)

        self.printer_combo.blockSignals(False)

    def _sync_config_from_ui(self) -> None:
        self._config.grayscale = self.grayscale_check.isChecked()
        self._config.save_ink = self.save_ink_check.isChecked()
        self._config.choose_paper_by_size = self.paper_source_check.isChecked()

        mode_id = self.sizing_mode_group.checkedId()
        self._config.sizing_mode = ("size", "poster", "multiple", "booklet")[
            max(0, min(mode_id, 3))
        ]

        if self.size_fit_radio.isChecked():
            self._config.size_option = "fit"
        elif self.size_actual_radio.isChecked():
            self._config.size_option = "actual"
        elif self.size_custom_radio.isChecked():
            self._config.size_option = "custom"
        else:
            self._config.size_option = "shrink"

        self._config.custom_scale_pct = self.custom_scale_spin.value()
        self._config.poster_tile_scale_pct = self.poster_scale_spin.value()
        self._config.poster_overlap_in = self.poster_overlap_spin.value()
        self._config.poster_cut_marks = self.poster_cut_marks_check.isChecked()

        self._config.multiple_pages_per_sheet = int(
            self.multiple_pps_combo.currentData() or 2
        )
        self._config.multiple_order = str(
            self.multiple_order_combo.currentData() or "horizontal"
        )
        self._config.multiple_border = self.multiple_border_check.isChecked()

        self._config.booklet_subset = str(
            self.booklet_subset_combo.currentData() or "both"
        )
        self._config.booklet_binding = str(
            self.booklet_binding_combo.currentData() or "left"
        )

        if self.orient_portrait_radio.isChecked():
            self._config.orientation_mode = "portrait"
        elif self.orient_landscape_radio.isChecked():
            self._config.orientation_mode = "landscape"
        else:
            self._config.orientation_mode = "auto"

        self._config.content_mode = self.content_mode_combo.currentData()

    def _refresh_preview(self, reset_page: bool = False) -> None:
        self._sync_config_from_ui()
        self._renderer.rebuild(self._config)

        total_sheets = self._renderer.sheet_count
        current = 0 if reset_page else min(self.preview_canvas.current_sheet, total_sheets - 1)

        self.page_slider.blockSignals(True)
        self.page_slider.setMinimum(1)
        self.page_slider.setMaximum(max(1, total_sheets))
        self.page_slider.setValue(current + 1)
        self.page_slider.setEnabled(total_sheets > 1)
        self.page_slider.blockSignals(False)

        self.preview_canvas.set_current_sheet(current)
        self._update_preview_labels()

        # Keep placeholder/default range helpful
        default_range = f"1 - {total_sheets}" if total_sheets > 1 else "1"
        if not self.pages_range_edit.text().strip():
            self.pages_range_edit.setPlaceholderText(default_range)

    def _update_preview_labels(self) -> None:
        total_sheets = self._renderer.sheet_count
        current_one_based = self.preview_canvas.current_sheet + 1
        w_in, h_in = self._renderer.sheet_dimensions_inches()

        self.scale_label.setText(f"Scale: {self._renderer.effective_scale_percent}%")
        self.dimensions_label.setText(f"{w_in:.2f} x {h_in:.2f} Inches")
        self.page_counter_label.setText(f"Page {current_one_based} of {total_sheets}")
        self.prev_page_btn.setEnabled(current_one_based > 1)
        self.next_page_btn.setEnabled(current_one_based < total_sheets)

    # ------------------------------------------------------------------
    # Signal Handlers
    # ------------------------------------------------------------------
    def _on_printer_changed(self) -> None:
        is_builtin_pdf = self.printer_combo.currentData() == BUILTIN_PDF_PRINTER_ID
        self.print_btn.setText("Save PDF" if is_builtin_pdf else "Print")

    def _toggle_more_options(self, expanded: bool) -> None:
        self.more_options_panel.setVisible(expanded)
        self.more_options_btn.setText(
            "▾ More Options" if expanded else "▸ More Options"
        )

    def _on_visual_option_changed(self) -> None:
        self._refresh_preview(reset_page=False)

    def _on_sizing_mode_changed(self, mode_idx: int) -> None:
        self.sizing_stack.setCurrentIndex(mode_idx)
        self._refresh_preview(reset_page=True)

    def _on_size_option_changed(self) -> None:
        self.custom_scale_spin.setEnabled(self.size_custom_radio.isChecked())
        self._refresh_preview(reset_page=False)

    def _on_layout_option_changed(self) -> None:
        self._refresh_preview(reset_page=False)

    def _go_prev_page(self) -> None:
        if self.page_slider.value() > 1:
            self.page_slider.setValue(self.page_slider.value() - 1)

    def _go_next_page(self) -> None:
        if self.page_slider.value() < self.page_slider.maximum():
            self.page_slider.setValue(self.page_slider.value() + 1)

    def _on_slider_changed(self, value: int) -> None:
        self.preview_canvas.set_current_sheet(value - 1)
        self._update_preview_labels()

    def _open_page_setup_dialog(self) -> None:
        self._sync_config_from_ui()
        dlg = PageSetupDialog(self._config, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            dlg.apply_to(self._config)
            self._sync_orientation_radios_from_config()
            self._refresh_preview(reset_page=False)

    def _open_properties_dialog(self) -> None:
        self._sync_config_from_ui()
        printer_name = self.printer_combo.currentText() or "Printer"
        dlg = PrinterPropertiesDialog(printer_name, self._config, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            dlg.apply_to(self._config)
            self.grayscale_check.blockSignals(True)
            self.grayscale_check.setChecked(self._config.grayscale)
            self.grayscale_check.blockSignals(False)
            self._refresh_preview(reset_page=False)

    def _open_advanced_dialog(self) -> None:
        self._sync_config_from_ui()
        summary_text = build_summary_text(
            self._summary,
            self._print_options,
            manual_price_override=self._manual_price_override,
        )
        dlg = AdvancedPrintDialog(self._config, summary_text, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            dlg.apply_to(self._config)
            self._refresh_preview(reset_page=False)

    def _sync_orientation_radios_from_config(self) -> None:
        for rb in (
            self.orient_auto_radio,
            self.orient_portrait_radio,
            self.orient_landscape_radio,
        ):
            rb.blockSignals(True)
        if self._config.orientation_mode == "portrait":
            self.orient_portrait_radio.setChecked(True)
        elif self._config.orientation_mode == "landscape":
            self.orient_landscape_radio.setChecked(True)
        else:
            self.orient_auto_radio.setChecked(True)
        for rb in (
            self.orient_auto_radio,
            self.orient_portrait_radio,
            self.orient_landscape_radio,
        ):
            rb.blockSignals(False)

    def _show_help(self) -> None:
        QMessageBox.information(
            self,
            f"{APP_NAME} — Print Help",
            "Print Preview & Options:\n\n"
            "• The report table lists every loaded PDF with its Name, Page Count, "
            "Paper Count, Cost Per Paper, Cost for PDF, and a final Total row.\n"
            "• Choose any installed printer or 'Save as PDF (Built-in)'.\n"
            "• Use Grayscale or Save ink/toner to preview and print ink-friendly output.\n"
            "• Adjust Pages to Print, Sizing (Size / Poster / Multiple / Booklet), "
            "Orientation, and Page Setup with live preview updates.",
        )

    # ------------------------------------------------------------------
    # Printing & PDF Export Execution
    # ------------------------------------------------------------------
    def selected_sheet_numbers(self) -> list[int]:
        """Resolve the 1-based physical sheet list to print based on user options."""
        total = self._renderer.sheet_count
        if self.pages_current_radio.isChecked():
            base = [self.preview_canvas.current_sheet + 1]
        elif self.pages_range_radio.isChecked():
            raw = self.pages_range_edit.text().strip()
            if not raw:
                raw = f"1-{total}"
            base = parse_page_range(raw, total)
        else:
            base = list(range(1, total + 1))

        subset = str(self.subset_combo.currentData() or "all")
        reverse = self.reverse_pages_check.isChecked()
        filtered = filter_page_sequence(base, subset=subset, reverse=reverse)
        if not filtered:
            raise ValueError(
                "No pages match the selected subset (e.g. Even pages on a 1-page report)."
            )
        return filtered

    def render_to_printer(self, printer: QPrinter, sheet_numbers: list[int]) -> None:
        """Render the exact selected physical sheets onto a configured QPrinter."""
        self._sync_config_from_ui()
        self._renderer.rebuild(self._config)

        printer.setPageLayout(self._renderer.page_layout)
        printer.setFullPage(True)
        printer.setResolution(self._config.dpi)
        printer.setCopyCount(self.copies_spin.value())
        printer.setCollateCopies(self._config.collate)
        printer.setDuplex(self._config.duplex_mode)
        printer.setColorMode(
            QPrinter.ColorMode.GrayScale
            if self._config.grayscale
            else QPrinter.ColorMode.Color
        )

        painter = QPainter()
        if not painter.begin(printer):
            raise RuntimeError(
                f"Unable to start print job on '{printer.printerName() or 'PDF output'}'."
            )

        try:
            paper_rect = QRectF(printer.paperRect(QPrinter.Unit.DevicePixel))
            target_rect = QRectF(0.0, 0.0, paper_rect.width(), paper_rect.height())

            for idx, one_based_sheet in enumerate(sheet_numbers):
                if idx > 0:
                    printer.newPage()
                self._renderer.render_sheet(
                    painter,
                    one_based_sheet - 1,
                    target_rect,
                    fill_white=False,
                )
        finally:
            painter.end()

    def export_to_pdf(self, save_path: str) -> None:
        """Write the current configured preview directly to a PDF file using QPdfWriter."""
        sheet_numbers = self.selected_sheet_numbers()
        self._sync_config_from_ui()
        self._renderer.rebuild(self._config)

        writer = QPdfWriter(save_path)
        writer.setTitle(f"{APP_NAME} - Print Summary Report")
        writer.setCreator(APP_NAME)
        writer.setResolution(self._config.dpi)
        writer.setPageLayout(self._renderer.page_layout)
        writer.setPageMargins(QMarginsF(0.0, 0.0, 0.0, 0.0))

        painter = QPainter()
        if not painter.begin(writer):
            raise RuntimeError(f"Unable to write PDF file '{save_path}'.")

        try:
            target_rect = QRectF(0.0, 0.0, float(writer.width()), float(writer.height()))
            for idx, one_based_sheet in enumerate(sheet_numbers):
                if idx > 0:
                    writer.newPage()
                self._renderer.render_sheet(
                    painter,
                    one_based_sheet - 1,
                    target_rect,
                    fill_white=False,
                )
        finally:
            painter.end()

        self.last_status_message = f"Report saved to {Path(save_path).name}"

    def export_to_pdf_dialog(self) -> bool:
        """Prompt user for a PDF output path and export the configured report."""
        try:
            # Validate page selection before opening file dialog
            self.selected_sheet_numbers()
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid Page Selection", str(exc))
            return False

        default_name = f"Print_Report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Print Report as PDF",
            default_name,
            "PDF Files (*.pdf)",
        )
        if not save_path:
            return False
        if not save_path.lower().endswith(".pdf"):
            save_path += ".pdf"

        try:
            self.export_to_pdf(save_path)
        except Exception as exc:
            QMessageBox.critical(self, "Export Failed", str(exc))
            return False

        self.accept()
        return True

    def _on_print_clicked(self) -> None:
        try:
            sheet_numbers = self.selected_sheet_numbers()
        except ValueError as exc:
            QMessageBox.warning(self, "Invalid Page Selection", str(exc))
            return

        printer_id = self.printer_combo.currentData()
        if printer_id == BUILTIN_PDF_PRINTER_ID:
            self.export_to_pdf_dialog()
            return

        printer_name = str(printer_id or self.printer_combo.currentText())
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        printer.setPrinterName(printer_name)
        printer.setDocName(f"{APP_NAME} - Print Summary Report")

        try:
            self.render_to_printer(printer, sheet_numbers)
        except Exception as exc:
            QMessageBox.critical(self, "Print Failed", str(exc))
            return

        self.last_status_message = (
            f"Sent {len(sheet_numbers)} page{'s' if len(sheet_numbers) != 1 else ''} "
            f"to {printer_name}."
        )
        self.accept()
