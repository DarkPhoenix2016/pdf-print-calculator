"""Per-PDF Print Settings dialog shared by Calculate and Batch Print tabs."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app import CURRENCY_CODE
from app.calculator import adjust_page_count, calculate_paper_count, calculate_total_cost
from app.database import PriceSettingsRepository
from app.models import (
    DEFAULT_PRINT_TYPE,
    PAGES_PER_SIDE_OPTIONS,
    PdfDocument,
    PdfPrintOverride,
    PrintOptions,
    PrintSide,
)
from app.ui import icons


class PdfOptionsDialog(QDialog):
    """Compact modal to customize Print Side, Pages per Side, Print Type, and Price for one PDF."""

    def __init__(
        self,
        document: PdfDocument,
        repository: PriceSettingsRepository,
        default_options: PrintOptions,
        default_price: float,
        current_override: PdfPrintOverride | None = None,
        copies: int = 1,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"PDF Print Settings — {document.file_name}")
        self.setModal(True)
        self.setMinimumWidth(420)

        self._document = document
        self._repository = repository
        self._default_options = default_options
        self._default_price = default_price
        self._copies = max(1, copies)
        self._reset_requested = False
        self._updating_price = False
        self._manual_price = (
            current_override.manual_price_override
            if current_override is not None
            else False
        )
        self._saved_price = 0.0

        initial_side = (
            current_override.print_side
            if current_override is not None
            else default_options.print_side
        )
        initial_pps = (
            current_override.pages_per_side
            if current_override is not None
            else default_options.pages_per_side
        )
        initial_type = (
            current_override.print_type
            if current_override is not None
            else default_options.print_type
        )
        initial_price = (
            current_override.price_per_paper
            if current_override is not None
            else default_price
        )

        self._build_ui(
            initial_side=initial_side,
            initial_pps=initial_pps,
            initial_type=initial_type,
            initial_price=initial_price,
            has_existing_override=current_override is not None,
        )
        self._update_estimate()

    def _build_ui(
        self,
        initial_side: PrintSide,
        initial_pps: int,
        initial_type: str,
        initial_price: float,
        has_existing_override: bool,
    ) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(14)

        # Header showing PDF badge + file name + page count
        head = QHBoxLayout()
        head.setSpacing(10)

        badge = QLabel()
        badge.setPixmap(icons.icon_pdf_badge(28).pixmap(28, 28))
        badge.setFixedSize(30, 30)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        name_lbl = QLabel(self._document.file_name)
        name_lbl.setStyleSheet("font-size: 14px; font-weight: 700; color: #0f172a;")
        sub_lbl = QLabel(
            f"{self._document.page_count} pages • "
            + (
                "Currently using custom settings"
                if has_existing_override
                else "Currently inheriting main interface options"
            )
        )
        sub_lbl.setStyleSheet("font-size: 12px; color: #64748b;")
        title_col.addWidget(name_lbl)
        title_col.addWidget(sub_lbl)

        head.addWidget(badge)
        head.addLayout(title_col, stretch=1)
        root.addLayout(head)

        # Options form
        form = QFormLayout()
        form.setSpacing(10)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self.print_side_combo = QComboBox()
        for side in PrintSide:
            self.print_side_combo.addItem(side.display_label, side.value)
        s_idx = self.print_side_combo.findData(initial_side.value)
        if s_idx >= 0:
            self.print_side_combo.setCurrentIndex(s_idx)
        self.print_side_combo.currentIndexChanged.connect(self._on_option_changed)
        form.addRow("Print Side:", self.print_side_combo)

        self.pages_per_side_combo = QComboBox()
        for count in PAGES_PER_SIDE_OPTIONS:
            suffix = "Page per Side" if count == 1 else "Pages per Side"
            self.pages_per_side_combo.addItem(f"{count} {suffix}", count)
        p_idx = self.pages_per_side_combo.findData(initial_pps)
        if p_idx >= 0:
            self.pages_per_side_combo.setCurrentIndex(p_idx)
        self.pages_per_side_combo.currentIndexChanged.connect(self._update_estimate)
        form.addRow("Pages per Side:", self.pages_per_side_combo)

        self.print_type_combo = QComboBox()
        self.print_type_combo.setIconSize(QSize(16, 16))
        for pt_name in self._repository.get_print_types():
            self.print_type_combo.addItem(icons.icon_print_type(pt_name, 16), pt_name, pt_name)
        t_idx = self.print_type_combo.findData(initial_type)
        if t_idx < 0:
            t_idx = self.print_type_combo.findData(DEFAULT_PRINT_TYPE)
        if t_idx >= 0:
            self.print_type_combo.setCurrentIndex(t_idx)
        self.print_type_combo.currentIndexChanged.connect(self._on_option_changed)
        form.addRow("Print Type:", self.print_type_combo)

        # Price per paper row with optional "Use saved" link
        price_wrap = QHBoxLayout()
        price_wrap.setSpacing(8)
        self.price_spin = QDoubleSpinBox()
        self.price_spin.setRange(0.00, 999999.99)
        self.price_spin.setDecimals(2)
        self.price_spin.setSingleStep(1.00)
        self.price_spin.setFixedWidth(110)
        self.price_spin.setAlignment(Qt.AlignmentFlag.AlignRight)

        self._saved_price = self._repository.get_price(initial_side, initial_type)
        self._set_price_silently(initial_price)
        self.price_spin.valueChanged.connect(self._on_price_changed)

        self.use_saved_btn = QPushButton(f"Use saved ({self._saved_price:.2f})")
        self.use_saved_btn.setProperty("class", "link-btn")
        self.use_saved_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.use_saved_btn.clicked.connect(self._restore_saved_price)
        self.use_saved_btn.setVisible(abs(initial_price - self._saved_price) > 1e-6)

        price_wrap.addWidget(self.price_spin)
        price_wrap.addWidget(self.use_saved_btn)
        price_wrap.addStretch()
        form.addRow(f"Price / Paper ({CURRENCY_CODE}):", price_wrap)

        root.addLayout(form)

        # Live estimate card
        est_box = QFrame()
        est_box.setStyleSheet(
            "QFrame { background: #eff6ff; border: 1px solid #bfdbfe; border-radius: 8px; }"
        )
        est_lay = QVBoxLayout(est_box)
        est_lay.setContentsMargins(12, 10, 12, 10)
        est_lay.setSpacing(2)

        est_title = QLabel("Live Calculation for This PDF")
        est_title.setStyleSheet("color: #1e40af; font-size: 11.5px; font-weight: 700; border: none;")
        self.estimate_label = QLabel()
        self.estimate_label.setStyleSheet("color: #0f172a; font-size: 12.5px; font-weight: 600; border: none;")
        self.estimate_label.setWordWrap(True)
        est_lay.addWidget(est_title)
        est_lay.addWidget(self.estimate_label)
        root.addWidget(est_box)

        # Footer buttons: Reset to Default (left) | Cancel + Apply (right)
        footer = QHBoxLayout()
        footer.setSpacing(8)

        self.reset_default_btn = QPushButton("Reset to Default")
        self.reset_default_btn.setProperty("class", "danger-outline-btn")
        self.reset_default_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_default_btn.setEnabled(has_existing_override)
        self.reset_default_btn.clicked.connect(self._on_reset_clicked)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setProperty("class", "secondary-btn")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self.reject)

        self.apply_btn = QPushButton("Apply")
        self.apply_btn.setProperty("class", "primary-btn")
        self.apply_btn.setDefault(True)
        self.apply_btn.setMinimumWidth(90)
        self.apply_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.apply_btn.clicked.connect(self.accept)

        footer.addWidget(self.reset_default_btn)
        footer.addStretch()
        footer.addWidget(self.cancel_btn)
        footer.addWidget(self.apply_btn)
        root.addLayout(footer)

    def _set_price_silently(self, value: float) -> None:
        self._updating_price = True
        self.price_spin.setValue(value)
        self._updating_price = False

    def _on_option_changed(self) -> None:
        side = PrintSide(self.print_side_combo.currentData())
        pt = str(self.print_type_combo.currentData() or DEFAULT_PRINT_TYPE)
        self._saved_price = self._repository.get_price(side, pt)
        self._manual_price = False
        self._set_price_silently(self._saved_price)
        self.use_saved_btn.setText(f"Use saved ({self._saved_price:.2f})")
        self.use_saved_btn.setVisible(False)
        self._update_estimate()

    def _on_price_changed(self, value: float) -> None:
        if self._updating_price:
            return
        self._manual_price = abs(value - self._saved_price) > 1e-6
        self.use_saved_btn.setText(f"Use saved ({self._saved_price:.2f})")
        self.use_saved_btn.setVisible(self._manual_price)
        self._update_estimate()

    def _restore_saved_price(self) -> None:
        self._manual_price = False
        self._set_price_silently(self._saved_price)
        self.use_saved_btn.setVisible(False)
        self._update_estimate()

    def _update_estimate(self) -> None:
        side = PrintSide(self.print_side_combo.currentData())
        pps = int(self.pages_per_side_combo.currentData() or 1)
        price = self.price_spin.value()

        pages = self._document.page_count
        adj = adjust_page_count(pages)
        papers_per_copy = calculate_paper_count(pages, pps, side)
        total_papers = papers_per_copy * self._copies
        cost = calculate_total_cost(total_papers, price)

        copy_note = f" × {self._copies} copies = {total_papers} papers" if self._copies > 1 else ""
        self.estimate_label.setText(
            f"{pages} pages → {adj} (even) → {papers_per_copy} "
            f"{'paper' if papers_per_copy == 1 else 'papers'}{copy_note} "
            f"× {CURRENCY_CODE} {price:,.2f} = {CURRENCY_CODE} {cost:,.2f}"
        )

    def _on_reset_clicked(self) -> None:
        self._reset_requested = True
        self.accept()

    @property
    def reset_requested(self) -> bool:
        return self._reset_requested

    def build_override(self) -> PdfPrintOverride | None:
        """Return the configured PdfPrintOverride, or None if reset to default."""
        if self._reset_requested:
            return None
        return PdfPrintOverride(
            print_side=PrintSide(self.print_side_combo.currentData()),
            pages_per_side=int(self.pages_per_side_combo.currentData() or 1),
            print_type=str(self.print_type_combo.currentData() or DEFAULT_PRINT_TYPE),
            price_per_paper=self.price_spin.value(),
            manual_price_override=self._manual_price,
        )
