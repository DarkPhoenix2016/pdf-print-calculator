"""Calculate tab UI: PDF management, print options, live summary, and report export."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QDragEnterEvent,
    QDropEvent,
    QFont,
    QGuiApplication,
    QKeySequence,
    QPainter,
    QPainterPath,
    QPdfWriter,
    QPen,
    QShortcut,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app import APP_NAME, CURRENCY_CODE
from app.calculator import adjust_page_count, calculate_paper_count, calculate_summary
from app.database import PriceSettingsRepository
from app.models import (
    CalculationSummary,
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
from app.report import ReportRenderOptions, build_report_html, build_summary_text
from app.ui import icons
from app.ui.pdf_settings_dialog import PdfOptionsDialog
from app.ui.print_dialog import PrintPreviewDialog


class RoundedCheckBox(QCheckBox):
    """Crisp DPI-independent checkbox with rounded border and white checkmark."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(20, 20)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        box = QRectF(1.5, 1.5, 17.0, 17.0)

        if self.isChecked():
            painter.setPen(QPen(QColor("#2563eb"), 1.5))
            painter.setBrush(QColor("#2563eb"))
            painter.drawRoundedRect(box, 4.0, 4.0)

            check = QPainterPath()
            check.moveTo(box.left() + 3.8, box.top() + 8.8)
            check.lineTo(box.left() + 7.1, box.top() + 12.1)
            check.lineTo(box.left() + 13.3, box.top() + 5.4)
            pen = QPen(
                QColor("#ffffff"),
                2.0,
                Qt.PenStyle.SolidLine,
                Qt.PenCapStyle.RoundCap,
                Qt.PenJoinStyle.RoundJoin,
            )
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(check)
        else:
            border = QColor("#2563eb") if self.underMouse() else QColor("#cbd5e1")
            painter.setPen(QPen(border, 1.5))
            painter.setBrush(QColor("#ffffff"))
            painter.drawRoundedRect(box, 4.0, 4.0)
        painter.end()


