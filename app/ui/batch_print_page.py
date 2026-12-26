"""Batch Print workspace: PDF queue, per-PDF driver settings, live PDF preview & auto-summary."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Sequence

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QDragEnterEvent, QDropEvent, QImage, QPainter, QPen
from PySide6.QtPrintSupport import QPrinterInfo
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QButtonGroup,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QSlider,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app import CURRENCY_CODE
from app.batch_print import (
    BatchPrintItem,
    BatchPrintSettings,
    PdfSheetComposer,
    calculate_batch_summary,
    execute_batch_print,
)
from app.database import PriceSettingsRepository
from app.models import (
    DEFAULT_PAGES_PER_SIDE,
    DEFAULT_PRINT_SIDE,
    DEFAULT_PRINT_TYPE,
    PAGES_PER_SIDE_OPTIONS,
    PdfDocument,
    PdfPrintOverride,
    PrintOptions,
    PrintSide,
)
from app.pdf_service import load_pdf_files, load_pdfs_from_folder
from app.report import ReportContentMode, parse_page_range
from app.ui import icons
from app.ui.calculate_page import CheckBoxHeaderView, RoundedCheckBox
from app.ui.pdf_settings_dialog import PdfOptionsDialog
from app.ui.print_dialog import (
    BUILTIN_PDF_PRINTER_ID,
    BUILTIN_PDF_PRINTER_LABEL,
    PrintJobConfig,
    ReportDocumentRenderer,
    ReportPreviewCanvas,
    TickCheckBox,
)
from app.win_print import IS_WINDOWS, open_printer_driver_settings


class PdfPreviewCanvas(QWidget):
    """Crisp live preview surface for a selected PDF sheet (with N-up & grayscale)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._image: QImage | None = None
        self._empty_text: str = "Add or select a PDF file\nto preview it here"
        self._aspect_ratio: float = 8.27 / 11.69
        self.setMinimumSize(220, 260)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    def set_preview_image(self, image: QImage | None, aspect_ratio: float | None = None) -> None:
        self._image = image
        if aspect_ratio is not None and aspect_ratio > 0.1:
            self._aspect_ratio = aspect_ratio
        elif image is not None and not image.isNull() and image.height() > 0:
            self._aspect_ratio = image.width() / image.height()
        self.update()

    def set_empty_message(self, message: str) -> None:
        self._image = None
        self._empty_text = message
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        avail = QRectF(self.rect()).adjusted(10.0, 8.0, -10.0, -8.0)

        if self._image is None or self._image.isNull():
            painter.setPen(QPen(QColor("#cbd5e1"), 1.5, Qt.PenStyle.DashLine))
            painter.setBrush(QColor("#ffffff"))
            painter.drawRoundedRect(avail, 8.0, 8.0)
            painter.setPen(QColor("#64748b"))
            painter.drawText(avail, Qt.AlignmentFlag.AlignCenter, self._empty_text)
            painter.end()
            return

        aspect = self._aspect_ratio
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

        # Subtle drop shadow
        painter.fillRect(page_rect.translated(2.5, 2.5), QColor(15, 23, 42, 26))
        painter.fillRect(page_rect, QColor("#ffffff"))
        painter.drawImage(page_rect, self._image)

        painter.setPen(QPen(QColor("#0f172a"), 1.5))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(page_rect)
        painter.end()


class FallbackPerPdfSettingsDialog(QDialog):
    """Lightweight per-PDF override dialog used when Built-in PDF writer is selected."""

    def __init__(self, item: BatchPrintItem, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"PDF Settings — {item.document.file_name}")
        self.setModal(True)
        self.setMinimumWidth(340)

        layout = QVBoxLayout(self)
        layout.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.copies_spin = QSpinBox()
        self.copies_spin.setRange(1, 99)
        self.copies_spin.setValue(item.copies)
        form.addRow("Copies:", self.copies_spin)

        self.range_edit = QLineEdit(item.page_range)
        self.range_edit.setPlaceholderText(f"All (1 - {item.document.page_count})")
        form.addRow("Page Range:", self.range_edit)

        self.orient_combo = QComboBox()
        self.orient_combo.addItem("Auto", "auto")
        self.orient_combo.addItem("Portrait", "portrait")
        self.orient_combo.addItem("Landscape", "landscape")
        idx = self.orient_combo.findData(item.orientation_mode)
        if idx >= 0:
            self.orient_combo.setCurrentIndex(idx)
        form.addRow("Orientation:", self.orient_combo)

        self.color_combo = QComboBox()
        self.color_combo.addItem("Use batch setting", None)
        self.color_combo.addItem("Color", False)
        self.color_combo.addItem("Grayscale (B&W)", True)
        c_idx = self.color_combo.findData(item.driver_is_grayscale)
        if c_idx >= 0:
            self.color_combo.setCurrentIndex(c_idx)
        form.addRow("Color Mode:", self.color_combo)

        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def apply_to(self, item: BatchPrintItem) -> None:
        raw_range = self.range_edit.text().strip()
        if raw_range:
            parse_page_range(raw_range, item.document.page_count)
        item.copies = self.copies_spin.value()
        item.page_range = raw_range
        item.orientation_mode = str(self.orient_combo.currentData() or "auto")
        item.driver_is_grayscale = self.color_combo.currentData()


