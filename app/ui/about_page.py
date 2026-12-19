"""About tab UI explaining calculation rules, features, and technology stack."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from app import APP_NAME, APP_VERSION
from app.ui import icons


class AboutPage(QWidget):
    """Informational page detailing formulas and application metadata."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(16)

        # Header
        header = QHBoxLayout()
        header.setSpacing(12)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(icons.pixmap_printer("#1e293b", 34))
        icon_lbl.setFixedSize(38, 38)
        icon_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header.addWidget(icon_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel(f"About {APP_NAME}")
        title.setObjectName("PageTitle")
        subtitle = QLabel(f"Version {APP_VERSION} — Desktop utility for PDF paper usage & printing cost")
        subtitle.setObjectName("PageSubtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)
        header.addLayout(title_col)
        header.addStretch()
        root.addLayout(header)

        # Calculation logic card
        formula_card = QFrame()
        formula_card.setProperty("class", "card")
        formula_layout = QVBoxLayout(formula_card)
        formula_layout.setContentsMargins(20, 18, 20, 18)
        formula_layout.setSpacing(10)

        f_title = QLabel("How Paper & Cost Are Calculated")
        f_title.setProperty("class", "card-title")
        formula_layout.addWidget(f_title)

        f_body = QLabel(
            "<p style='line-height: 1.6; color: #334155;'>"
            "Each PDF is calculated <b>individually</b> before summing the totals so separate "
            "documents are never treated as one continuous print job.</p>"
            "<ol style='line-height: 1.7; color: #1e293b;'>"
            "<li><b>Step 1 — Adjust odd page counts:</b> If a PDF has an odd number of pages <i>P</i>, "
            "it is adjusted to <i>P + 1</i>. Even page counts remain unchanged.</li>"
            "<li><b>Step 2 — Calculate sheets per PDF:</b> "
            "<code>PaperCount = ceil(P_adjusted ÷ (PagesPerSide × Sides))</code></li>"
            "<li><b>Step 3 — Sum papers &amp; compute cost:</b> "
            "<code>TotalCost = TotalPapers × PricePerPaper</code> (in LKR).</li>"
            "</ol>"
            "<p style='color: #475569;'><b>Example:</b> A 15-page PDF printed Double-Sided at 2 pages/side "
            "adjusts to 16 pages → <code>16 ÷ (2 × 2) = 4 papers</code>.</p>"
        )
        f_body.setWordWrap(True)
        formula_layout.addWidget(f_body)
        root.addWidget(formula_card)

        # Technology stack card
        stack_card = QFrame()
        stack_card.setProperty("class", "card")
        stack_layout = QVBoxLayout(stack_card)
        stack_layout.setContentsMargins(20, 18, 20, 18)
        stack_layout.setSpacing(10)

        s_title = QLabel("Technology Stack & Storage")
        s_title.setProperty("class", "card-title")
        stack_layout.addWidget(s_title)

        s_body = QLabel(
            "<ul style='line-height: 1.7; color: #334155;'>"
            "<li><b>Desktop GUI:</b> PySide6 (Qt 6)</li>"
            "<li><b>PDF Page Counting:</b> pypdf</li>"
            "<li><b>Settings Persistence:</b> SQLite (configured prices are remembered across restarts)</li>"
            "<li><b>Packaging:</b> PyInstaller Windows executable support</li>"
            "</ul>"
        )
        s_body.setWordWrap(True)
        stack_layout.addWidget(s_body)
        root.addWidget(stack_card)

        root.addStretch()