class CheckBoxHeaderView(QHeaderView):
    """Horizontal table header with a clickable Select-All checkbox in column 0."""

    toggle_all_requested = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(Qt.Orientation.Horizontal, parent)
        self._checked = False
        self._enabled = False
        self.setSectionsClickable(True)

    def set_header_checkbox_state(self, checked: bool, enabled: bool) -> None:
        if self._checked != checked or self._enabled != enabled:
            self._checked = checked
            self._enabled = enabled
            self.viewport().update()

    def _checkbox_rect(self, section_rect: QRect) -> QRect:
        size = 18
        x = section_rect.x() + (section_rect.width() - size) // 2
        y = section_rect.y() + (section_rect.height() - size) // 2
        return QRect(x, y, size, size)

    def paintSection(self, painter: QPainter, rect: QRect, logical_index: int) -> None:
        painter.save()
        super().paintSection(painter, rect, logical_index)
        painter.restore()

        if logical_index == 0:
            box = QRectF(self._checkbox_rect(rect))
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            if self._checked:
                painter.setPen(QPen(QColor("#2563eb"), 1.5))
                painter.setBrush(QColor("#2563eb"))
                painter.drawRoundedRect(box, 4.0, 4.0)
                # Crisp white checkmark
                check = QPainterPath()
                check.moveTo(box.left() + 4.2, box.top() + 9.2)
                check.lineTo(box.left() + 7.5, box.top() + 12.5)
                check.lineTo(box.left() + 13.8, box.top() + 5.8)
                pen = QPen(QColor("#ffffff"), 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(check)
            else:
                border_color = QColor("#cbd5e1") if self._enabled else QColor("#e2e8f0")
                fill_color = QColor("#ffffff") if self._enabled else QColor("#f8fafc")
                painter.setPen(QPen(border_color, 1.5))
                painter.setBrush(fill_color)
                painter.drawRoundedRect(box, 4.0, 4.0)
            painter.restore()

    def mousePressEvent(self, event) -> None:
        index = self.logicalIndexAt(event.position().toPoint())
        if index == 0 and self._enabled:
            self._checked = not self._checked
            self.viewport().update()
            self.toggle_all_requested.emit(self._checked)
            event.accept()
            return
        super().mousePressEvent(event)


class CalculatePage(QWidget):
    """Main calculation workspace containing PDF table, print options, and cost summary."""

    state_changed = Signal()
    batch_print_requested = Signal()

    def __init__(
        self,
        repository: PriceSettingsRepository,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._repository = repository
        self._documents: list[PdfDocument] = []
        self._pdf_overrides: dict[str, PdfPrintOverride] = {}
        self._row_checkboxes: list[QCheckBox] = []
        self._manual_price_override = False
        self._saved_price_for_current_options = 0.0
        self._updating_price_spin = False
        self._last_summary: CalculationSummary | None = None

        self.setAcceptDrops(True)
        self._build_ui()
        self._print_shortcut = QShortcut(QKeySequence.StandardKey.Print, self)
        self._print_shortcut.activated.connect(self.open_print_preview)
        self._load_price_from_settings(clear_override=True)
        self._recalculate()

    # ------------------------------------------------------------------
    # UI Construction
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(24, 20, 24, 20)
        root_layout.setSpacing(16)

        # Page header
        root_layout.addLayout(self._build_header())

        # Two-column workspace: left (PDFs + Print Options) | right (Summary)
        body_layout = QHBoxLayout()
        body_layout.setSpacing(18)

        left_col = QVBoxLayout()
        left_col.setSpacing(16)
        left_col.addWidget(self._build_files_card(), stretch=3)
        left_col.addWidget(self._build_print_options_card(), stretch=0)

        body_layout.addLayout(left_col, stretch=7)
        body_layout.addWidget(self._build_summary_card(), stretch=3)

        root_layout.addLayout(body_layout, stretch=1)

    def _build_header(self) -> QHBoxLayout:
        header = QHBoxLayout()
        header.setSpacing(12)

        icon_label = QLabel()
        icon_label.setPixmap(icons.pixmap_printer("#1e293b", 34))
        icon_label.setFixedSize(38, 38)
        icon_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header.addWidget(icon_label)

        text_col = QVBoxLayout()
        text_col.setSpacing(2)

        title = QLabel(APP_NAME)
        title.setObjectName("PageTitle")
        subtitle = QLabel("Calculate printing paper usage and cost for one or multiple PDF files")
        subtitle.setObjectName("PageSubtitle")

        text_col.addWidget(title)
        text_col.addWidget(subtitle)
        header.addLayout(text_col)
        header.addStretch()
        return header

    def _build_step_header(self, step_num: str, title_text: str) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(10)

        badge = QLabel(step_num)
        badge.setProperty("class", "step-badge")
        badge.setAlignment(Qt.AlignmentFlag.AlignCenter)

        title = QLabel(title_text)
        title.setProperty("class", "card-title")

        row.addWidget(badge)
        row.addWidget(title)
        row.addStretch()
        return row

    def _build_files_card(self) -> QFrame:
        card = QFrame()
        card.setProperty("class", "card")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        layout.addLayout(self._build_step_header("1", "Add PDF Files"))

        # Action toolbar
        toolbar = QHBoxLayout()
        toolbar.setSpacing(10)

        self.add_files_btn = QPushButton(" Add PDF Files")
        self.add_files_btn.setProperty("class", "primary-btn")
        self.add_files_btn.setIcon(icons.icon_plus("#ffffff", 15))
        self.add_files_btn.setIconSize(QSize(15, 15))
        self.add_files_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_files_btn.clicked.connect(self.add_pdf_files_dialog)

        self.add_folder_btn = QPushButton(" Add Folder")
        self.add_folder_btn.setProperty("class", "secondary-btn")
        self.add_folder_btn.setIcon(icons.icon_folder("#1e3a8a", 15))
        self.add_folder_btn.setIconSize(QSize(15, 15))
        self.add_folder_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_folder_btn.clicked.connect(self.add_folder_dialog)

        self.remove_selected_btn = QPushButton(" Remove Selected")
        self.remove_selected_btn.setProperty("class", "danger-outline-btn")
        self.remove_selected_btn.setIcon(icons.icon_trash("#dc2626", 15))
        self.remove_selected_btn.setIconSize(QSize(15, 15))
        self.remove_selected_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.remove_selected_btn.setEnabled(False)
        self.remove_selected_btn.clicked.connect(self.remove_selected_files)

        self.total_files_badge = QLabel("Total Files: 0")
        self.total_files_badge.setStyleSheet("color: #334155; font-weight: 600; font-size: 13px;")

        toolbar.addWidget(self.add_files_btn)
        toolbar.addWidget(self.add_folder_btn)
        toolbar.addWidget(self.remove_selected_btn)
        toolbar.addStretch()
        toolbar.addWidget(self.total_files_badge)
        layout.addLayout(toolbar)

        # PDF table (Col 7 hosts compact per-PDF settings gear icon)
        self.pdf_table = QTableWidget(0, 8)
        self.pdf_table.setHorizontalHeaderLabels(
            [
                "",
                "#",
                "File Name",
                "Pages",
                "Adjusted Pages\n(Even)",
                "Pages per\nSide",
                "Paper Count",
                "Options",
            ]
        )

        self.header_view = CheckBoxHeaderView(self.pdf_table)
        self.header_view.toggle_all_requested.connect(self._toggle_all_checkboxes)
        self.pdf_table.setHorizontalHeader(self.header_view)

        self.pdf_table.verticalHeader().setVisible(False)
        self.pdf_table.setAlternatingRowColors(True)
        self.pdf_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.pdf_table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.pdf_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.pdf_table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.pdf_table.setShowGrid(False)
        self.pdf_table.setIconSize(QSize(20, 20))
        self.pdf_table.setMinimumHeight(210)

        header = self.pdf_table.horizontalHeader()
        header.setMinimumHeight(42)
        header.setDefaultAlignment(Qt.AlignmentFlag.AlignCenter)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(4, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(5, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(6, QHeaderView.ResizeMode.Fixed)
        header.setSectionResizeMode(7, QHeaderView.ResizeMode.Fixed)

        self.pdf_table.setColumnWidth(0, 38)
        self.pdf_table.setColumnWidth(1, 34)
        self.pdf_table.setColumnWidth(3, 58)
        self.pdf_table.setColumnWidth(4, 108)
        self.pdf_table.setColumnWidth(5, 78)
        self.pdf_table.setColumnWidth(6, 86)
        self.pdf_table.setColumnWidth(7, 62)

        layout.addWidget(self.pdf_table, stretch=1)

        # Subtle drag-and-drop hint / status bar below table
        self.drop_hint_label = QLabel(
            "Tip: Drag and drop PDF files or folders anywhere on this window, or use the buttons above."
        )
        self.drop_hint_label.setStyleSheet("color: #64748b; font-size: 12px;")
        layout.addWidget(self.drop_hint_label)

        return card

    def _build_print_options_card(self) -> QFrame:
        card = QFrame()
        card.setProperty("class", "card")

        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(14)

        layout.addLayout(self._build_step_header("2", "Print Options"))

        # Three option dropdowns
        options_row = QHBoxLayout()
        options_row.setSpacing(14)

        # Print Side
        side_col = QVBoxLayout()
        side_col.setSpacing(6)
        side_label = QLabel("Print Side")
        side_label.setProperty("class", "field-label")
        self.print_side_combo = QComboBox()
        for side in PrintSide:
            self.print_side_combo.addItem(side.display_label, side.value)
        self.print_side_combo.setCurrentIndex(
            self.print_side_combo.findData(DEFAULT_PRINT_SIDE.value)
        )
        self.print_side_combo.currentIndexChanged.connect(self._on_print_option_changed)
        side_col.addWidget(side_label)
        side_col.addWidget(self.print_side_combo)

        # Pages per Side (1, 2, 4, 8, 16, 32)
        pps_col = QVBoxLayout()
        pps_col.setSpacing(6)
        pps_label = QLabel("Pages per Side")
        pps_label.setProperty("class", "field-label")
        self.pages_per_side_combo = QComboBox()
        for count in PAGES_PER_SIDE_OPTIONS:
            suffix = "Page per Side" if count == 1 else "Pages per Side"
            self.pages_per_side_combo.addItem(f"{count} {suffix}", count)
        self.pages_per_side_combo.setCurrentIndex(
            self.pages_per_side_combo.findData(DEFAULT_PAGES_PER_SIDE)
        )
        self.pages_per_side_combo.currentIndexChanged.connect(
            self._on_pages_per_side_changed
        )
        pps_col.addWidget(pps_label)
        pps_col.addWidget(self.pages_per_side_combo)

        # Print Type (dynamically loaded from SQLite)
        type_col = QVBoxLayout()
        type_col.setSpacing(6)
        type_label = QLabel("Print Type")
        type_label.setProperty("class", "field-label")
        self.print_type_combo = QComboBox()
        self.print_type_combo.setIconSize(QSize(16, 16))
        self._populate_print_type_combo(preferred=DEFAULT_PRINT_TYPE)
        self.print_type_combo.currentIndexChanged.connect(self._on_print_option_changed)
        type_col.addWidget(type_label)
        type_col.addWidget(self.print_type_combo)

        options_row.addLayout(side_col, stretch=1)
        options_row.addLayout(pps_col, stretch=1)
        options_row.addLayout(type_col, stretch=1)
        layout.addLayout(options_row)

        # Calculation Rule info box
        rule_box = QFrame()
        rule_box.setObjectName("CalcRuleBox")
        rule_layout = QHBoxLayout(rule_box)
        rule_layout.setContentsMargins(14, 12, 14, 12)
        rule_layout.setSpacing(14)

        left_rule = QVBoxLayout()
        left_rule.setSpacing(4)

        rule_title_row = QHBoxLayout()
        rule_title_row.setSpacing(6)
        info_icon = QLabel()
        info_icon.setPixmap(icons.pixmap_info("#2563eb", 16))
        info_icon.setFixedSize(18, 18)
        rule_title = QLabel("Calculation Rule")
        rule_title.setStyleSheet("color: #1e40af; font-weight: 700; font-size: 13px;")
        rule_title_row.addWidget(info_icon)
        rule_title_row.addWidget(rule_title)
        rule_title_row.addStretch()

        rule_bullets = QLabel(
            "• If a PDF's page count is odd, 1 page is added to make it even.\n"
            "• Paper count per PDF = ceil(Adjusted Pages ÷ (Pages per Side × Sides))"
        )
        rule_bullets.setStyleSheet("color: #334155; font-size: 12px;")
        rule_bullets.setWordWrap(True)

        left_rule.addLayout(rule_title_row)
        left_rule.addWidget(rule_bullets)

        # Live Example pill on the right
        example_box = QFrame()
        example_box.setObjectName("CalcExampleBox")
        example_layout = QVBoxLayout(example_box)
        example_layout.setContentsMargins(12, 9, 12, 9)
        example_layout.setSpacing(3)

        self.example_title_label = QLabel()
        self.example_title_label.setStyleSheet(
            "color: #1e40af; font-weight: 700; font-size: 12px;"
        )
        self.example_body_label = QLabel()
        self.example_body_label.setStyleSheet("color: #1e293b; font-size: 12px;")
        self.example_body_label.setWordWrap(True)

        example_layout.addWidget(self.example_title_label)
        example_layout.addWidget(self.example_body_label)

        rule_layout.addLayout(left_rule, stretch=5)
        rule_layout.addWidget(example_box, stretch=5)
        layout.addWidget(rule_box)

        return card

    def _build_summary_card(self) -> QFrame:
        card = QFrame()
        card.setProperty("class", "card")
        card.setMinimumWidth(335)
        card.setMaximumWidth(400)
        card.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Expanding)

        layout = QVBoxLayout(card)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        # Summary title row
        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        badge = QLabel()
        badge.setPixmap(icons.pixmap_calculator_badge(26))
        badge.setFixedSize(28, 28)
        title = QLabel("Summary")
        title.setProperty("class", "card-title")
        title_row.addWidget(badge)
        title_row.addWidget(title)
        title_row.addStretch()
        layout.addLayout(title_row)

        layout.addWidget(self._divider())

        # Metric rows
        self.summary_total_files = self._add_summary_row(layout, "Total Files", "0")
        self.summary_total_pages = self._add_summary_row(layout, "Total Pages", "0")
        self.summary_adjusted_pages = self._add_summary_row(
            layout, "Adjusted Pages (Even)", "0"
        )

        # Pages per Paper row with subtitle
        ppp_row = QHBoxLayout()
        ppp_left = QVBoxLayout()
        ppp_left.setSpacing(1)
        ppp_label = QLabel("Pages per Paper")
        ppp_label.setStyleSheet("color: #334155; font-size: 13px;")
        self.summary_ppp_sublabel = QLabel("(1 page/side × 1 side)")
        self.summary_ppp_sublabel.setStyleSheet("color: #64748b; font-size: 11.5px;")
        ppp_left.addWidget(ppp_label)
        ppp_left.addWidget(self.summary_ppp_sublabel)

        self.summary_pages_per_paper = QLabel("1")
        self.summary_pages_per_paper.setStyleSheet(
            "color: #0f172a; font-size: 14px; font-weight: 700;"
        )
        self.summary_pages_per_paper.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )
        ppp_row.addLayout(ppp_left)
        ppp_row.addStretch()
        ppp_row.addWidget(self.summary_pages_per_paper)
        layout.addLayout(ppp_row)

        # Highlighted Total Papers box
        papers_box = QFrame()
        papers_box.setObjectName("TotalPapersBox")
        papers_layout = QHBoxLayout(papers_box)
        papers_layout.setContentsMargins(14, 12, 14, 12)
        papers_layout.setSpacing(10)

        sheets_icon = QLabel()
        sheets_icon.setPixmap(icons.pixmap_sheets("#2563eb", 20))
        sheets_icon.setFixedSize(22, 22)

        papers_title = QLabel("Total Papers to Print")
        papers_title.setStyleSheet("color: #1e3a8a; font-size: 14px; font-weight: 700;")

        self.summary_total_papers = QLabel("0")
        self.summary_total_papers.setStyleSheet(
            "color: #1e3a8a; font-size: 20px; font-weight: 800;"
        )
        self.summary_total_papers.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

        papers_layout.addWidget(sheets_icon)
        papers_layout.addWidget(papers_title)
        papers_layout.addStretch()
        papers_layout.addWidget(self.summary_total_papers)
        layout.addWidget(papers_box)

        layout.addWidget(self._divider())

        # Price per paper (editable manual override)
        price_row = QHBoxLayout()
        price_row.setSpacing(8)

        tag_icon = QLabel()
        tag_icon.setPixmap(icons.pixmap_tag("#334155", 17))
        tag_icon.setFixedSize(20, 20)

        price_label = QLabel(f"Price per Paper ({CURRENCY_CODE})")
        price_label.setStyleSheet("color: #334155; font-size: 13px; font-weight: 500;")

        self.price_spin = QDoubleSpinBox()
        self.price_spin.setRange(0.00, 999999.99)
        self.price_spin.setDecimals(2)
        self.price_spin.setSingleStep(1.00)
        self.price_spin.setFixedWidth(104)
        self.price_spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        self.price_spin.setToolTip(
            "Automatically loaded from Price Settings. Edit directly for a manual price override."
        )
        self.price_spin.valueChanged.connect(self._on_price_spin_changed)

        price_row.addWidget(tag_icon)
        price_row.addWidget(price_label)
        price_row.addStretch()
        price_row.addWidget(self.price_spin)
        layout.addLayout(price_row)

        # Manual override indicator bar (shown only when overridden)
        self.override_bar = QWidget()
        override_layout = QHBoxLayout(self.override_bar)
        override_layout.setContentsMargins(0, 0, 0, 0)
        override_layout.setSpacing(6)

        override_badge = QLabel("Manual Override")
        override_badge.setObjectName("OverrideBadge")

        self.reset_price_link = QPushButton("Reset to default")
        self.reset_price_link.setProperty("class", "link-btn")
        self.reset_price_link.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_price_link.clicked.connect(self.clear_manual_price_override)

        override_layout.addWidget(override_badge)
        override_layout.addStretch()
        override_layout.addWidget(self.reset_price_link)
        self.override_bar.setVisible(False)
        layout.addWidget(self.override_bar)

        # Per-PDF custom options indicator bar (shown only when individual PDFs are customized)
        self.custom_pdfs_bar = QWidget()
        cp_layout = QHBoxLayout(self.custom_pdfs_bar)
        cp_layout.setContentsMargins(0, 0, 0, 0)
        cp_layout.setSpacing(6)

        self.custom_pdfs_badge = QLabel("Custom PDF options")
        self.custom_pdfs_badge.setStyleSheet(
            "background-color: #eff6ff; color: #1d4ed8; border: 1px solid #bfdbfe; "
            "border-radius: 6px; padding: 2px 7px; font-size: 11px; font-weight: 600;"
        )

        self.reset_all_custom_link = QPushButton("Reset all")
        self.reset_all_custom_link.setProperty("class", "link-btn")
        self.reset_all_custom_link.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_all_custom_link.clicked.connect(self.clear_all_pdf_overrides)

        cp_layout.addWidget(self.custom_pdfs_badge)
        cp_layout.addStretch()
        cp_layout.addWidget(self.reset_all_custom_link)
        self.custom_pdfs_bar.setVisible(False)
        layout.addWidget(self.custom_pdfs_bar)

        # Highlighted Total Cost box
        cost_box = QFrame()
        cost_box.setObjectName("TotalCostBox")
        cost_layout = QHBoxLayout(cost_box)
        cost_layout.setContentsMargins(14, 14, 14, 14)
        cost_layout.setSpacing(10)

        coins_icon = QLabel()
        coins_icon.setPixmap(icons.pixmap_coins("#15803d", 22))
        coins_icon.setFixedSize(24, 24)

        cost_title = QLabel("Total Cost")
        cost_title.setStyleSheet("color: #14532d; font-size: 14.5px; font-weight: 700;")

        self.summary_total_cost = QLabel(f"{CURRENCY_CODE} 0.00")
        self.summary_total_cost.setStyleSheet(
            "color: #15803d; font-size: 20px; font-weight: 800;"
        )
        self.summary_total_cost.setAlignment(
            Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        )

        cost_layout.addWidget(coins_icon)
        cost_layout.addWidget(cost_title)
        cost_layout.addStretch()
        cost_layout.addWidget(self.summary_total_cost)
        layout.addWidget(cost_box)

        layout.addStretch()

        # Action buttons: Clear / Reset + Print Report, plus primary Batch Print button
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.clear_btn = QPushButton(" Clear / Reset")
        self.clear_btn.setProperty("class", "secondary-btn")
        self.clear_btn.setIcon(icons.icon_refresh("#1e293b", 15))
        self.clear_btn.setIconSize(QSize(15, 15))
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_btn.clicked.connect(self.clear_all)

        self.print_report_btn = QPushButton(" Print Report")
        self.print_report_btn.setProperty("class", "secondary-btn")
        self.print_report_btn.setIcon(icons.icon_printer("#1e293b", 15))
        self.print_report_btn.setIconSize(QSize(15, 15))
        self.print_report_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.print_report_btn.setToolTip("Open Print Preview for the summary report (Ctrl+P)")
        self.print_report_btn.clicked.connect(self.open_print_preview)

        btn_row.addWidget(self.clear_btn, stretch=1)
        btn_row.addWidget(self.print_report_btn, stretch=1)
        layout.addLayout(btn_row)

        self.batch_print_btn = QPushButton(" Batch Print PDFs")
        self.batch_print_btn.setProperty("class", "primary-btn")
        self.batch_print_btn.setIcon(icons.icon_batch_print("#ffffff", 16))
        self.batch_print_btn.setIconSize(QSize(16, 16))
        self.batch_print_btn.setMinimumHeight(38)
        self.batch_print_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.batch_print_btn.setToolTip(
            "Open Batch Print workspace to preview PDFs, configure per-file printer driver settings, and print with an end summary"
        )
        self.batch_print_btn.clicked.connect(self.batch_print_requested.emit)
        layout.addWidget(self.batch_print_btn)

        return card

    @staticmethod
    def _divider() -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("background-color: #e2e8f0; max-height: 1px; border: none;")
        return line

    @staticmethod
    def _add_summary_row(parent_layout: QVBoxLayout, label_text: str, value_text: str) -> QLabel:
        row = QHBoxLayout()
        lbl = QLabel(label_text)
        lbl.setStyleSheet("color: #334155; font-size: 13px;")
        val = QLabel(value_text)
        val.setStyleSheet("color: #0f172a; font-size: 14px; font-weight: 700;")
        val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        row.addWidget(lbl)
        row.addStretch()
        row.addWidget(val)
        parent_layout.addLayout(row)
        return val

    # ------------------------------------------------------------------
    # Public State Accessors & Settings Sync
    # ------------------------------------------------------------------
    def _populate_print_type_combo(self, preferred: str | None = None) -> bool:
        """Populate print types from SQLite. Returns True if selection changed."""
        previous = self.print_type_combo.currentData()
        target = preferred if preferred is not None else previous

        self.print_type_combo.blockSignals(True)
        self.print_type_combo.clear()
        for pt_name in self._repository.get_print_types():
            self.print_type_combo.addItem(
                icons.icon_print_type(pt_name, 16),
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

        return self.print_type_combo.currentData() != previous

    def current_options(self) -> PrintOptions:
        return PrintOptions(
            print_side=PrintSide(self.print_side_combo.currentData()),
            pages_per_side=int(self.pages_per_side_combo.currentData()),
            print_type=str(self.print_type_combo.currentData() or DEFAULT_PRINT_TYPE),
        )

    @property
    def documents(self) -> list[PdfDocument]:
        return list(self._documents)

    @property
    def is_manual_price_override(self) -> bool:
        return self._manual_price_override

    @property
    def pdf_overrides(self) -> dict[str, PdfPrintOverride]:
        return dict(self._pdf_overrides)

    def set_pdf_override(
        self, file_path: str, override: PdfPrintOverride | None
    ) -> None:
        """Assign or clear custom per-PDF print options for one file."""
        if override is None:
            self._pdf_overrides.pop(file_path, None)
        else:
            self._pdf_overrides[file_path] = override
        self._rebuild_table()
        self._recalculate()

    def clear_all_pdf_overrides(self) -> None:
        """Reset all per-PDF custom options back to the main interface defaults."""
        if not self._pdf_overrides:
            return
        self._pdf_overrides.clear()
        self._rebuild_table()
        self._recalculate()
        self.drop_hint_label.setText(
            "Reset all PDFs to use the main print options."
        )

    def set_overrides_from_sync(
        self, overrides: dict[str, PdfPrintOverride]
    ) -> None:
        """Apply per-PDF overrides modified in the Batch Print tab."""
        valid_paths = {doc.file_path for doc in self._documents}
        self._pdf_overrides = {
            path: ov for path, ov in overrides.items() if path in valid_paths
        }
        self._rebuild_table()
        self._recalculate()

    def set_documents_from_sync(self, documents: list[PdfDocument]) -> None:
        """Replace loaded PDFs when modified from the Batch Print workspace."""
        self._documents = list(documents)
        valid_paths = {doc.file_path for doc in self._documents}
        self._pdf_overrides = {
            path: ov for path, ov in self._pdf_overrides.items() if path in valid_paths
        }
        self._rebuild_table()
        self._recalculate()

    def open_pdf_settings_dialog(self, row_idx: int) -> None:
        """Open the per-PDF Print Settings modal for a table row."""
        if row_idx < 0 or row_idx >= len(self._documents):
            return
        doc = self._documents[row_idx]
        dlg = PdfOptionsDialog(
            document=doc,
            repository=self._repository,
            default_options=self.current_options(),
            default_price=self.price_spin.value(),
            current_override=self._pdf_overrides.get(doc.file_path),
            parent=self,
        )
        if dlg.exec() == QDialog.DialogCode.Accepted:
            override = dlg.build_override()
            self.set_pdf_override(doc.file_path, override)
            if override is None:
                self.drop_hint_label.setText(
                    f"Reset '{doc.file_name}' to main print options."
                )
            else:
                self.drop_hint_label.setText(
                    f"Custom options applied to '{doc.file_name}': "
                    f"{override.short_summary} ({CURRENCY_CODE} {override.price_per_paper:,.2f}/paper)."
                )

    def on_settings_prices_updated(self) -> None:
        """Called when prices or print types are modified in Price Settings."""
        selection_changed = self._populate_print_type_combo()
        options = self.current_options()
        new_saved = self._repository.get_price(options.print_side, options.print_type)
        self._saved_price_for_current_options = new_saved
        if selection_changed or not self._manual_price_override:
            self._manual_price_override = False
            self._set_price_spin_silently(new_saved)

        # Refresh saved prices / deleted print types inside per-PDF overrides
        valid_types = set(self._repository.get_print_types())
        refreshed: dict[str, PdfPrintOverride] = {}
        for path, ov in self._pdf_overrides.items():
            eff_type = ov.print_type if ov.print_type in valid_types else DEFAULT_PRINT_TYPE
            if eff_type != ov.print_type or not ov.manual_price_override:
                refreshed_price = self._repository.get_price(ov.print_side, eff_type)
                refreshed[path] = PdfPrintOverride(
                    print_side=ov.print_side,
                    pages_per_side=ov.pages_per_side,
                    print_type=eff_type,
                    price_per_paper=refreshed_price,
                    manual_price_override=False,
                )
            else:
                refreshed[path] = ov
        self._pdf_overrides = refreshed

        self._update_override_indicator()
        self._rebuild_table()
        self._recalculate()

    # ------------------------------------------------------------------
    # Adding / Removing PDFs & Drag-and-Drop
    # ------------------------------------------------------------------
    def add_pdf_files_dialog(self) -> None:
        file_paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Select PDF Files",
            "",
            "PDF Files (*.pdf)",
        )
        if file_paths:
            self.add_pdf_paths(file_paths)

    def add_folder_dialog(self) -> None:
        folder = QFileDialog.getExistingDirectory(
            self,
            "Select Folder Containing PDF Files",
            "",
        )
        if folder:
            self.add_folder_path(folder)

    def add_pdf_paths(self, file_paths: list[str]) -> None:
        existing = [doc.file_path for doc in self._documents]
        result = load_pdf_files(file_paths, existing_paths=existing)
        self._apply_load_result(result)

    def add_folder_path(self, folder_path: str) -> None:
        existing = [doc.file_path for doc in self._documents]
        try:
            result = load_pdfs_from_folder(folder_path, existing_paths=existing, recursive=True)
        except OSError as exc:
            QMessageBox.warning(self, "Folder Error", f"Unable to scan folder:\n{exc}")
            return

        if not result.documents and not result.errors and result.skipped_duplicates == 0:
            QMessageBox.information(
                self,
                "No PDFs Found",
                "No PDF files were found in the selected folder.",
            )
            return

        self._apply_load_result(result)

    def _apply_load_result(self, result) -> None:
        if result.documents:
            self._documents.extend(result.documents)
            self._rebuild_table()
            self._recalculate()

        messages: list[str] = []
        if result.documents:
            count = len(result.documents)
            messages.append(f"Added {count} PDF file{'s' if count != 1 else ''}.")
        if result.skipped_duplicates:
            dup = result.skipped_duplicates
            messages.append(f"Skipped {dup} duplicate file{'s' if dup != 1 else ''}.")
        if messages:
            self.drop_hint_label.setText(" ".join(messages))

        if result.errors:
            preview = "\n".join(f"• {name}: {reason}" for name, reason in result.errors[:8])
            if len(result.errors) > 8:
                preview += f"\n...and {len(result.errors) - 8} more."
            QMessageBox.warning(
                self,
                "Some Files Could Not Be Loaded",
                f"The following files could not be read:\n\n{preview}",
            )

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

    def remove_selected_files(self) -> None:
        checked_indices = {
            idx for idx, cb in enumerate(self._row_checkboxes) if cb.isChecked()
        }
        if not checked_indices:
            return

        self._documents = [
            doc for idx, doc in enumerate(self._documents) if idx not in checked_indices
        ]
        valid_paths = {doc.file_path for doc in self._documents}
        self._pdf_overrides = {
            path: ov for path, ov in self._pdf_overrides.items() if path in valid_paths
        }
        self._rebuild_table()
        self._recalculate()
        removed = len(checked_indices)
        self.drop_hint_label.setText(
            f"Removed {removed} selected file{'s' if removed != 1 else ''}."
        )

    def clear_all(self) -> None:
        """Reset all loaded PDFs, selections, manual price overrides, and calculations."""
        self._documents.clear()
        self._pdf_overrides.clear()

        self.print_side_combo.blockSignals(True)
        self.pages_per_side_combo.blockSignals(True)
        self.print_type_combo.blockSignals(True)

        self.print_side_combo.setCurrentIndex(
            self.print_side_combo.findData(DEFAULT_PRINT_SIDE.value)
        )
        self.pages_per_side_combo.setCurrentIndex(
            self.pages_per_side_combo.findData(DEFAULT_PAGES_PER_SIDE)
        )

        default_type_idx = self.print_type_combo.findData(DEFAULT_PRINT_TYPE)
        if default_type_idx >= 0:
            self.print_type_combo.setCurrentIndex(default_type_idx)
        elif self.print_type_combo.count() > 0:
            self.print_type_combo.setCurrentIndex(0)

        self.print_side_combo.blockSignals(False)
        self.pages_per_side_combo.blockSignals(False)
        self.print_type_combo.blockSignals(False)

        self._load_price_from_settings(clear_override=True)
        self._rebuild_table()
        self._recalculate()
        self.drop_hint_label.setText(
            "Cleared all files and reset options to default settings."
        )

    # ------------------------------------------------------------------
    # Table Population & Checkbox Handling
    # ------------------------------------------------------------------
    def _rebuild_table(self) -> None:
        self.pdf_table.setRowCount(0)
        self._row_checkboxes.clear()

        options = self.current_options()
        pdf_icon = icons.icon_pdf_badge(20)
        bold_font = QFont()
        bold_font.setBold(True)

        for row_idx, doc in enumerate(self._documents):
            self.pdf_table.insertRow(row_idx)
            self.pdf_table.setRowHeight(row_idx, 42)

            # Col 0: Centered checkbox
            cb = RoundedCheckBox()
            cb.stateChanged.connect(self._sync_selection_controls)
            cb_container = QWidget()
            cb_layout = QHBoxLayout(cb_container)
            cb_layout.setContentsMargins(0, 0, 0, 0)
            cb_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cb_layout.addWidget(cb)
            self.pdf_table.setCellWidget(row_idx, 0, cb_container)
            self._row_checkboxes.append(cb)

            # Col 1: Row number
            num_item = QTableWidgetItem(str(row_idx + 1))
            num_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.pdf_table.setItem(row_idx, 1, num_item)

            # Col 2: File Name with PDF icon + full path tooltip
            override = self._pdf_overrides.get(doc.file_path)
            display_name = doc.file_name
            tooltip = doc.file_path
            if override is not None:
                tooltip += (
                    f"\nCustom: {override.short_summary} "
                    f"({CURRENCY_CODE} {override.price_per_paper:,.2f}/paper)"
                )
            name_item = QTableWidgetItem(pdf_icon, display_name)
            name_item.setToolTip(tooltip)
            name_item.setTextAlignment(
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
            )
            self.pdf_table.setItem(row_idx, 2, name_item)

            # Col 3: Actual pages
            pages_item = QTableWidgetItem(str(doc.page_count))
            pages_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.pdf_table.setItem(row_idx, 3, pages_item)

            # Col 4: Adjusted pages (even)
            adjusted = adjust_page_count(doc.page_count)
            adj_item = QTableWidgetItem(str(adjusted))
            adj_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.pdf_table.setItem(row_idx, 4, adj_item)

            # Col 5: Pages per side (honors per-PDF override)
            eff_pps = override.pages_per_side if override is not None else options.pages_per_side
            eff_side = override.print_side if override is not None else options.print_side
            pps_item = QTableWidgetItem(str(eff_pps))
            pps_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.pdf_table.setItem(row_idx, 5, pps_item)

            # Col 6: Paper count (honors per-PDF override)
            papers = calculate_paper_count(doc.page_count, eff_pps, eff_side)
            paper_item = QTableWidgetItem(str(papers))
            paper_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            paper_item.setFont(bold_font)
            self.pdf_table.setItem(row_idx, 6, paper_item)

            # Col 7: Compact per-PDF settings gear icon button
            gear_btn = QPushButton()
            gear_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            gear_btn.setFixedSize(28, 28)
            if override is not None:
                gear_btn.setIcon(icons.icon_gear("#2563eb", 15))
                gear_btn.setStyleSheet(
                    "QPushButton { background: #eff6ff; border: 1.5px solid #2563eb; "
                    "border-radius: 6px; padding: 0px; }"
                    "QPushButton:hover { background: #dbeafe; }"
                )
                gear_btn.setToolTip(
                    f"Custom: {override.short_summary} ({CURRENCY_CODE} {override.price_per_paper:,.2f}/paper)\n"
                    "Click to edit or reset."
                )
            else:
                gear_btn.setIcon(icons.icon_gear("#475569", 15))
                gear_btn.setProperty("class", "icon-action-btn")
                gear_btn.setToolTip(
                    "Customize Print Side, Pages per Side, Print Type, or Price for this PDF"
                )
            gear_btn.clicked.connect(
                lambda _checked=False, r=row_idx: self.open_pdf_settings_dialog(r)
            )
            gear_wrap = QWidget()
            gear_lay = QHBoxLayout(gear_wrap)
            gear_lay.setContentsMargins(0, 0, 0, 0)
            gear_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
            gear_lay.addWidget(gear_btn)
            self.pdf_table.setCellWidget(row_idx, 7, gear_wrap)

        self._sync_selection_controls()

    def _toggle_all_checkboxes(self, checked: bool) -> None:
        for cb in self._row_checkboxes:
            cb.blockSignals(True)
            cb.setChecked(checked)
            cb.blockSignals(False)
        self._sync_selection_controls()

    def _sync_selection_controls(self) -> None:
        total = len(self._row_checkboxes)
        checked_count = sum(1 for cb in self._row_checkboxes if cb.isChecked())

        all_checked = total > 0 and checked_count == total
        self.header_view.set_header_checkbox_state(all_checked, total > 0)

        self.remove_selected_btn.setEnabled(checked_count > 0)
        if checked_count > 0:
            self.remove_selected_btn.setText(f" Remove Selected ({checked_count})")
        else:
            self.remove_selected_btn.setText(" Remove Selected")

    # ------------------------------------------------------------------
    # Print Options, Price Override, and Recalculation
    # ------------------------------------------------------------------
    def _on_print_option_changed(self) -> None:
        self._load_price_from_settings(clear_override=True)
        self._recalculate()

    def _on_pages_per_side_changed(self) -> None:
        self._recalculate()

    def _load_price_from_settings(self, clear_override: bool) -> None:
        options = self.current_options()
        saved_price = self._repository.get_price(options.print_side, options.print_type)
        self._saved_price_for_current_options = saved_price
        if clear_override:
            self._manual_price_override = False
            self._set_price_spin_silently(saved_price)
        self._update_override_indicator()

    def _set_price_spin_silently(self, value: float) -> None:
        self._updating_price_spin = True
        self.price_spin.setValue(value)
        self._updating_price_spin = False

    def _on_price_spin_changed(self, value: float) -> None:
        if self._updating_price_spin:
            return
        self._manual_price_override = abs(value - self._saved_price_for_current_options) > 1e-6
        self._update_override_indicator()
        self._recalculate()

    def clear_manual_price_override(self) -> None:
        self._manual_price_override = False
        self._set_price_spin_silently(self._saved_price_for_current_options)
        self._update_override_indicator()
        self._recalculate()

    def _update_override_indicator(self) -> None:
        self.override_bar.setVisible(self._manual_price_override)
        self.reset_price_link.setText(
            f"Use saved ({self._saved_price_for_current_options:.2f})"
        )

    def _recalculate(self) -> None:
        options = self.current_options()
        price_per_paper = self.price_spin.value()
        summary = calculate_summary(
            self._documents,
            options,
            price_per_paper,
            overrides=self._pdf_overrides,
        )
        self._last_summary = summary

        # Update dynamic table columns (Pages per Side & Paper Count)
        for row_idx, item in enumerate(summary.items):
            pps_cell = self.pdf_table.item(row_idx, 5)
            paper_cell = self.pdf_table.item(row_idx, 6)
            if pps_cell is not None:
                pps_cell.setText(str(item.pages_per_side))
            if paper_cell is not None:
                paper_cell.setText(str(item.paper_count))

        custom_count = sum(1 for item in summary.items if item.is_custom_options)
        self.custom_pdfs_bar.setVisible(custom_count > 0)
        if custom_count > 0:
            word = "PDF" if custom_count == 1 else "PDFs"
            self.custom_pdfs_badge.setText(f"{custom_count} {word} with custom options")

        # Update top badge and summary metrics
        self.total_files_badge.setText(f"Total Files: {summary.total_files}")
        self.summary_total_files.setText(f"{summary.total_files:,}")
        self.summary_total_pages.setText(f"{summary.total_pages:,}")
        self.summary_adjusted_pages.setText(f"{summary.total_adjusted_pages:,}")
        self.summary_pages_per_paper.setText(str(summary.pages_per_paper))

        page_word = "page" if options.pages_per_side == 1 else "pages"
        side_word = "side" if options.print_side.sides_count == 1 else "sides"
        self.summary_ppp_sublabel.setText(
            f"({options.pages_per_side} {page_word}/side × {options.print_side.sides_count} {side_word})"
        )

        self.summary_total_papers.setText(f"{summary.total_papers:,}")
        self.summary_total_cost.setText(f"{CURRENCY_CODE} {summary.total_cost:,.2f}")

        # Update live calculation example box
        sample_pages = 15
        sample_adj = adjust_page_count(sample_pages)
        sample_papers = calculate_paper_count(
            sample_pages, options.pages_per_side, options.print_side
        )
        denom = options.pages_per_side * options.print_side.sides_count
        expr = (
            f"{sample_adj} ÷ ({options.pages_per_side} × {options.print_side.sides_count})"
            if sample_adj % denom == 0
            else f"ceil({sample_adj} ÷ ({options.pages_per_side} × {options.print_side.sides_count}))"
        )
        self.example_title_label.setText(
            f"Example ({options.print_side.value}, {options.pages_per_side} "
            f"{'Page' if options.pages_per_side == 1 else 'Pages'} per Side):"
        )
        self.example_body_label.setText(
            f"{sample_pages} pages → {sample_adj} (even) → {expr} "
            f"= {sample_papers} {'paper' if sample_papers == 1 else 'papers'}"
        )
        self.state_changed.emit()

    # ------------------------------------------------------------------
    # Print Preview & Report Export
    # ------------------------------------------------------------------
    def create_print_dialog(self) -> PrintPreviewDialog:
        """Instantiate the Print Preview & Printer Options dialog for the current summary."""
        if self._last_summary is None:
            self._recalculate()
        assert self._last_summary is not None
        return PrintPreviewDialog(
            summary=self._last_summary,
            print_options=self.current_options(),
            manual_price_override=self._manual_price_override,
            parent=self,
        )

    def open_print_preview(self) -> None:
        """Launch the Print Preview dialog with full printer options."""
        if not self._documents:
            QMessageBox.information(
                self,
                "No Files Loaded",
                "Add at least one PDF file before printing or previewing a report.",
            )
            return

        dialog = self.create_print_dialog()
        if dialog.exec() == QDialog.DialogCode.Accepted and dialog.last_status_message:
            self.drop_hint_label.setText(dialog.last_status_message)

    def _build_report_html(self) -> str:
        assert self._last_summary is not None
        return build_report_html(
            self._last_summary,
            self.current_options(),
            render_options=ReportRenderOptions(
                manual_price_override=self._manual_price_override
            ),
        )

    def _export_report_pdf(self) -> None:
        default_name = f"Print_Report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
        save_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Print Report as PDF",
            default_name,
            "PDF Files (*.pdf)",
        )
        if not save_path:
            return
        if not save_path.lower().endswith(".pdf"):
            save_path += ".pdf"

        writer = QPdfWriter(save_path)
        writer.setTitle(f"{APP_NAME} - Print Summary Report")
        doc = QTextDocument()
        doc.setHtml(self._build_report_html())
        doc.print_(writer)

        self.drop_hint_label.setText(f"Report saved to {Path(save_path).name}")

    def _copy_summary_to_clipboard(self) -> None:
        assert self._last_summary is not None
        text = build_summary_text(
            self._last_summary,
            self.current_options(),
            manual_price_override=self._manual_price_override,
        )
        clipboard = QGuiApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(text)
            self.drop_hint_label.setText("Calculation summary copied to clipboard.")