class BatchPrintPage(QWidget):
    """Simplified PDFgear-style Batch Print page with per-PDF options, driver settings & live preview."""

    documents_modified = Signal(list)  # emits list[PdfDocument]
    overrides_modified = Signal(dict)  # emits dict[str, PdfPrintOverride]
    main_options_modified = Signal(object)  # emits PrintOptions

    def __init__(
        self,
        repository: PriceSettingsRepository,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._repository = repository
        self._items: list[BatchPrintItem] = []
        self._row_checkboxes: list[RoundedCheckBox] = []
        self._settings = BatchPrintSettings()
        self._print_options = PrintOptions(
            print_side=DEFAULT_PRINT_SIDE,
            pages_per_side=DEFAULT_PAGES_PER_SIDE,
            print_type=DEFAULT_PRINT_TYPE,
        )
        self._price_per_paper: float = 10.00
        self._manual_price_override: bool = False
        self._selected_row: int = -1
        self._active_composer: PdfSheetComposer | None = None
        self._active_composer_path: str = ""
        self._summary_renderer: ReportDocumentRenderer | None = None
        self._cancel_requested: bool = False
        self._syncing_controls: bool = False

        self.setAcceptDrops(True)
        self._build_ui()
        self._populate_printers()
        self._refresh_all()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 18, 24, 18)
        root.setSpacing(14)

        root.addLayout(self._build_header())

        # Main simplified 2-column layout: Left (Queue + Shared Setup) | Right (Live Preview)
        body = QHBoxLayout()
        body.setSpacing(16)

        left_col = QVBoxLayout()
        left_col.setSpacing(12)
        left_col.addWidget(self._build_queue_card(), stretch=3)
        left_col.addWidget(self._build_setup_card(), stretch=0)

        body.addLayout(left_col, stretch=58)
        body.addWidget(self._build_preview_card(), stretch=42)
        root.addLayout(body, stretch=1)

        # Clean bottom bar: progress/status + Start Batch Print
        root.addLayout(self._build_action_bar())

    def _build_header(self) -> QHBoxLayout:
        header = QHBoxLayout()
        header.setSpacing(12)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(icons.pixmap_printer("#2563eb", 32))
        icon_lbl.setFixedSize(36, 36)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header.addWidget(icon_lbl)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        title = QLabel("Batch Print")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Preview each PDF, customize printer driver settings per file, and auto-print the summary report at the end"
        )
        subtitle.setObjectName("PageSubtitle")
        text_col.addWidget(title)
        text_col.addWidget(subtitle)
        header.addLayout(text_col)
        header.addStretch()
        return header

    def _build_queue_card(self) -> QFrame:
        card = QFrame()
        card.setProperty("class", "card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        # Compact toolbar
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)

        self.add_files_btn = QPushButton(" Add PDFs")
        self.add_files_btn.setProperty("class", "primary-btn")
        self.add_files_btn.setIcon(icons.icon_plus("#ffffff", 15))
        self.add_files_btn.setIconSize(QSize(15, 15))
        self.add_files_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_files_btn.clicked.connect(self.add_pdf_files_dialog)

        self.add_folder_btn = QPushButton(" Folder")
        self.add_folder_btn.setProperty("class", "secondary-btn")
        self.add_folder_btn.setIcon(icons.icon_folder("#1e3a8a", 15))
        self.add_folder_btn.setIconSize(QSize(15, 15))
        self.add_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_folder_btn.clicked.connect(self.add_folder_dialog)

        self.remove_btn = QPushButton(" Remove")
        self.remove_btn.setProperty("class", "danger-outline-btn")
        self.remove_btn.setIcon(icons.icon_trash("#dc2626", 15))
        self.remove_btn.setIconSize(QSize(15, 15))
        self.remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_btn.setEnabled(False)
        self.remove_btn.clicked.connect(self.remove_selected_row)

        self.move_up_btn = QPushButton()
        self.move_up_btn.setProperty("class", "icon-action-btn")
        self.move_up_btn.setIcon(icons.icon_arrow_up("#334155", 14))
        self.move_up_btn.setToolTip("Move selected PDF up in print queue")
        self.move_up_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.move_up_btn.setEnabled(False)
        self.move_up_btn.clicked.connect(lambda: self.move_selected_row(-1))

        self.move_down_btn = QPushButton()
        self.move_down_btn.setProperty("class", "icon-action-btn")
        self.move_down_btn.setIcon(icons.icon_arrow_down("#334155", 14))
        self.move_down_btn.setToolTip("Move selected PDF down in print queue")
        self.move_down_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.move_down_btn.setEnabled(False)
        self.move_down_btn.clicked.connect(lambda: self.move_selected_row(1))

        self.queue_stats_label = QLabel("0 PDFs • 0 sheets")
        self.queue_stats_label.setStyleSheet(
            "color: #334155; font-weight: 600; font-size: 12.5px;"
        )

        toolbar.addWidget(self.add_files_btn)
        toolbar.addWidget(self.add_folder_btn)
        toolbar.addWidget(self.remove_btn)
        toolbar.addWidget(self.move_up_btn)
        toolbar.addWidget(self.move_down_btn)
        toolbar.addStretch()
        toolbar.addWidget(self.queue_stats_label)
        layout.addLayout(toolbar)

        # Simplified Queue Table: [Include] | # | PDF File | Pages | Copies | Settings
        self.queue_table = QTableWidget(0, 6)
        self.queue_table.setHorizontalHeaderLabels(
            ["", "#", "PDF File", "Pages", "Copies", "Settings"]
        )
        self.header_view = CheckBoxHeaderView(self.queue_table)
        self.header_view.toggle_all_requested.connect(self._toggle_all_included)
        self.queue_table.setHorizontalHeader(self.header_view)

        self.queue_table.verticalHeader().setVisible(False)
        self.queue_table.setAlternatingRowColors(True)
        self.queue_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.queue_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.queue_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.queue_table.setShowGrid(False)
        self.queue_table.setIconSize(QSize(19, 19))
        self.queue_table.setMinimumHeight(210)
        self.queue_table.currentCellChanged.connect(self._on_table_selection_changed)

        hdr = self.queue_table.horizontalHeader()
        hdr.setMinimumHeight(36)
        hdr.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)

        self.queue_table.setColumnWidth(0, 38)
        self.queue_table.setColumnWidth(1, 34)
        self.queue_table.setColumnWidth(3, 52)
        self.queue_table.setColumnWidth(4, 76)
        self.queue_table.setColumnWidth(5, 174)

        layout.addWidget(self.queue_table, stretch=1)

        hint = QLabel(
            "Click a PDF to preview it. Use the gear icon for per-PDF options or 'Driver...' for printer driver settings."
        )
        hint.setStyleSheet("color: #64748b; font-size: 11.5px;")
        layout.addWidget(hint)

        return card

    def _build_setup_card(self) -> QFrame:
        card = QFrame()
        card.setProperty("class", "card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(10)

        # Row 1: Printer + Global Driver Settings
        row1 = QHBoxLayout()
        row1.setSpacing(8)
        p_lbl = QLabel("Printer:")
        p_lbl.setProperty("class", "field-label")

        self.printer_combo = QComboBox()
        self.printer_combo.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed
        )
        self.printer_combo.currentIndexChanged.connect(self._on_printer_changed)

        self.global_driver_btn = QPushButton(" Driver Properties...")
        self.global_driver_btn.setProperty("class", "secondary-btn")
        self.global_driver_btn.setIcon(icons.icon_sliders("#1e293b", 14))
        self.global_driver_btn.setIconSize(QSize(14, 14))
        self.global_driver_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.global_driver_btn.setToolTip(
            "Open native Windows printer driver preferences for all default files in this batch"
        )
        self.global_driver_btn.clicked.connect(self._open_global_driver_settings)

        row1.addWidget(p_lbl)
        row1.addWidget(self.printer_combo, stretch=1)
        row1.addWidget(self.global_driver_btn)
        layout.addLayout(row1)

        # Row 2: Print Side + Pages per Side + Print Type (spacious, zero text clipping)
        row2 = QHBoxLayout()
        row2.setSpacing(10)

        side_lbl = QLabel("Side:")
        side_lbl.setProperty("class", "field-label")
        self.print_side_combo = QComboBox()
        for side in PrintSide:
            self.print_side_combo.addItem(side.display_label, side.value)
        self.print_side_combo.currentIndexChanged.connect(self._on_shared_setting_changed)

        pps_lbl = QLabel("Pages/Side:")
        pps_lbl.setProperty("class", "field-label")
        self.pages_per_side_combo = QComboBox()
        for count in PAGES_PER_SIDE_OPTIONS:
            self.pages_per_side_combo.addItem(str(count), count)
        self.pages_per_side_combo.setFixedWidth(68)
        self.pages_per_side_combo.currentIndexChanged.connect(
            self._on_shared_setting_changed
        )

        type_lbl = QLabel("Type:")
        type_lbl.setProperty("class", "field-label")
        self.print_type_combo = QComboBox()
        self.print_type_combo.setIconSize(QSize(15, 15))
        self._populate_print_type_combo(preferred=DEFAULT_PRINT_TYPE)
        self.print_type_combo.currentIndexChanged.connect(
            self._on_shared_setting_changed
        )

        row2.addWidget(side_lbl)
        row2.addWidget(self.print_side_combo, stretch=5)
        row2.addWidget(pps_lbl)
        row2.addWidget(self.pages_per_side_combo)
        row2.addWidget(type_lbl)
        row2.addWidget(self.print_type_combo, stretch=5)
        layout.addLayout(row2)

        # Row 3: Scale + Grayscale + Auto-print summary report toggle + cost pill
        row3 = QHBoxLayout()
        row3.setSpacing(10)

        scale_lbl = QLabel("Scale:")
        scale_lbl.setProperty("class", "field-label")
        self.scaling_combo = QComboBox()
        self.scaling_combo.addItem("Shrink to Fit", "shrink")
        self.scaling_combo.addItem("Fit to Page", "fit")
        self.scaling_combo.addItem("Actual Size", "actual")
        self.scaling_combo.setFixedWidth(114)
        self.scaling_combo.currentIndexChanged.connect(self._on_shared_setting_changed)

        self.grayscale_check = TickCheckBox("Grayscale (B&&W)")
        self.grayscale_check.setCursor(Qt.CursorShape.PointingHandCursor)
        self.grayscale_check.toggled.connect(self._on_shared_setting_changed)

        self.auto_summary_check = TickCheckBox("Auto-print end summary")
        self.auto_summary_check.setChecked(True)
        self.auto_summary_check.setToolTip(
            "Automatically print the calculation summary report table at the end of the batch"
        )
        self.auto_summary_check.setCursor(Qt.CursorShape.PointingHandCursor)
        self.auto_summary_check.toggled.connect(self._update_status_summary)

        self.cost_pill = QLabel(f"{CURRENCY_CODE} 0.00")
        self.cost_pill.setStyleSheet(
            "background-color: #dcfce7; color: #15803d; border: 1px solid #86efac; "
            "border-radius: 6px; padding: 3px 9px; font-weight: 700; font-size: 12.5px;"
        )

        row3.addWidget(scale_lbl)
        row3.addWidget(self.scaling_combo)
        row3.addWidget(self.grayscale_check)
        row3.addWidget(self.auto_summary_check)
        row3.addStretch()
        row3.addWidget(self.cost_pill)
        layout.addLayout(row3)

        return card

    def _build_preview_card(self) -> QFrame:
        card = QFrame()
        card.setProperty("class", "card")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        # Clean segmented toggle: Selected PDF | End Summary Page
        tab_row = QHBoxLayout()
        tab_row.setSpacing(6)

        self.preview_pdf_tab = QPushButton("Selected PDF")
        self.preview_pdf_tab.setCheckable(True)
        self.preview_pdf_tab.setChecked(True)
        self.preview_pdf_tab.setCursor(Qt.CursorShape.PointingHandCursor)

        self.preview_summary_tab = QPushButton("End Summary Page")
        self.preview_summary_tab.setCheckable(True)
        self.preview_summary_tab.setCursor(Qt.CursorShape.PointingHandCursor)

        tab_style = """
            QPushButton {
                background-color: #f8fafc;
                color: #334155;
                border: 1px solid #cbd5e1;
                border-radius: 7px;
                padding: 6px 12px;
                font-size: 12.5px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #eff6ff;
                border-color: #93c5fd;
            }
            QPushButton:checked {
                background-color: #2563eb;
                color: #ffffff;
                border-color: #2563eb;
            }
        """
        self.preview_pdf_tab.setStyleSheet(tab_style)
        self.preview_summary_tab.setStyleSheet(tab_style)

        self.preview_tab_group = QButtonGroup(self)
        self.preview_tab_group.setExclusive(True)
        self.preview_tab_group.addButton(self.preview_pdf_tab, 0)
        self.preview_tab_group.addButton(self.preview_summary_tab, 1)
        self.preview_tab_group.idClicked.connect(self._on_preview_tab_changed)

        tab_row.addWidget(self.preview_pdf_tab, stretch=1)
        tab_row.addWidget(self.preview_summary_tab, stretch=1)
        layout.addLayout(tab_row)

        # Stacked preview views
        self.preview_stack = QStackedWidget()
        self.preview_stack.addWidget(self._build_pdf_preview_pane())
        self.preview_stack.addWidget(self._build_summary_preview_pane())
        layout.addWidget(self.preview_stack, stretch=1)

        return card

    def _build_pdf_preview_pane(self) -> QWidget:
        pane = QWidget()
        layout = QVBoxLayout(pane)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        # Selected PDF title + dimensions
        self.preview_title_label = QLabel("No PDF selected")
        self.preview_title_label.setStyleSheet(
            "color: #0f172a; font-weight: 700; font-size: 13px;"
        )
        self.preview_meta_label = QLabel("")
        self.preview_meta_label.setStyleSheet("color: #64748b; font-size: 11.5px;")
        layout.addWidget(self.preview_title_label)
        layout.addWidget(self.preview_meta_label)

        # Quick per-PDF Page Range & Orientation controls
        quick_row = QHBoxLayout()
        quick_row.setSpacing(8)

        range_lbl = QLabel("Pages:")
        range_lbl.setProperty("class", "field-label")
        self.item_range_edit = QLineEdit()
        self.item_range_edit.setPlaceholderText("All (e.g. 1-5)")
        self.item_range_edit.setEnabled(False)
        self.item_range_edit.editingFinished.connect(self._on_item_range_edited)

        orient_lbl = QLabel("Orient:")
        orient_lbl.setProperty("class", "field-label")
        self.item_orient_combo = QComboBox()
        self.item_orient_combo.addItem("Auto", "auto")
        self.item_orient_combo.addItem("Portrait", "portrait")
        self.item_orient_combo.addItem("Landscape", "landscape")
        self.item_orient_combo.setEnabled(False)
        self.item_orient_combo.currentIndexChanged.connect(self._on_item_orient_changed)

        quick_row.addWidget(range_lbl)
        quick_row.addWidget(self.item_range_edit, stretch=1)
        quick_row.addWidget(orient_lbl)
        quick_row.addWidget(self.item_orient_combo)
        layout.addLayout(quick_row)

        # Live PDF Canvas
        self.pdf_canvas = PdfPreviewCanvas()
        layout.addWidget(self.pdf_canvas, stretch=1)

        # Page navigation: < [slider] >
        nav = QHBoxLayout()
        nav.setSpacing(8)

        nav_btn_style = (
            "QPushButton { background: #ffffff; color: #1e293b; border: 1px solid #cbd5e1; "
            "border-radius: 6px; padding: 0px; font-weight: 700; font-size: 13px; }"
            "QPushButton:hover { background: #eff6ff; border-color: #93c5fd; }"
            "QPushButton:disabled { color: #94a3b8; background: #f8fafc; }"
        )

        self.pdf_prev_btn = QPushButton("<")
        self.pdf_prev_btn.setStyleSheet(nav_btn_style)
        self.pdf_prev_btn.setFixedSize(32, 28)
        self.pdf_prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pdf_prev_btn.clicked.connect(self._pdf_prev_page)

        self.pdf_page_slider = QSlider(Qt.Orientation.Horizontal)
        self.pdf_page_slider.setMinimum(1)
        self.pdf_page_slider.setMaximum(1)
        self.pdf_page_slider.setEnabled(False)
        self.pdf_page_slider.valueChanged.connect(self._on_pdf_slider_changed)

        self.pdf_next_btn = QPushButton(">")
        self.pdf_next_btn.setStyleSheet(nav_btn_style)
        self.pdf_next_btn.setFixedSize(32, 28)
        self.pdf_next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pdf_next_btn.clicked.connect(self._pdf_next_page)

        nav.addWidget(self.pdf_prev_btn)
        nav.addWidget(self.pdf_page_slider, stretch=1)
        nav.addWidget(self.pdf_next_btn)
        layout.addLayout(nav)

        self.pdf_page_label = QLabel("Page 0 of 0")
        self.pdf_page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.pdf_page_label.setStyleSheet("color: #475569; font-size: 12px;")
        layout.addWidget(self.pdf_page_label)

        return pane

    def _build_summary_preview_pane(self) -> QWidget:
        pane = QWidget()
        layout = QVBoxLayout(pane)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.summary_preview_note = QLabel(
            "Automatically printed at the end of the batch with per-PDF costs and total."
        )
        self.summary_preview_note.setStyleSheet("color: #64748b; font-size: 11.5px;")
        self.summary_preview_note.setWordWrap(True)
        layout.addWidget(self.summary_preview_note)

        # Placeholder until summary renderer is created
        self.summary_canvas_holder = QVBoxLayout()
        self.summary_canvas_holder.setContentsMargins(0, 0, 0, 0)
        self.summary_empty_label = QLabel("Add PDFs to preview the end summary page.")
        self.summary_empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.summary_empty_label.setStyleSheet(
            "color: #64748b; background: #ffffff; border: 1.5px dashed #cbd5e1; border-radius: 8px;"
        )
        self.summary_canvas_holder.addWidget(self.summary_empty_label)
        self._summary_canvas: ReportPreviewCanvas | None = None
        layout.addLayout(self.summary_canvas_holder, stretch=1)

        nav = QHBoxLayout()
        nav.setSpacing(8)
        sum_nav_style = (
            "QPushButton { background: #ffffff; color: #1e293b; border: 1px solid #cbd5e1; "
            "border-radius: 6px; padding: 0px; font-weight: 700; font-size: 13px; }"
            "QPushButton:hover { background: #eff6ff; border-color: #93c5fd; }"
            "QPushButton:disabled { color: #94a3b8; background: #f8fafc; }"
        )
        self.sum_prev_btn = QPushButton("<")
        self.sum_prev_btn.setStyleSheet(sum_nav_style)
        self.sum_prev_btn.setFixedSize(32, 28)
        self.sum_prev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sum_prev_btn.clicked.connect(self._sum_prev_page)

        self.sum_slider = QSlider(Qt.Orientation.Horizontal)
        self.sum_slider.setMinimum(1)
        self.sum_slider.setMaximum(1)
        self.sum_slider.setEnabled(False)
        self.sum_slider.valueChanged.connect(self._on_sum_slider_changed)

        self.sum_next_btn = QPushButton(">")
        self.sum_next_btn.setStyleSheet(sum_nav_style)
        self.sum_next_btn.setFixedSize(32, 28)
        self.sum_next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sum_next_btn.clicked.connect(self._sum_next_page)

        nav.addWidget(self.sum_prev_btn)
        nav.addWidget(self.sum_slider, stretch=1)
        nav.addWidget(self.sum_next_btn)
        layout.addLayout(nav)

        self.sum_page_label = QLabel("Summary Page 1 of 1")
        self.sum_page_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.sum_page_label.setStyleSheet("color: #475569; font-size: 12px;")
        layout.addWidget(self.sum_page_label)

        return pane

    def _build_action_bar(self) -> QHBoxLayout:
        bar = QHBoxLayout()
        bar.setSpacing(12)

        status_col = QVBoxLayout()
        status_col.setSpacing(4)
        self.status_label = QLabel("Add PDF files to start a batch print job.")
        self.status_label.setStyleSheet("color: #334155; font-size: 12.5px; font-weight: 500;")
        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedHeight(8)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setVisible(False)
        self.progress_bar.setStyleSheet(
            "QProgressBar { background: #e2e8f0; border: none; border-radius: 4px; }"
            "QProgressBar::chunk { background: #2563eb; border-radius: 4px; }"
        )
        status_col.addWidget(self.status_label)
        status_col.addWidget(self.progress_bar)

        self.cancel_batch_btn = QPushButton("Cancel")
        self.cancel_batch_btn.setProperty("class", "danger-outline-btn")
        self.cancel_batch_btn.setVisible(False)
        self.cancel_batch_btn.clicked.connect(self._request_cancel)

        self.start_batch_btn = QPushButton(" Start Batch Print")
        self.start_batch_btn.setProperty("class", "primary-btn")
        self.start_batch_btn.setIcon(icons.icon_printer("#ffffff", 16))
        self.start_batch_btn.setIconSize(QSize(16, 16))
        self.start_batch_btn.setMinimumHeight(38)
        self.start_batch_btn.setMinimumWidth(180)
        self.start_batch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.start_batch_btn.clicked.connect(self.start_batch_print)

        bar.addLayout(status_col, stretch=1)
        bar.addWidget(self.cancel_batch_btn)
        bar.addWidget(self.start_batch_btn)
        return bar

    # ------------------------------------------------------------------
    # Synchronization with CalculatePage & Price Settings
    # ------------------------------------------------------------------
    def _populate_print_type_combo(self, preferred: str | None = None) -> None:
        previous = self.print_type_combo.currentData() if hasattr(self, "print_type_combo") else None
        target = preferred if preferred is not None else previous
        self.print_type_combo.blockSignals(True)
        self.print_type_combo.clear()
        for pt_name in self._repository.get_print_types():
            self.print_type_combo.addItem(
                icons.icon_print_type(pt_name, 15),
                pt_name,
                pt_name,
            )
        idx = self.print_type_combo.findData(target) if target else -1
        if idx < 0:
            idx = self.print_type_combo.findData(DEFAULT_PRINT_TYPE)
        if idx < 0 and self.print_type_combo.count() > 0:
            idx = 0
        if idx >= 0:
            self.print_type_combo.setCurrentIndex(idx)
        self.print_type_combo.blockSignals(False)

    def sync_from_calculate(
        self,
        documents: Sequence[PdfDocument],
        options: PrintOptions,
        price_per_paper: float,
        manual_price_override: bool,
        overrides: dict[str, PdfPrintOverride] | None = None,
    ) -> None:
        """Sync loaded PDFs, print options, and per-PDF overrides from CalculatePage."""
        self._print_options = options
        self._price_per_paper = price_per_paper
        self._manual_price_override = manual_price_override
        override_map = overrides or {}

        existing_by_path = {
            os_key(item.document.file_path): item for item in self._items
        }
        updated_items: list[BatchPrintItem] = []
        for doc in documents:
            key = os_key(doc.file_path)
            ov = override_map.get(doc.file_path)
            if key in existing_by_path:
                existing = existing_by_path[key]
                existing.document = doc
                existing.print_override = ov
                updated_items.append(existing)
            else:
                updated_items.append(BatchPrintItem(document=doc, print_override=ov))

        self._items = updated_items

        self._syncing_controls = True
        self._populate_print_type_combo(preferred=options.print_type)
        side_idx = self.print_side_combo.findData(options.print_side.value)
        if side_idx >= 0:
            self.print_side_combo.setCurrentIndex(side_idx)
        pps_idx = self.pages_per_side_combo.findData(options.pages_per_side)
        if pps_idx >= 0:
            self.pages_per_side_combo.setCurrentIndex(pps_idx)
        type_idx = self.print_type_combo.findData(options.print_type)
        if type_idx >= 0:
            self.print_type_combo.setCurrentIndex(type_idx)
        self._syncing_controls = False

        if self._items:
            if self._selected_row < 0 or self._selected_row >= len(self._items):
                self._selected_row = 0
        else:
            self._selected_row = -1

        self._refresh_all()

    def open_item_print_options_dialog(self, row: int) -> None:
        """Open per-PDF Print Side / Pages per Side / Print Type / Price settings modal."""
        if row < 0 or row >= len(self._items):
            return
        item = self._items[row]
        dlg = PdfOptionsDialog(
            document=item.document,
            repository=self._repository,
            default_options=self._print_options,
            default_price=self._price_per_paper,
            current_override=item.print_override,
            copies=item.copies,
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            item.print_override = dlg.build_override()
            self._selected_row = row
            self._refresh_all()
            self._emit_overrides_modified()

    def set_item_print_override(
        self, row: int, override: PdfPrintOverride | None
    ) -> None:
        """Programmatically set or clear a per-PDF print override for a queue row."""
        if 0 <= row < len(self._items):
            self._items[row].print_override = override
            self._refresh_all()
            self._emit_overrides_modified()

    def _emit_overrides_modified(self) -> None:
        overrides = {
            item.document.file_path: item.print_override
            for item in self._items
            if item.print_override is not None
        }
        self.overrides_modified.emit(overrides)

    @property
    def items(self) -> list[BatchPrintItem]:
        return self._items

    # ------------------------------------------------------------------
    # Adding, Removing, Reordering & Drag-and-Drop
    # ------------------------------------------------------------------
    def add_pdf_files_dialog(self) -> None:
        file_paths, _ = QFileDialog.getOpenFileNames(
            self, "Select PDF Files for Batch Print", "", "PDF Files (*.pdf)"
        )
        if file_paths:
            self.add_pdf_paths(file_paths)

    def add_folder_dialog(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self, "Select Folder Containing PDF Files", ""
        )
        if folder:
            self.add_folder_path(folder)

    def add_pdf_paths(self, file_paths: list[str]) -> None:
        existing = [item.document.file_path for item in self._items]
        result = load_pdf_files(file_paths, existing_paths=existing)
        self._apply_load_result(result)

    def add_folder_path(self, folder_path: str) -> None:
        existing = [item.document.file_path for item in self._items]
        try:
            result = load_pdfs_from_folder(folder_path, existing_paths=existing, recursive=True)
        except OSError as exc:
            QMessageBox.warning(self, "Folder Error", f"Unable to scan folder:\n{exc}")
            return
        if not result.documents and not result.errors and result.skipped_duplicates == 0:
            QMessageBox.information(
                self, "No PDFs Found", "No PDF files were found in the selected folder."
            )
            return
        self._apply_load_result(result)

    def _apply_load_result(self, result) -> None:
        if result.documents:
            was_empty = len(self._items) == 0
            for doc in result.documents:
                self._items.append(BatchPrintItem(document=doc))
            if was_empty:
                self._selected_row = 0
            self._refresh_all()
            self.documents_modified.emit([item.document for item in self._items])

        if result.errors:
            preview = "\n".join(f"• {name}: {reason}" for name, reason in result.errors[:8])
            QMessageBox.warning(
                self,
                "Some Files Could Not Be Loaded",
                f"The following files could not be read:\n\n{preview}",
            )

    def remove_selected_row(self) -> None:
        row = self._selected_row
        if row < 0 or row >= len(self._items):
            return
        self._items.pop(row)
        if not self._items:
            self._selected_row = -1
        else:
            self._selected_row = min(row, len(self._items) - 1)
        self._refresh_all()
        self.documents_modified.emit([item.document for item in self._items])

    def move_selected_row(self, delta: int) -> None:
        row = self._selected_row
        target = row + delta
        if row < 0 or target < 0 or target >= len(self._items):
            return
        self._items[row], self._items[target] = self._items[target], self._items[row]
        self._selected_row = target
        self._refresh_all()
        self.documents_modified.emit([item.document for item in self._items])

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.isLocalFile():
                    path = Path(url.toLocalFile())
                    if path.is_dir() or path.suffix.lower() == ".pdf":
                        event.acceptProposedAction()
                        return
        event.ignore()

    def dropEvent(self, event: QDropEvent) -> None:
        file_paths: list[str] = []
        folder_paths: list[str] = []
        for url in event.mimeData().urls():
            if not url.isLocalFile():
                continue
            path = Path(url.toLocalFile())
            if path.is_dir():
                folder_paths.append(str(path))
            elif path.is_file() and path.suffix.lower() == ".pdf":
                file_paths.append(str(path))
        if file_paths:
            self.add_pdf_paths(file_paths)
        for folder in folder_paths:
            self.add_folder_path(folder)
        event.acceptProposedAction()

    # ------------------------------------------------------------------
    # Printer Discovery & Per-PDF Native Driver Settings
    # ------------------------------------------------------------------
    def _populate_printers(self) -> None:
        self.printer_combo.blockSignals(True)
        self.printer_combo.clear()

        available = list(QPrinterInfo.availablePrinters())
        default_name = QPrinterInfo.defaultPrinterName()
        selected_idx = -1
        pdf_idx = -1

        for info in available:
            name = info.printerName()
            if not name:
                continue
            self.printer_combo.addItem(name, name)
            idx = self.printer_combo.count() - 1
            if name == default_name:
                selected_idx = idx
            if "print to pdf" in name.lower():
                pdf_idx = idx

        self.printer_combo.addItem(BUILTIN_PDF_PRINTER_LABEL, BUILTIN_PDF_PRINTER_ID)
        if selected_idx >= 0:
            self.printer_combo.setCurrentIndex(selected_idx)
        elif pdf_idx >= 0:
            self.printer_combo.setCurrentIndex(pdf_idx)
        else:
            self.printer_combo.setCurrentIndex(0)

        self.printer_combo.blockSignals(False)
        self._on_printer_changed()

    def _current_printer_id(self) -> str:
        return str(self.printer_combo.currentData() or BUILTIN_PDF_PRINTER_ID)

    def _on_printer_changed(self) -> None:
        printer_id = self._current_printer_id()
        self._settings.printer_name = printer_id
        is_builtin = printer_id == BUILTIN_PDF_PRINTER_ID
        self.start_batch_btn.setText(
            " Save Batch PDF" if is_builtin else " Start Batch Print"
        )
        self.global_driver_btn.setEnabled(not is_builtin and IS_WINDOWS)
        self._update_global_driver_button_label()
        self._rebuild_queue_table()

    def _update_global_driver_button_label(self) -> None:
        printer_id = self._current_printer_id()
        if self._settings.has_global_driver_for(printer_id):
            self.global_driver_btn.setText(
                f" Driver: {self._settings.global_driver_summary}"
            )
        else:
            self.global_driver_btn.setText(" Driver Properties...")

    def _open_global_driver_settings(self) -> None:
        printer_id = self._current_printer_id()
        if printer_id == BUILTIN_PDF_PRINTER_ID:
            return
        initial = (
            self._settings.global_devmode
            if self._settings.has_global_driver_for(printer_id)
            else None
        )
        try:
            res = open_printer_driver_settings(
                printer_id,
                parent_hwnd=int(self.winId()),
                initial_devmode=initial,
            )
        except Exception as exc:
            QMessageBox.warning(
                self,
                "Printer Driver Settings",
                f"Unable to open driver settings for '{printer_id}':\n{exc}",
            )
            return

        if res is None:
            return

        self._settings.global_devmode = res.devmode_bytes
        self._settings.global_driver_printer_name = printer_id
        self._settings.global_driver_summary = res.summary
        self._settings.global_driver_is_duplex = res.is_duplex
        if res.is_grayscale is not None:
            self.grayscale_check.setChecked(res.is_grayscale)
        self._update_global_driver_button_label()

    def open_item_driver_settings(self, row: int) -> None:
        """Open native Windows printer driver preferences (or fallback dialog) for one PDF."""
        if row < 0 or row >= len(self._items):
            return
        item = self._items[row]
        printer_id = self._current_printer_id()

        if printer_id == BUILTIN_PDF_PRINTER_ID or not IS_WINDOWS:
            dlg = FallbackPerPdfSettingsDialog(item, self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                try:
                    dlg.apply_to(item)
                except ValueError as exc:
                    QMessageBox.warning(self, "Invalid Page Range", str(exc))
                    return
                self._refresh_all()
            return

        initial = (
            item.driver_devmode if item.has_driver_override_for(printer_id) else None
        )
        try:
            res = open_printer_driver_settings(
                printer_id,
                parent_hwnd=int(self.winId()),
                initial_devmode=initial,
            )
        except Exception as exc:
            QMessageBox.warning(
                self,
                "Printer Driver Settings",
                f"Unable to open printer driver settings for '{printer_id}':\n{exc}",
            )
            return

        if res is None:
            return

        item.driver_devmode = res.devmode_bytes
        item.driver_printer_name = printer_id
        item.driver_summary = res.summary
        item.driver_is_duplex = res.is_duplex
        item.driver_is_grayscale = res.is_grayscale
        if res.orientation is not None:
            item.orientation_mode = res.orientation
        if res.copies is not None and res.copies > 0:
            item.copies = min(99, res.copies)

        self._selected_row = row
        self._refresh_all()

    def _reset_item_driver_settings(self, row: int) -> None:
        if 0 <= row < len(self._items):
            self._items[row].clear_driver_override()
            self._refresh_all()

    # ------------------------------------------------------------------
    # Queue Table & Live Preview Rendering
    # ------------------------------------------------------------------
    def _rebuild_queue_table(self) -> None:
        self.queue_table.blockSignals(True)
        self.queue_table.setRowCount(0)
        self._row_checkboxes.clear()

        printer_id = self._current_printer_id()
        pdf_icon = icons.icon_pdf_badge(19)

        for row_idx, item in enumerate(self._items):
            self.queue_table.insertRow(row_idx)
            self.queue_table.setRowHeight(row_idx, 42)

            # Col 0: Include checkbox
            cb = RoundedCheckBox()
            cb.setChecked(item.included)
            cb.stateChanged.connect(
                lambda state, r=row_idx: self._on_item_included_toggled(r, state)
            )
            cb_wrap = QWidget()
            cb_lay = QHBoxLayout(cb_wrap)
            cb_lay.setContentsMargins(0, 0, 0, 0)
            cb_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cb_lay.addWidget(cb)
            self.queue_table.setCellWidget(row_idx, 0, cb_wrap)
            self._row_checkboxes.append(cb)

            # Col 1: Order #
            num_item = QTableWidgetItem(str(row_idx + 1))
            num_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.queue_table.setItem(row_idx, 1, num_item)

            # Col 2: PDF Name
            name_text = item.document.file_name
            if item.page_range.strip():
                name_text += f"  [p.{item.page_range.strip()}]"
            name_item = QTableWidgetItem(pdf_icon, name_text)
            name_item.setToolTip(item.document.file_path)
            self.queue_table.setItem(row_idx, 2, name_item)

            # Col 3: Page Count
            pages_item = QTableWidgetItem(str(item.document.page_count))
            pages_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.queue_table.setItem(row_idx, 3, pages_item)

            # Col 4: Copies spinbox
            copies_spin = QSpinBox()
            copies_spin.setRange(1, 99)
            copies_spin.setValue(item.copies)
            copies_spin.setFixedSize(64, 28)
            copies_spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
            copies_spin.setStyleSheet(
                "QSpinBox { padding: 1px 4px; min-height: 20px; border-radius: 6px; font-size: 12.5px; }"
            )
            copies_spin.valueChanged.connect(
                lambda val, r=row_idx: self._on_item_copies_changed(r, val)
            )
            c_wrap = QWidget()
            c_lay = QHBoxLayout(c_wrap)
            c_lay.setContentsMargins(2, 0, 2, 0)
            c_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
            c_lay.addWidget(copies_spin)
            self.queue_table.setCellWidget(row_idx, 4, c_wrap)

            # Col 5: Per-PDF Print Settings gear icon + Printer Driver button
            has_opt_override = item.print_override is not None
            has_custom_driver = item.has_driver_override_for(printer_id)
            action_wrap = QWidget()
            action_lay = QHBoxLayout(action_wrap)
            action_lay.setContentsMargins(4, 0, 4, 0)
            action_lay.setSpacing(5)
            action_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

            gear_btn = QPushButton()
            gear_btn.setFixedSize(28, 28)
            gear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            if has_opt_override and item.print_override is not None:
                gear_btn.setIcon(icons.icon_gear("#2563eb", 14))
                gear_btn.setStyleSheet(
                    "QPushButton { background: #eff6ff; border: 1.5px solid #2563eb; "
                    "border-radius: 6px; padding: 0px; }"
                    "QPushButton:hover { background: #dbeafe; }"
                )
                gear_btn.setToolTip(
                    f"Custom PDF Options: {item.print_override.short_summary} "
                    f"({CURRENCY_CODE} {item.print_override.price_per_paper:,.2f}/paper)\n"
                    "Click to edit or reset."
                )
            else:
                gear_btn.setIcon(icons.icon_gear("#475569", 14))
                gear_btn.setProperty("class", "icon-action-btn")
                gear_btn.setToolTip(
                    "Customize Print Side, Pages/Side, Print Type & Price for this PDF"
                )
            gear_btn.clicked.connect(
                lambda _checked=False, r=row_idx: self.open_item_print_options_dialog(r)
            )
            action_lay.addWidget(gear_btn)

            driver_btn = QPushButton(
                f" {item.driver_summary[:11]}" if has_custom_driver else " Driver..."
            )
            driver_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            driver_btn.setIcon(
                icons.icon_sliders("#1d4ed8" if has_custom_driver else "#334155", 13)
            )
            driver_btn.setIconSize(QSize(13, 13))
            driver_btn.setFixedHeight(28)
            if has_custom_driver:
                driver_btn.setStyleSheet(
                    "QPushButton { background: #eff6ff; color: #1d4ed8; border: 1px solid #93c5fd; "
                    "border-radius: 6px; padding: 2px 7px; font-size: 11.5px; font-weight: 600; }"
                    "QPushButton:hover { background: #dbeafe; }"
                )
                driver_btn.setToolTip(
                    f"Custom printer driver settings: {item.driver_summary}\nClick to modify."
                )
            else:
                driver_btn.setStyleSheet(
                    "QPushButton { background: #ffffff; color: #334155; border: 1px solid #cbd5e1; "
                    "border-radius: 6px; padding: 2px 7px; font-size: 11.5px; font-weight: 500; }"
                    "QPushButton:hover { background: #f8fafc; border-color: #94a3b8; }"
                )
                driver_btn.setToolTip("Open printer-specific driver settings for this PDF")
            driver_btn.clicked.connect(
                lambda _checked=False, r=row_idx: self.open_item_driver_settings(r)
            )
            action_lay.addWidget(driver_btn)

            if has_custom_driver:
                reset_btn = QPushButton()
                reset_btn.setProperty("class", "icon-reset-btn")
                reset_btn.setIcon(icons.icon_close("#dc2626", 12))
                reset_btn.setToolTip("Reset this PDF back to default printer driver settings")
                reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                reset_btn.clicked.connect(
                    lambda _checked=False, r=row_idx: self._reset_item_driver_settings(r)
                )
                action_lay.addWidget(reset_btn)

            self.queue_table.setCellWidget(row_idx, 5, action_wrap)

        if 0 <= self._selected_row < len(self._items):
            self.queue_table.selectRow(self._selected_row)
        self.queue_table.blockSignals(False)

        self._sync_toolbar_state()

    def _sync_toolbar_state(self) -> None:
        total = len(self._items)
        checked = sum(1 for item in self._items if item.included)
        self.header_view.set_header_checkbox_state(total > 0 and checked == total, total > 0)

        has_sel = 0 <= self._selected_row < total
        self.remove_btn.setEnabled(has_sel)
        self.move_up_btn.setEnabled(has_sel and self._selected_row > 0)
        self.move_down_btn.setEnabled(has_sel and self._selected_row < total - 1)
        self.start_batch_btn.setEnabled(checked > 0)

    def _toggle_all_included(self, checked: bool) -> None:
        for item in self._items:
            item.included = checked
        for cb in self._row_checkboxes:
            cb.blockSignals(True)
            cb.setChecked(checked)
            cb.blockSignals(False)
        self._sync_toolbar_state()
        self._update_status_summary()
        self._refresh_summary_preview()

    def _on_item_included_toggled(self, row: int, state: int) -> None:
        if 0 <= row < len(self._items):
            self._items[row].included = state == Qt.CheckState.Checked.value
            self._sync_toolbar_state()
            self._update_status_summary()
            self._refresh_summary_preview()

    def _on_item_copies_changed(self, row: int, copies: int) -> None:
        if 0 <= row < len(self._items):
            self._items[row].copies = copies
            self._update_status_summary()
            self._refresh_summary_preview()

    def _on_table_selection_changed(self, row: int, _col: int, _prev_r: int, _prev_c: int) -> None:
        self._selected_row = row
        self._sync_toolbar_state()
        self._load_selected_pdf_preview(reset_page=True)

    def _on_shared_setting_changed(self) -> None:
        if self._syncing_controls:
            return
        self._settings.print_side = PrintSide(self.print_side_combo.currentData())
        self._settings.pages_per_side = int(self.pages_per_side_combo.currentData() or 1)
        self._settings.scaling_mode = str(self.scaling_combo.currentData() or "shrink")
        self._settings.grayscale = self.grayscale_check.isChecked()
        selected_type = str(self.print_type_combo.currentData() or DEFAULT_PRINT_TYPE)
        self._print_options = PrintOptions(
            print_side=self._settings.print_side,
            pages_per_side=self._settings.pages_per_side,
            print_type=selected_type,
        )
        self._price_per_paper = self._repository.get_price(
            self._print_options.print_side, self._print_options.print_type
        )
        self._manual_price_override = False
        self._update_status_summary()
        self._load_selected_pdf_preview(reset_page=False)
        self._refresh_summary_preview()
        self.main_options_modified.emit(self._print_options)

    def _on_item_range_edited(self) -> None:
        if self._selected_row < 0 or self._selected_row >= len(self._items):
            return
        item = self._items[self._selected_row]
        raw = self.item_range_edit.text().strip()
        if raw:
            try:
                parse_page_range(raw, item.document.page_count)
            except ValueError as exc:
                QMessageBox.warning(self, "Invalid Page Range", str(exc))
                self.item_range_edit.setText(item.page_range)
                return
        item.page_range = raw
        self._rebuild_queue_table()
        self._update_status_summary()
        self._load_selected_pdf_preview(reset_page=True)
        self._refresh_summary_preview()

    def _on_item_orient_changed(self) -> None:
        if self._syncing_controls:
            return
        if self._selected_row < 0 or self._selected_row >= len(self._items):
            return
        item = self._items[self._selected_row]
        item.orientation_mode = str(self.item_orient_combo.currentData() or "auto")
        self._load_selected_pdf_preview(reset_page=False)

    def _on_preview_tab_changed(self, tab_id: int) -> None:
        self.preview_stack.setCurrentIndex(tab_id)
        if tab_id == 1:
            self._refresh_summary_preview()
        else:
            self._load_selected_pdf_preview(reset_page=False)

    def _refresh_all(self) -> None:
        self._settings.print_side = PrintSide(self.print_side_combo.currentData())
        self._settings.pages_per_side = int(self.pages_per_side_combo.currentData() or 1)
        self._settings.scaling_mode = str(self.scaling_combo.currentData() or "shrink")
        self._settings.grayscale = self.grayscale_check.isChecked()
        self._rebuild_queue_table()
        self._update_status_summary()
        self._load_selected_pdf_preview(reset_page=True)
        self._refresh_summary_preview()

    def _current_batch_summary(self):
        return calculate_batch_summary(
            self._items, self._print_options, self._price_per_paper
        )

    def _update_status_summary(self) -> None:
        summary = self._current_batch_summary()
        self.queue_stats_label.setText(
            f"{summary.total_files} selected • {summary.total_papers:,} sheets"
        )
        self.cost_pill.setText(f"{CURRENCY_CODE} {summary.total_cost:,.2f}")

        if summary.total_files == 0:
            self.status_label.setText("Add or check at least one PDF file to batch print.")
        else:
            file_word = "PDF" if summary.total_files == 1 else "PDFs"
            end_note = (
                " + 1 Summary Report at end"
                if self.auto_summary_check.isChecked()
                else ""
            )
            self.status_label.setText(
                f"Ready — {summary.total_files} {file_word} ({summary.total_papers:,} sheets{end_note})"
            )

    def _ensure_composer(self, file_path: str) -> PdfSheetComposer | None:
        if self._active_composer is not None and self._active_composer_path == file_path:
            return self._active_composer
        if self._active_composer is not None:
            self._active_composer.close()
            self._active_composer = None
            self._active_composer_path = ""
        try:
            self._active_composer = PdfSheetComposer(file_path)
            self._active_composer_path = file_path
            return self._active_composer
        except Exception:
            return None

    def _load_selected_pdf_preview(self, reset_page: bool = False) -> None:
        if self._selected_row < 0 or self._selected_row >= len(self._items):
            self.preview_title_label.setText("No PDF selected")
            self.preview_meta_label.setText("Add or click a PDF in the queue to preview it")
            self.item_range_edit.setEnabled(False)
            self.item_range_edit.clear()
            self.item_orient_combo.setEnabled(False)
            self.pdf_canvas.set_empty_message("Add or select a PDF file\nto preview it here")
            self.pdf_page_slider.setEnabled(False)
            self.pdf_prev_btn.setEnabled(False)
            self.pdf_next_btn.setEnabled(False)
            self.pdf_page_label.setText("Page 0 of 0")
            return

        item = self._items[self._selected_row]
        self.preview_title_label.setText(item.document.file_name)

        self._syncing_controls = True
        self.item_range_edit.setEnabled(True)
        self.item_range_edit.setText(item.page_range)
        self.item_range_edit.setPlaceholderText(f"All (1 - {item.document.page_count})")
        self.item_orient_combo.setEnabled(True)
        o_idx = self.item_orient_combo.findData(item.orientation_mode)
        if o_idx >= 0:
            self.item_orient_combo.setCurrentIndex(o_idx)
        self._syncing_controls = False

        composer = self._ensure_composer(item.document.file_path)
        if composer is None:
            self.pdf_canvas.set_empty_message("Unable to render PDF preview")
            self.preview_meta_label.setText(f"{item.document.page_count} pages")
            return

        try:
            selected_pages = item.resolved_pages()
        except ValueError:
            selected_pages = list(range(1, item.document.page_count + 1))

        pps = item.effective_pages_per_side(self._settings.pages_per_side)
        total_sides = max(1, composer.sheet_side_count(selected_pages, pps))
        current_side = (
            1
            if reset_page
            else max(1, min(self.pdf_page_slider.value(), total_sides))
        )

        self.pdf_page_slider.blockSignals(True)
        self.pdf_page_slider.setMinimum(1)
        self.pdf_page_slider.setMaximum(total_sides)
        self.pdf_page_slider.setValue(current_side)
        self.pdf_page_slider.setEnabled(total_sides > 1)
        self.pdf_page_slider.blockSignals(False)

        self._render_current_pdf_side(composer, item, selected_pages, current_side - 1, total_sides)

    def _render_current_pdf_side(
        self,
        composer: PdfSheetComposer,
        item: BatchPrintItem,
        selected_pages: list[int],
        side_idx: int,
        total_sides: int,
    ) -> None:
        pps = item.effective_pages_per_side(self._settings.pages_per_side)
        if item.orientation_mode == "landscape":
            is_landscape = True
        elif item.orientation_mode == "portrait":
            is_landscape = False
        else:
            is_landscape = composer.is_auto_landscape(selected_pages, pps)

        # Render crisp preview bitmap (A4 aspect)
        w_in, h_in = (11.69, 8.27) if is_landscape else (8.27, 11.69)
        render_w = 560 if is_landscape else 420
        render_h = int(round(render_w * (h_in / w_in)))

        grayscale = (
            item.driver_is_grayscale
            if item.driver_is_grayscale is not None
            else self._settings.grayscale
        )

        img = composer.render_sheet_side_image(
            selected_pages=selected_pages,
            side_index=side_idx,
            width_px=render_w,
            height_px=render_h,
            pages_per_side=pps,
            scaling_mode=self._settings.scaling_mode,
            grayscale=grayscale,
            draw_cell_borders=pps > 1,
        )
        self.pdf_canvas.set_preview_image(img, aspect_ratio=w_in / h_in)

        notes: list[str] = [f"{w_in:.2f} × {h_in:.2f} in", f"{len(selected_pages)} pages"]
        if item.print_override is not None:
            notes.append(f"Custom: {item.print_override.short_summary}")
        else:
            notes.append(f"{pps}/side")
        if item.has_driver_override_for(self._current_printer_id()):
            notes.append(f"Driver: {item.driver_summary}")
        self.preview_meta_label.setText(" • ".join(notes))
        unit = "Sheet" if pps > 1 else "Page"
        self.pdf_page_label.setText(f"{unit} {side_idx + 1} of {total_sides}")
        self.pdf_prev_btn.setEnabled(side_idx > 0)
        self.pdf_next_btn.setEnabled(side_idx + 1 < total_sides)

    def _pdf_prev_page(self) -> None:
        if self.pdf_page_slider.value() > 1:
            self.pdf_page_slider.setValue(self.pdf_page_slider.value() - 1)

    def _pdf_next_page(self) -> None:
        if self.pdf_page_slider.value() < self.pdf_page_slider.maximum():
            self.pdf_page_slider.setValue(self.pdf_page_slider.value() + 1)

    def _on_pdf_slider_changed(self, value: int) -> None:
        if self._selected_row < 0 or self._selected_row >= len(self._items):
            return
        item = self._items[self._selected_row]
        composer = self._ensure_composer(item.document.file_path)
        if composer is None:
            return
        try:
            selected_pages = item.resolved_pages()
        except ValueError:
            selected_pages = list(range(1, item.document.page_count + 1))
        eff_pps = item.effective_pages_per_side(self._settings.pages_per_side)
        total_sides = max(1, composer.sheet_side_count(selected_pages, eff_pps))
        self._render_current_pdf_side(composer, item, selected_pages, value - 1, total_sides)

    def _refresh_summary_preview(self) -> None:
        summary = self._current_batch_summary()
        if summary.total_files == 0:
            if self._summary_canvas is not None:
                self._summary_canvas.setVisible(False)
            self.summary_empty_label.setVisible(True)
            self.sum_slider.setEnabled(False)
            self.sum_prev_btn.setEnabled(False)
            self.sum_next_btn.setEnabled(False)
            self.sum_page_label.setText("Summary Page 0 of 0")
            return

        renderer = ReportDocumentRenderer(
            summary=summary,
            print_options=self._print_options,
            manual_price_override=self._manual_price_override,
        )
        renderer.rebuild(
            PrintJobConfig(
                orientation_mode="portrait",
                sizing_mode="size",
                size_option="shrink",
                grayscale=self._settings.grayscale,
                content_mode=ReportContentMode.FULL,
                include_header_footer=True,
            )
        )
        self._summary_renderer = renderer

        if self._summary_canvas is None:
            self._summary_canvas = ReportPreviewCanvas(renderer)
            self.summary_canvas_holder.addWidget(self._summary_canvas)
        else:
            self._summary_canvas.set_renderer(renderer)
            self._summary_canvas.setVisible(True)
        self.summary_empty_label.setVisible(False)

        total = renderer.sheet_count
        self.sum_slider.blockSignals(True)
        self.sum_slider.setMinimum(1)
        self.sum_slider.setMaximum(max(1, total))
        self.sum_slider.setValue(1)
        self.sum_slider.setEnabled(total > 1)
        self.sum_slider.blockSignals(False)
        self._update_summary_nav_labels()

    def _update_summary_nav_labels(self) -> None:
        if self._summary_renderer is None or self._summary_canvas is None:
            return
        total = self._summary_renderer.sheet_count
        curr = self._summary_canvas.current_sheet + 1
        self.sum_page_label.setText(f"Summary Page {curr} of {total}")
        self.sum_prev_btn.setEnabled(curr > 1)
        self.sum_next_btn.setEnabled(curr < total)

    def _sum_prev_page(self) -> None:
        if self.sum_slider.value() > 1:
            self.sum_slider.setValue(self.sum_slider.value() - 1)

    def _sum_next_page(self) -> None:
        if self.sum_slider.value() < self.sum_slider.maximum():
            self.sum_slider.setValue(self.sum_slider.value() + 1)

    def _on_sum_slider_changed(self, value: int) -> None:
        if self._summary_canvas is not None:
            self._summary_canvas.set_current_sheet(value - 1)
            self._update_summary_nav_labels()

    # ------------------------------------------------------------------
    # Batch Print Execution
    # ------------------------------------------------------------------
    def _request_cancel(self) -> None:
        self._cancel_requested = True
        self.status_label.setText("Cancelling batch print...")

    def run_batch_to_pdf(self, output_pdf_path: str):
        """Programmatic helper for exporting the current batch + end summary to a PDF."""
        self._settings.printer_name = BUILTIN_PDF_PRINTER_ID
        self._settings.include_summary_page = self.auto_summary_check.isChecked()
        return execute_batch_print(
            items=self._items,
            settings=self._settings,
            print_options=self._print_options,
            price_per_paper=self._price_per_paper,
            manual_price_override=self._manual_price_override,
            output_pdf_path=output_pdf_path,
        )

    def start_batch_print(self) -> None:
        active = [item for item in self._items if item.included]
        if not active:
            QMessageBox.information(
                self,
                "No PDFs Selected",
                "Add and check at least one PDF file before starting a batch print.",
            )
            return

        self._settings.printer_name = self._current_printer_id()
        self._settings.print_side = PrintSide(self.print_side_combo.currentData())
        self._settings.pages_per_side = int(self.pages_per_side_combo.currentData() or 1)
        self._settings.scaling_mode = str(self.scaling_combo.currentData() or "shrink")
        self._settings.grayscale = self.grayscale_check.isChecked()
        self._settings.include_summary_page = self.auto_summary_check.isChecked()

        output_pdf_path = ""
        if self._settings.printer_name == BUILTIN_PDF_PRINTER_ID:
            default_name = f"Batch_Print_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
            save_path, _ = QFileDialog.getSaveFileName(
                self, "Save Batch Print Output as PDF", default_name, "PDF Files (*.pdf)"
            )
            if not save_path:
                return
            if not save_path.lower().endswith(".pdf"):
                save_path += ".pdf"
            output_pdf_path = save_path

        self._cancel_requested = False
        self.progress_bar.setRange(0, len(active) + (1 if self._settings.include_summary_page else 0))
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(True)
        self.cancel_batch_btn.setVisible(True)
        self.start_batch_btn.setEnabled(False)

        def _on_progress(step: int, total: int, message: str) -> None:
            self.progress_bar.setMaximum(total)
            self.progress_bar.setValue(step)
            self.status_label.setText(f"[{step}/{total}] {message}")
            QApplication.processEvents()

        try:
            result = execute_batch_print(
                items=self._items,
                settings=self._settings,
                print_options=self._print_options,
                price_per_paper=self._price_per_paper,
                manual_price_override=self._manual_price_override,
                output_pdf_path=output_pdf_path,
                on_progress=_on_progress,
                is_cancelled=lambda: self._cancel_requested,
            )
        except Exception as exc:
            QMessageBox.critical(self, "Batch Print Failed", str(exc))
            self.status_label.setText(f"Batch print error: {exc}")
            return
        finally:
            self.progress_bar.setVisible(False)
            self.cancel_batch_btn.setVisible(False)
            self.start_batch_btn.setEnabled(True)

        if result.cancelled:
            self.status_label.setText(
                f"Batch cancelled after printing {result.printed_pdfs} PDF(s)."
            )
            return

        if result.output_pdf_path:
            summary_note = " + Summary Report" if result.summary_printed else ""
            self.status_label.setText(
                f"Saved {result.printed_pdfs} PDF(s){summary_note} to {Path(result.output_pdf_path).name}."
            )
        else:
            summary_note = " + Summary Report" if result.summary_printed else ""
            self.status_label.setText(
                f"Sent {result.printed_pdfs} PDF(s){summary_note} ({result.total_physical_sides} sides) "
                f"to {self._settings.printer_name}."
            )


def os_key(path: str) -> str:
    return str(Path(path).resolve()).lower()
