"""Application-wide Qt palette and stylesheet matching the modern desktop design."""

from PySide6.QtGui import QColor, QPalette


def build_light_palette() -> QPalette:
    """Force a clean light Fusion palette regardless of Windows dark/light mode."""
    palette = QPalette()
    palette.setColor(QPalette.ColorRole.Window, QColor("#f1f5f9"))
    palette.setColor(QPalette.ColorRole.WindowText, QColor("#0f172a"))
    palette.setColor(QPalette.ColorRole.Base, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.AlternateBase, QColor("#f8fafc"))
    palette.setColor(QPalette.ColorRole.ToolTipBase, QColor("#0f172a"))
    palette.setColor(QPalette.ColorRole.ToolTipText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.Text, QColor("#0f172a"))
    palette.setColor(QPalette.ColorRole.Button, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor("#0f172a"))
    palette.setColor(QPalette.ColorRole.BrightText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.Highlight, QColor("#2563eb"))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ColorRole.PlaceholderText, QColor("#94a3b8"))
    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.Text, QColor("#94a3b8")
    )
    palette.setColor(
        QPalette.ColorGroup.Disabled, QPalette.ColorRole.ButtonText, QColor("#94a3b8")
    )
    return palette


APP_STYLESHEET = """
QMainWindow {
    background-color: #f1f5f9;
}

QWidget {
    font-family: "Segoe UI", "Inter", "Arial", sans-serif;
    font-size: 13px;
    color: #0f172a;
}

/* ==================== Left Navigation Sidebar ==================== */
QFrame#Sidebar {
    background: qlineargradient(
        x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 #172136,
        stop: 1 #0f172a
    );
    border-right: 1px solid #1e293b;
}

QPushButton.nav-btn {
    background-color: transparent;
    color: #cbd5e1;
    border: none;
    border-radius: 8px;
    text-align: left;
    padding: 11px 14px;
    font-size: 13.5px;
    font-weight: 500;
}

QPushButton.nav-btn:hover {
    background-color: rgba(255, 255, 255, 0.08);
    color: #ffffff;
}

QPushButton.nav-btn[active="true"] {
    background-color: #2563eb;
    color: #ffffff;
    font-weight: 600;
}

QLabel#SidebarTitle {
    color: #e2e8f0;
    font-size: 13.5px;
    font-weight: 600;
}

QLabel#SidebarVersion {
    color: #94a3b8;
    font-size: 11.5px;
}

/* ==================== Header ==================== */
QLabel#PageTitle {
    font-size: 22px;
    font-weight: 700;
    color: #0f172a;
}

QLabel#PageSubtitle {
    font-size: 13px;
    color: #64748b;
}

/* ==================== Cards ==================== */
QFrame.card {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 12px;
}

QLabel.step-badge {
    background-color: #2563eb;
    color: #ffffff;
    font-size: 13px;
    font-weight: 700;
    border-radius: 13px;
    min-width: 26px;
    max-width: 26px;
    min-height: 26px;
    max-height: 26px;
}

QLabel.card-title {
    font-size: 16px;
    font-weight: 700;
    color: #0f172a;
}

QLabel.section-subtitle {
    font-size: 12.5px;
    color: #64748b;
}

QLabel.field-label {
    font-size: 12.5px;
    font-weight: 600;
    color: #334155;
}

/* ==================== Buttons ==================== */
QPushButton.primary-btn {
    background-color: #2563eb;
    color: #ffffff;
    border: 1px solid #2563eb;
    border-radius: 8px;
    padding: 8px 16px;
    font-size: 13px;
    font-weight: 600;
}

QPushButton.primary-btn:hover {
    background-color: #1d4ed8;
    border-color: #1d4ed8;
}

QPushButton.primary-btn:pressed {
    background-color: #1e40af;
}

QPushButton.primary-btn:disabled {
    background-color: #93c5fd;
    border-color: #93c5fd;
}

QPushButton.secondary-btn {
    background-color: #ffffff;
    color: #1e293b;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 8px 14px;
    font-size: 13px;
    font-weight: 500;
}

QPushButton.secondary-btn:hover {
    background-color: #f8fafc;
    border-color: #94a3b8;
}

QPushButton.secondary-btn:pressed {
    background-color: #f1f5f9;
}

QPushButton.danger-outline-btn {
    background-color: #ffffff;
    color: #dc2626;
    border: 1px solid #fca5a5;
    border-radius: 8px;
    padding: 8px 14px;
    font-size: 13px;
    font-weight: 500;
}

QPushButton.danger-outline-btn:hover {
    background-color: #fef2f2;
    border-color: #ef4444;
}

QPushButton.danger-outline-btn:disabled {
    color: #fca5a5;
    border-color: #fecaca;
    background-color: #ffffff;
}

QPushButton.icon-action-btn {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    padding: 4px;
    min-width: 28px;
    max-width: 28px;
    min-height: 28px;
    max-height: 28px;
}

QPushButton.icon-action-btn:hover {
    background-color: #eff6ff;
    border-color: #93c5fd;
}

QPushButton.icon-reset-btn {
    background-color: #ffffff;
    border: 1px solid #fecaca;
    border-radius: 6px;
    padding: 4px;
    min-width: 28px;
    max-width: 28px;
    min-height: 28px;
    max-height: 28px;
}

QPushButton.icon-reset-btn:hover {
    background-color: #fef2f2;
    border-color: #f87171;
}

QPushButton.link-btn {
    background-color: transparent;
    color: #2563eb;
    border: none;
    padding: 0px 4px;
    font-size: 11.5px;
    font-weight: 600;
    text-decoration: underline;
}

QPushButton.link-btn:hover {
    color: #1d4ed8;
}

/* ==================== Inputs, Combos & Checkboxes ==================== */
QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit {
    background-color: #ffffff;
    color: #0f172a;
    border: 1px solid #cbd5e1;
    border-radius: 8px;
    padding: 6px 10px;
    min-height: 22px;
    font-size: 13px;
}

QComboBox:hover, QSpinBox:hover, QDoubleSpinBox:hover, QLineEdit:hover {
    border-color: #94a3b8;
}

QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus, QLineEdit:focus {
    border: 1.5px solid #2563eb;
}

QComboBox QAbstractItemView {
    background-color: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 6px;
    selection-background-color: #eff6ff;
    selection-color: #1d4ed8;
    padding: 4px;
    outline: none;
}

QSpinBox {
    padding-right: 4px;
}

QDoubleSpinBox {
    font-weight: 600;
    padding-right: 4px;
}

QCheckBox {
    spacing: 6px;
    background-color: transparent;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1.5px solid #cbd5e1;
    background-color: #ffffff;
}

QCheckBox::indicator:hover {
    border-color: #2563eb;
}

QCheckBox::indicator:checked {
    background-color: #2563eb;
    border-color: #2563eb;
}

/* ==================== Tables ==================== */
QTableWidget {
    background-color: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    gridline-color: #f1f5f9;
    selection-background-color: #eff6ff;
    selection-color: #0f172a;
    alternate-background-color: #f8fafc;
    outline: none;
}

QTableWidget::item {
    padding: 6px 8px;
    border-bottom: 1px solid #f1f5f9;
}

QTableWidget::item:selected {
    background-color: #eff6ff;
    color: #0f172a;
}

QHeaderView::section {
    background-color: #f8fafc;
    color: #334155;
    font-weight: 600;
    font-size: 12.5px;
    padding: 8px 6px;
    border: none;
    border-bottom: 1px solid #e2e8f0;
    border-right: 1px solid #f1f5f9;
}

QHeaderView::section:last {
    border-right: none;
}

/* ==================== Info & Summary Highlights ==================== */
QFrame#CalcRuleBox {
    background-color: #eff6ff;
    border: 1px solid #dbeafe;
    border-radius: 10px;
}

QFrame#CalcExampleBox {
    background-color: #ffffff;
    border: 1px solid #dbeafe;
    border-radius: 8px;
}

QFrame#TotalPapersBox {
    background-color: #eff6ff;
    border: 1px solid #bfdbfe;
    border-radius: 10px;
}

QFrame#TotalCostBox {
    background-color: #dcfce7;
    border: 1px solid #86efac;
    border-radius: 10px;
}

QFrame#EditPricePanel {
    background-color: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 10px;
}

QLabel#OverrideBadge {
    background-color: #fef3c7;
    color: #b45309;
    border: 1px solid #fde68a;
    border-radius: 6px;
    padding: 2px 7px;
    font-size: 11px;
    font-weight: 600;
}

QLabel#StatusToast {
    color: #15803d;
    font-size: 12.5px;
    font-weight: 600;
}

/* ==================== Scrollbars ==================== */
QScrollBar:vertical {
    background: #f8fafc;
    width: 8px;
    margin: 0px;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    background: #cbd5e1;
    min-height: 24px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background: #94a3b8;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""
