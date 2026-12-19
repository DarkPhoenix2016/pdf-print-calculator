"""Price Settings tab UI: manage print types and configure per-paper prices in SQLite."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app import CURRENCY_CODE
from app.database import PriceSettingsRepository
from app.models import DEFAULT_PRICES, PrintSide
from app.ui import icons


class AddPrintTypeDialog(QDialog):
    """Modal dialog for creating a new custom print type and its Single/Double prices."""

    def __init__(
        self,
        existing_names: list[str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._existing_lower = {name.lower() for name in existing_names}
        self.setWindowTitle("Add New Print Type")
        self.setModal(True)
        self.setMinimumWidth(420)
        self._build_ui()

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 20, 22, 20)
        layout.setSpacing(14)

        title = QLabel("Add New Print Type")
        title.setProperty("class", "card-title")
        subtitle = QLabel(
            "Create a custom print type and set its initial Single Side and Double Side prices."
        )
        subtitle.setProperty("class", "section-subtitle")
        subtitle.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(subtitle)

        # Print type name
        name_lbl = QLabel("Print Type Name")
        name_lbl.setProperty("class", "field-label")
        self.name_input = QLineEdit()
        self.name_input.setMaxLength(60)
        self.name_input.setPlaceholderText("e.g. Color - Glossy, Photo Paper, Draft B&W")
        self.name_input.textChanged.connect(lambda: self.error_label.setText(""))
        layout.addWidget(name_lbl)
        layout.addWidget(self.name_input)

        # Initial prices side by side
        prices_row = QHBoxLayout()
        prices_row.setSpacing(12)

        single_col = QVBoxLayout()
        single_col.setSpacing(6)
        single_lbl = QLabel(f"Single Side ({CURRENCY_CODE})")
        single_lbl.setProperty("class", "field-label")
        self.single_price_spin = QDoubleSpinBox()
        self.single_price_spin.setRange(0.00, 999999.99)
        self.single_price_spin.setDecimals(2)
        self.single_price_spin.setSingleStep(1.00)
        self.single_price_spin.setValue(20.00)
        self.single_price_spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        single_col.addWidget(single_lbl)
        single_col.addWidget(self.single_price_spin)

        double_col = QVBoxLayout()
        double_col.setSpacing(6)
        double_lbl = QLabel(f"Double Side ({CURRENCY_CODE})")
        double_lbl.setProperty("class", "field-label")
        self.double_price_spin = QDoubleSpinBox()
        self.double_price_spin.setRange(0.00, 999999.99)
        self.double_price_spin.setDecimals(2)
        self.double_price_spin.setSingleStep(1.00)
        self.double_price_spin.setValue(18.00)
        self.double_price_spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        double_col.addWidget(double_lbl)
        double_col.addWidget(self.double_price_spin)

        prices_row.addLayout(single_col, stretch=1)
        prices_row.addLayout(double_col, stretch=1)
        layout.addLayout(prices_row)

        self.error_label = QLabel("")
        self.error_label.setStyleSheet("color: #dc2626; font-size: 12px; font-weight: 500;")
        self.error_label.setWordWrap(True)
        layout.addWidget(self.error_label)

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        btn_row.addStretch()

        cancel_btn = QPushButton(" Cancel")
        cancel_btn.setProperty("class", "secondary-btn")
        cancel_btn.setIcon(icons.icon_close("#334155", 14))
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)

        create_btn = QPushButton(" Add Print Type")
        create_btn.setProperty("class", "primary-btn")
        create_btn.setIcon(icons.icon_plus("#ffffff", 15))
        create_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        create_btn.setDefault(True)
        create_btn.clicked.connect(self._validate_and_accept)

        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(create_btn)
        layout.addLayout(btn_row)

        self.name_input.setFocus()

    def _validate_and_accept(self) -> None:
        cleaned = " ".join(self.name_input.text().strip().split())
        if not cleaned:
            self.error_label.setText("Please enter a print type name.")
            self.name_input.setFocus()
            return
        if cleaned.lower() in self._existing_lower:
            self.error_label.setText(f"'{cleaned}' already exists. Choose a different name.")
            self.name_input.setFocus()
            self.name_input.selectAll()
            return
        self.accept()

    def values(self) -> tuple[str, float, float]:
        cleaned = " ".join(self.name_input.text().strip().split())
        return (
            cleaned,
            self.single_price_spin.value(),
            self.double_price_spin.value(),
        )


class PriceSettingsPage(QWidget):
    """Tab for creating print types and viewing/editing printing prices per paper."""

    prices_changed = Signal()

    def __init__(
        self,
        repository: PriceSettingsRepository,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._repository = repository
        self._combinations: list[tuple[PrintSide, str]] = []
        self._build_ui()
        self.refresh_all()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(16)

        # Header
        header = QHBoxLayout()
        header.setSpacing(12)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(icons.pixmap_coins("#1e293b", 32))
        icon_lbl.setFixedSize(36, 36)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header.addWidget(icon_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("Price Settings")
        title.setObjectName("PageTitle")
        subtitle = QLabel(
            "Configure price per paper based on Print Side and Print Type, or create new custom print types."
        )
        subtitle.setObjectName("PageSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header.addLayout(title_col)
        header.addStretch()

        self.add_print_type_btn = QPushButton(" Add Print Type")
        self.add_print_type_btn.setProperty("class", "primary-btn")
        self.add_print_type_btn.setIcon(icons.icon_plus("#ffffff", 15))
        self.add_print_type_btn.setIconSize(QSize(15, 15))
        self.add_print_type_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_print_type_btn.clicked.connect(self.open_add_print_type_dialog)

        self.reset_all_btn = QPushButton(" Reset Defaults")
        self.reset_all_btn.setProperty("class", "secondary-btn")
        self.reset_all_btn.setIcon(icons.icon_refresh("#1e293b", 15))
        self.reset_all_btn.setIconSize(QSize(15, 15))
        self.reset_all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.reset_all_btn.clicked.connect(self._on_reset_all_clicked)

        header.addWidget(self.add_print_type_btn)
        header.addWidget(self.reset_all_btn)

        root.addLayout(header)

        # Main Card containing Price Table + Edit Price Panel
        card = QFrame()
        card.setProperty("class", "card")
        card_layout = QHBoxLayout(card)
        card_layout.setContentsMargins(20, 20, 20, 20)
        card_layout.setSpacing(20)

        # Left side: Price Table
        table_col = QVBoxLayout()
        table_col.setSpacing(10)

        table_header_row = QHBoxLayout()
        table_heading = QLabel("Configured Prices")
        table_heading.setProperty("class", "card-title")
        self.type_count_label = QLabel("")
        self.type_count_label.setStyleSheet("color: #64748b; font-size: 12.5px; font-weight: 500;")
        table_header_row.addWidget(table_heading)
        table_header_row.addStretch()
        table_header_row.addWidget(self.type_count_label)
        table_col.addLayout(table_header_row)

        self.price_table = QTableWidget(0, 4)
        self.price_table.setHorizontalHeaderLabels(
            [
                "Print Side",
                "Print Type",
                f"Price per Paper ({CURRENCY_CODE})",
                "Actions",
            ]
        )
        self.price_table.verticalHeader().setVisible(False)
        self.price_table.setAlternatingRowColors(True)
        self.price_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.price_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.price_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.price_table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.price_table.setShowGrid(False)
        self.price_table.setIconSize(QSize(18, 18))
        self.price_table.cellDoubleClicked.connect(self._on_row_double_clicked)

        hdr = self.price_table.horizontalHeader()
        hdr.setMinimumHeight(40)
        hdr.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        hdr.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        hdr.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        hdr.setSectionResizeMode(3, QHeaderView.ResizeMode.Fixed)
        self.price_table.setColumnWidth(2, 160)
        self.price_table.setColumnWidth(3, 108)

        table_col.addWidget(self.price_table, stretch=1)

        db_hint = QLabel(f"Settings database: {self._repository.db_path}")
        db_hint.setStyleSheet("color: #64748b; font-size: 11.5px;")
        db_hint.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        table_col.addWidget(db_hint)

        card_layout.addLayout(table_col, stretch=7)

        # Right side: Edit Price Panel
        editor_panel = QFrame()
        editor_panel.setObjectName("EditPricePanel")
        editor_panel.setMinimumWidth(290)
        editor_panel.setMaximumWidth(360)

        editor_layout = QVBoxLayout(editor_panel)
        editor_layout.setContentsMargins(18, 18, 18, 18)
        editor_layout.setSpacing(14)

        editor_title = QLabel("Edit Price")
        editor_title.setProperty("class", "card-title")
        editor_sub = QLabel(
            "Select any combination below or click the edit button in the table."
        )
        editor_sub.setProperty("class", "section-subtitle")
        editor_sub.setWordWrap(True)
        editor_layout.addWidget(editor_title)
        editor_layout.addWidget(editor_sub)

        # Print Side field
        side_lbl = QLabel("Print Side")
        side_lbl.setProperty("class", "field-label")
        self.editor_side_combo = QComboBox()
        for side in PrintSide:
            self.editor_side_combo.addItem(side.display_label, side.value)
        self.editor_side_combo.currentIndexChanged.connect(
            self._sync_editor_from_selection
        )
        editor_layout.addWidget(side_lbl)
        editor_layout.addWidget(self.editor_side_combo)

        # Print Type field
        type_lbl = QLabel("Print Type")
        type_lbl.setProperty("class", "field-label")
        self.editor_type_combo = QComboBox()
        self.editor_type_combo.setIconSize(QSize(16, 16))
        self.editor_type_combo.currentIndexChanged.connect(
            self._sync_editor_from_selection
        )
        editor_layout.addWidget(type_lbl)
        editor_layout.addWidget(self.editor_type_combo)

        # Price per Paper field
        price_lbl = QLabel(f"Price per Paper ({CURRENCY_CODE})")
        price_lbl.setProperty("class", "field-label")
        self.editor_price_spin = QDoubleSpinBox()
        self.editor_price_spin.setRange(0.00, 999999.99)
        self.editor_price_spin.setDecimals(2)
        self.editor_price_spin.setSingleStep(1.00)
        self.editor_price_spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        editor_layout.addWidget(price_lbl)
        editor_layout.addWidget(self.editor_price_spin)

        self.default_hint_label = QLabel()
        self.default_hint_label.setStyleSheet("color: #64748b; font-size: 12px;")
        editor_layout.addWidget(self.default_hint_label)

        # Save / Cancel buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.save_btn = QPushButton(" Save")
        self.save_btn.setProperty("class", "primary-btn")
        self.save_btn.setIcon(icons.icon_save("#ffffff", 15))
        self.save_btn.setIconSize(QSize(15, 15))
        self.save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.save_btn.clicked.connect(self.save_current_editor_price)

        self.cancel_btn = QPushButton(" Cancel")
        self.cancel_btn.setProperty("class", "secondary-btn")
        self.cancel_btn.setIcon(icons.icon_close("#334155", 14))
        self.cancel_btn.setIconSize(QSize(14, 14))
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self._sync_editor_from_selection)

        btn_row.addWidget(self.save_btn, stretch=1)
        btn_row.addWidget(self.cancel_btn, stretch=1)
        editor_layout.addLayout(btn_row)

        self.status_toast = QLabel("")
        self.status_toast.setObjectName("StatusToast")
        self.status_toast.setWordWrap(True)
        editor_layout.addWidget(self.status_toast)

        editor_layout.addStretch()
        card_layout.addWidget(editor_panel, stretch=3)

        root.addWidget(card, stretch=1)

    # ------------------------------------------------------------------
    # Creating / Deleting Custom Print Types
    # ------------------------------------------------------------------
    def open_add_print_type_dialog(self) -> None:
        dialog = AddPrintTypeDialog(self._repository.get_print_types(), parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        name, single_price, double_price = dialog.values()
        try:
            self.add_new_print_type(name, single_price, double_price)
        except ValueError as exc:
            QMessageBox.warning(self, "Unable to Add Print Type", str(exc))

    def add_new_print_type(
        self,
        name: str,
        single_side_price: float,
        double_side_price: float,
    ) -> str:
        created = self._repository.add_print_type(
            name,
            single_side_price=single_side_price,
            double_side_price=double_side_price,
        )
        self.refresh_all(select_combo=(PrintSide.SINGLE, created))
        self.prices_changed.emit()
        self._show_toast(
            f"Added '{created}' (Single: {CURRENCY_CODE} {single_side_price:,.2f}, "
            f"Double: {CURRENCY_CODE} {double_side_price:,.2f})"
        )
        return created

    def delete_custom_print_type(self, print_type: str, confirm: bool = True) -> bool:
        if confirm:
            reply = QMessageBox.question(
                self,
                "Delete Print Type",
                f"Delete custom print type '{print_type}'?\n\n"
                "Both its Single Side and Double Side price settings will be removed.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return False

        self._repository.delete_print_type(print_type)
        self.refresh_all()
        self.prices_changed.emit()
        self._show_toast(f"Deleted custom print type '{print_type}'.")
        return True

    # ------------------------------------------------------------------
    # Table & Editor Sync
    # ------------------------------------------------------------------
    def refresh_all(
        self, select_combo: tuple[PrintSide, str] | None = None
    ) -> None:
        self.refresh_table()
        self._populate_editor_print_types(
            preferred=select_combo[1] if select_combo else None
        )
        if select_combo is not None:
            side, pt = select_combo
            self.select_for_editing(side, pt)
        else:
            self._sync_editor_from_selection()

    def _populate_editor_print_types(self, preferred: str | None = None) -> None:
        previous = self.editor_type_combo.currentData()
        target = preferred if preferred is not None else previous

        self.editor_type_combo.blockSignals(True)
        self.editor_type_combo.clear()
        for pt_name in self._repository.get_print_types():
            self.editor_type_combo.addItem(
                icons.icon_print_type(pt_name, 16),
                pt_name,
                pt_name,
            )
        idx = self.editor_type_combo.findData(target) if target else -1
        if idx < 0 and self.editor_type_combo.count() > 0:
            idx = 0
        if idx >= 0:
            self.editor_type_combo.setCurrentIndex(idx)
        self.editor_type_combo.blockSignals(False)

    def refresh_table(self) -> None:
        print_types = self._repository.get_print_types()
        self._combinations = self._repository.get_price_combinations()
        prices = self._repository.get_all_prices()

        self.type_count_label.setText(
            f"{len(print_types)} Print Types • {len(self._combinations)} Price Rules"
        )
        self.price_table.clearContents()
        self.price_table.setRowCount(0)
        self.price_table.setRowCount(len(self._combinations))

        for row_idx, (side, print_type) in enumerate(self._combinations):
            self.price_table.setRowHeight(row_idx, 46)
            price = prices[(side, print_type)]
            is_default = self._repository.is_default_print_type(print_type)

            side_item = QTableWidgetItem(side.value)
            side_item.setTextAlignment(
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
            )
            self.price_table.setItem(row_idx, 0, side_item)

            display_type = print_type if is_default else f"{print_type}  (Custom)"
            type_item = QTableWidgetItem(
                icons.icon_print_type(print_type, 18),
                display_type,
            )
            type_item.setTextAlignment(
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft
            )
            self.price_table.setItem(row_idx, 1, type_item)

            price_item = QTableWidgetItem(f"{price:,.2f}")
            price_item.setTextAlignment(
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight
            )
            font = price_item.font()
            font.setBold(True)
            price_item.setFont(font)
            self.price_table.setItem(row_idx, 2, price_item)

            # Action buttons (Edit + Reset for built-in OR Delete for custom)
            action_cell = QWidget()
            action_layout = QHBoxLayout(action_cell)
            action_layout.setContentsMargins(6, 0, 6, 0)
            action_layout.setSpacing(8)
            action_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

            edit_btn = QPushButton()
            edit_btn.setProperty("class", "icon-action-btn")
            edit_btn.setIcon(icons.icon_edit("#2563eb", 15))
            edit_btn.setIconSize(QSize(15, 15))
            edit_btn.setToolTip(f"Edit price for {side.value} • {print_type}")
            edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            edit_btn.clicked.connect(
                lambda _checked=False, s=side, t=print_type: self.select_for_editing(s, t)
            )
            action_layout.addWidget(edit_btn)

            if is_default:
                reset_btn = QPushButton()
                reset_btn.setProperty("class", "icon-reset-btn")
                reset_btn.setIcon(icons.icon_refresh("#dc2626", 14))
                reset_btn.setIconSize(QSize(14, 14))
                default_val = DEFAULT_PRICES[(side, print_type)]
                reset_btn.setToolTip(
                    f"Reset to default example price ({CURRENCY_CODE} {default_val:.2f})"
                )
                reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                reset_btn.clicked.connect(
                    lambda _checked=False, s=side, t=print_type: self._reset_single_price(
                        s, t
                    )
                )
                action_layout.addWidget(reset_btn)
            else:
                delete_btn = QPushButton()
                delete_btn.setProperty("class", "icon-reset-btn")
                delete_btn.setIcon(icons.icon_trash("#dc2626", 14))
                delete_btn.setIconSize(QSize(14, 14))
                delete_btn.setToolTip(f"Delete custom print type '{print_type}'")
                delete_btn.setCursor(Qt.CursorShape.PointingHandCursor)
                delete_btn.clicked.connect(
                    lambda _checked=False, t=print_type: self.delete_custom_print_type(
                        t, confirm=True
                    )
                )
                action_layout.addWidget(delete_btn)

            self.price_table.setCellWidget(row_idx, 3, action_cell)

    def select_for_editing(self, print_side: PrintSide, print_type: str) -> None:
        self.editor_side_combo.blockSignals(True)
        self.editor_type_combo.blockSignals(True)
        self.editor_side_combo.setCurrentIndex(
            self.editor_side_combo.findData(print_side.value)
        )
        type_idx = self.editor_type_combo.findData(print_type)
        if type_idx >= 0:
            self.editor_type_combo.setCurrentIndex(type_idx)
        self.editor_side_combo.blockSignals(False)
        self.editor_type_combo.blockSignals(False)

        self._sync_editor_from_selection()
        self.editor_price_spin.setFocus()
        self.editor_price_spin.selectAll()

    def _on_row_double_clicked(self, row: int, _col: int) -> None:
        if 0 <= row < len(self._combinations):
            side, print_type = self._combinations[row]
            self.select_for_editing(side, print_type)

    def _sync_editor_from_selection(self) -> None:
        if self.editor_type_combo.count() == 0:
            return
        side = PrintSide(self.editor_side_combo.currentData())
        print_type = str(self.editor_type_combo.currentData())
        current_price = self._repository.get_price(side, print_type)

        self.editor_price_spin.setValue(current_price)
        if (side, print_type) in DEFAULT_PRICES:
            default_price = DEFAULT_PRICES[(side, print_type)]
            self.default_hint_label.setText(
                f"Default example price: {CURRENCY_CODE} {default_price:.2f}"
            )
        else:
            self.default_hint_label.setText("Custom print type (saved in SQLite)")

        combo = (side, print_type)
        if combo in self._combinations:
            self.price_table.selectRow(self._combinations.index(combo))

    def save_current_editor_price(self) -> None:
        if self.editor_type_combo.count() == 0:
            return
        side = PrintSide(self.editor_side_combo.currentData())
        print_type = str(self.editor_type_combo.currentData())
        new_price = self.editor_price_spin.value()

        saved = self._repository.set_price(side, print_type, new_price)
        self.refresh_table()
        self._sync_editor_from_selection()
        self.prices_changed.emit()
        self._show_toast(
            f"Saved {side.value} • {print_type}: {CURRENCY_CODE} {saved:,.2f}"
        )

    def _reset_single_price(self, side: PrintSide, print_type: str) -> None:
        restored = self._repository.reset_price(side, print_type)
        self.refresh_table()
        self._sync_editor_from_selection()
        self.prices_changed.emit()
        self._show_toast(
            f"Reset {side.value} • {print_type} to {CURRENCY_CODE} {restored:,.2f}"
        )

    def _on_reset_all_clicked(self) -> None:
        reply = QMessageBox.question(
            self,
            "Reset Default Prices",
            "Reset all built-in printing combinations back to their default example prices?\n"
            "(Custom print types will not be removed.)",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        self._repository.reset_all_prices()
        self.refresh_table()
        self._sync_editor_from_selection()
        self.prices_changed.emit()
        self._show_toast("Built-in prices reset to default values.")

    def _show_toast(self, message: str) -> None:
        self.status_toast.setText(message)
        QTimer.singleShot(4000, lambda: self._clear_toast_if_unchanged(message))

    def _clear_toast_if_unchanged(self, expected: str) -> None:
        if self.status_toast.text() == expected:
            self.status_toast.setText("")
