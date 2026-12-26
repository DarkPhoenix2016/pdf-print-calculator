"""Main application window with dark sidebar navigation and stacked pages."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app import APP_NAME, APP_VERSION
from app.database import PriceSettingsRepository
from app.models import PdfDocument, PdfPrintOverride, PrintOptions
from app.ui import icons
from app.ui.about_page import AboutPage
from app.ui.batch_print_page import BatchPrintPage
from app.ui.calculate_page import CalculatePage
from app.ui.settings_page import PriceSettingsPage


class MainWindow(QMainWindow):
    """Top-level window hosting Calculate, Batch Print, Price Settings, and About tabs."""

    def __init__(
        self,
        repository: PriceSettingsRepository | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._repository = repository if repository is not None else PriceSettingsRepository()
        self._syncing_pages = False
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icons.icon_printer("#2563eb", 32))
        self.resize(1260, 760)
        self.setMinimumSize(1040, 660)

        self._nav_buttons: list[tuple[QPushButton, object]] = []
        self._build_ui()
        self._sync_calculate_to_batch()
        self.switch_page(0)

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)

        root_layout = QHBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Left dark sidebar
        sidebar = self._build_sidebar()
        root_layout.addWidget(sidebar)

        # Right stacked content area
        self.stack = QStackedWidget()
        self.calculate_page = CalculatePage(self._repository)
        self.batch_print_page = BatchPrintPage(self._repository)
        self.settings_page = PriceSettingsPage(self._repository)
        self.about_page = AboutPage()

        self.settings_page.prices_changed.connect(
            self.calculate_page.on_settings_prices_updated
        )
        self.calculate_page.state_changed.connect(self._sync_calculate_to_batch)
        self.calculate_page.batch_print_requested.connect(self._open_batch_print_tab)
        self.batch_print_page.documents_modified.connect(self._sync_batch_to_calculate)
        self.batch_print_page.overrides_modified.connect(
            self._sync_batch_overrides_to_calculate
        )
        self.batch_print_page.main_options_modified.connect(
            self._sync_batch_main_options_to_calculate
        )

        self.stack.addWidget(self.calculate_page)
        self.stack.addWidget(self.batch_print_page)
        self.stack.addWidget(self.settings_page)
        self.stack.addWidget(self.about_page)

        root_layout.addWidget(self.stack, stretch=1)

    def _sync_calculate_to_batch(self) -> None:
        if self._syncing_pages:
            return
        self._syncing_pages = True
        try:
            self.batch_print_page.sync_from_calculate(
                documents=self.calculate_page.documents,
                options=self.calculate_page.current_options(),
                price_per_paper=self.calculate_page.price_spin.value(),
                manual_price_override=self.calculate_page.is_manual_price_override,
                overrides=self.calculate_page.pdf_overrides,
            )
        finally:
            self._syncing_pages = False

    def _sync_batch_to_calculate(self, documents: list[PdfDocument]) -> None:
        if self._syncing_pages:
            return
        self._syncing_pages = True
        try:
            self.calculate_page.set_documents_from_sync(documents)
        finally:
            self._syncing_pages = False

    def _sync_batch_overrides_to_calculate(
        self, overrides: dict[str, PdfPrintOverride]
    ) -> None:
        if self._syncing_pages:
            return
        self._syncing_pages = True
        try:
            self.calculate_page.set_overrides_from_sync(overrides)
        finally:
            self._syncing_pages = False

    def _sync_batch_main_options_to_calculate(self, options: PrintOptions) -> None:
        if self._syncing_pages:
            return
        self._syncing_pages = True
        try:
            calc = self.calculate_page
            s_idx = calc.print_side_combo.findData(options.print_side.value)
            if s_idx >= 0:
                calc.print_side_combo.setCurrentIndex(s_idx)
            p_idx = calc.pages_per_side_combo.findData(options.pages_per_side)
            if p_idx >= 0:
                calc.pages_per_side_combo.setCurrentIndex(p_idx)
            t_idx = calc.print_type_combo.findData(options.print_type)
            if t_idx >= 0:
                calc.print_type_combo.setCurrentIndex(t_idx)
        finally:
            self._syncing_pages = False

    def _open_batch_print_tab(self) -> None:
        self._sync_calculate_to_batch()
        self.switch_page(1)

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(196)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 22, 12, 22)
        layout.setSpacing(6)

        nav_items = [
            ("Calculate", icons.icon_calculator),
            ("Batch Print", icons.icon_batch_print),
            ("Price Settings", icons.icon_coins),
            ("About", icons.icon_info),
        ]

        for idx, (label, icon_factory) in enumerate(nav_items):
            btn = QPushButton(f"  {label}")
            btn.setProperty("class", "nav-btn")
            btn.setProperty("active", False)
            btn.setIconSize(QSize(18, 18))
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, page_idx=idx: self.switch_page(page_idx))
            layout.addWidget(btn)
            self._nav_buttons.append((btn, icon_factory))

        layout.addStretch()

        # Bottom branding matching mockup
        brand_icon = QLabel()
        brand_icon.setPixmap(icons.pixmap_printer("#94a3b8", 44))
        brand_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)

        brand_title = QLabel("PDF Print\nCalculator")
        brand_title.setObjectName("SidebarTitle")
        brand_title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        brand_version = QLabel(f"v{APP_VERSION}")
        brand_version.setObjectName("SidebarVersion")
        brand_version.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(brand_icon)
        layout.addSpacing(4)
        layout.addWidget(brand_title)
        layout.addWidget(brand_version)

        return sidebar

    def switch_page(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        for idx, (btn, icon_factory) in enumerate(self._nav_buttons):
            is_active = idx == index
            btn.setProperty("active", is_active)
            btn.setIcon(icon_factory("#ffffff" if is_active else "#cbd5e1", 18))
            btn.style().unpolish(btn)
            btn.style().polish(btn)
            btn.update()
