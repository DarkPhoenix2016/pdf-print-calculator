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
from app.ui import icons
from app.ui.about_page import AboutPage
from app.ui.calculate_page import CalculatePage
from app.ui.settings_page import PriceSettingsPage


class MainWindow(QMainWindow):
    """Top-level window hosting Calculate, Price Settings, and About tabs."""

    def __init__(
        self,
        repository: PriceSettingsRepository | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._repository = repository if repository is not None else PriceSettingsRepository()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(icons.icon_printer("#2563eb", 32))
        self.resize(1260, 760)
        self.setMinimumSize(1040, 660)

        self._nav_buttons: list[tuple[QPushButton, object]] = []
        self._build_ui()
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
        self.settings_page = PriceSettingsPage(self._repository)
        self.about_page = AboutPage()

        self.settings_page.prices_changed.connect(
            self.calculate_page.on_settings_prices_updated
        )

        self.stack.addWidget(self.calculate_page)
        self.stack.addWidget(self.settings_page)
        self.stack.addWidget(self.about_page)

        root_layout.addWidget(self.stack, stretch=1)

    def _build_sidebar(self) -> QFrame:
        sidebar = QFrame()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(196)

        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(12, 22, 12, 22)
        layout.setSpacing(6)

        nav_items = [
            ("Calculate", icons.icon_calculator),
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
