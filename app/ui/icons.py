"""Crisp inline SVG icon utilities for PySide6 widgets."""

from __future__ import annotations

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from app.models import PrintType


def svg_to_pixmap(svg_markup: str, width: int, height: int | None = None) -> QPixmap:
    """Render SVG markup into a sharp QPixmap at 2x device pixel ratio."""
    h = height if height is not None else width
    scale = 2
    pixmap = QPixmap(width * scale, h * scale)
    pixmap.fill(Qt.GlobalColor.transparent)

    renderer = QSvgRenderer(QByteArray(svg_markup.encode("utf-8")))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, width * scale, h * scale))
    painter.end()

    pixmap.setDevicePixelRatio(scale)
    return pixmap


def svg_to_icon(svg_markup: str, size: int = 20) -> QIcon:
    """Render SVG markup into a QIcon."""
    return QIcon(svg_to_pixmap(svg_markup, size, size))


def icon_printer(color: str = "#1e293b", size: int = 24) -> QIcon:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <polyline points="6 9 6 2 18 2 18 9"/>
      <path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/>
      <rect x="6" y="14" width="12" height="8" rx="1"/>
      <circle cx="17.5" cy="11.5" r="0.8" fill="{color}" stroke="none"/>
    </svg>
    """
    return svg_to_icon(svg, size)


def pixmap_printer(color: str = "#1e293b", size: int = 28) -> QPixmap:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.8"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <polyline points="6 9 6 2 18 2 18 9"/>
      <path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/>
      <rect x="6" y="14" width="12" height="8" rx="1"/>
      <circle cx="17.5" cy="11.5" r="0.9" fill="{color}" stroke="none"/>
    </svg>
    """
    return svg_to_pixmap(svg, size)


def icon_calculator(color: str = "#ffffff", size: int = 20) -> QIcon:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <rect x="4" y="2" width="16" height="20" rx="2.5"/>
      <rect x="7" y="5" width="10" height="4" rx="1"/>
      <circle cx="8.5" cy="13" r="0.9" fill="{color}" stroke="none"/>
      <circle cx="12" cy="13" r="0.9" fill="{color}" stroke="none"/>
      <circle cx="15.5" cy="13" r="0.9" fill="{color}" stroke="none"/>
      <circle cx="8.5" cy="16.5" r="0.9" fill="{color}" stroke="none"/>
      <circle cx="12" cy="16.5" r="0.9" fill="{color}" stroke="none"/>
      <circle cx="15.5" cy="16.5" r="0.9" fill="{color}" stroke="none"/>
      <circle cx="8.5" cy="19.5" r="0.9" fill="{color}" stroke="none"/>
      <line x1="12" y1="19.5" x2="15.5" y2="19.5"/>
    </svg>
    """
    return svg_to_icon(svg, size)


def pixmap_calculator_badge(size: int = 24) -> QPixmap:
    svg = """
    <svg viewBox="0 0 28 28" xmlns="http://www.w3.org/2000/svg">
      <rect x="1" y="1" width="26" height="26" rx="7" fill="#eef2ff"/>
      <rect x="7" y="4.5" width="14" height="19" rx="2.5" fill="none" stroke="#4f46e5" stroke-width="1.8"/>
      <rect x="9.5" y="7.5" width="9" height="3.5" rx="0.8" fill="#4f46e5"/>
      <circle cx="10.5" cy="14" r="1" fill="#4f46e5"/>
      <circle cx="14" cy="14" r="1" fill="#4f46e5"/>
      <circle cx="17.5" cy="14" r="1" fill="#4f46e5"/>
      <circle cx="10.5" cy="17.2" r="1" fill="#4f46e5"/>
      <circle cx="14" cy="17.2" r="1" fill="#4f46e5"/>
      <circle cx="17.5" cy="17.2" r="1" fill="#4f46e5"/>
      <circle cx="10.5" cy="20.2" r="1" fill="#4f46e5"/>
      <rect x="13.2" y="19.4" width="5.2" height="1.6" rx="0.8" fill="#4f46e5"/>
    </svg>
    """
    return svg_to_pixmap(svg, size)


def icon_coins(color: str = "#cbd5e1", size: int = 20) -> QIcon:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <ellipse cx="9" cy="6" rx="6" ry="2.7"/>
      <path d="M3 6v6c0 1.5 2.7 2.7 6 2.7s6-1.2 6-2.7V6"/>
      <path d="M3 12v6c0 1.5 2.7 2.7 6 2.7 1.4 0 2.7-.2 3.7-.6"/>
      <ellipse cx="16" cy="13.5" rx="5" ry="2.2"/>
      <path d="M11 13.5v4.5c0 1.2 2.2 2.2 5 2.2s5-1 5-2.2v-4.5"/>
    </svg>
    """
    return svg_to_icon(svg, size)


def pixmap_coins(color: str = "#15803d", size: int = 24) -> QPixmap:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <ellipse cx="9" cy="6.5" rx="5.5" ry="2.4"/>
      <path d="M3.5 6.5v5.5c0 1.3 2.5 2.4 5.5 2.4s5.5-1.1 5.5-2.4V6.5"/>
      <path d="M3.5 12v5.5c0 1.3 2.5 2.4 5.5 2.4 1.3 0 2.5-.2 3.5-.5"/>
      <ellipse cx="15.8" cy="13.8" rx="4.7" ry="2"/>
      <path d="M11.1 13.8V18c0 1.1 2.1 2 4.7 2s4.7-.9 4.7-2v-4.2"/>
    </svg>
    """
    return svg_to_pixmap(svg, size)


def icon_info(color: str = "#cbd5e1", size: int = 20) -> QIcon:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <circle cx="12" cy="12" r="9.5"/>
      <line x1="12" y1="11" x2="12" y2="16.5"/>
      <circle cx="12" cy="7.7" r="0.9" fill="{color}" stroke="none"/>
    </svg>
    """
    return svg_to_icon(svg, size)


def pixmap_info(color: str = "#2563eb", size: int = 18) -> QPixmap:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <circle cx="12" cy="12" r="9.5"/>
      <line x1="12" y1="11" x2="12" y2="16.5"/>
      <circle cx="12" cy="7.7" r="1" fill="{color}" stroke="none"/>
    </svg>
    """
    return svg_to_pixmap(svg, size)


def icon_plus(color: str = "#ffffff", size: int = 16) -> QIcon:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.4"
         stroke-linecap="round" xmlns="http://www.w3.org/2000/svg">
      <line x1="12" y1="5" x2="12" y2="19"/>
      <line x1="5" y1="12" x2="19" y2="12"/>
    </svg>
    """
    return svg_to_icon(svg, size)


def icon_folder(color: str = "#1e3a8a", size: int = 16) -> QIcon:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z"/>
    </svg>
    """
    return svg_to_icon(svg, size)


def icon_trash(color: str = "#dc2626", size: int = 16) -> QIcon:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <polyline points="3 6 5 6 21 6"/>
      <path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>
      <path d="M10 11v6"/>
      <path d="M14 11v6"/>
      <path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>
    </svg>
    """
    return svg_to_icon(svg, size)


def icon_refresh(color: str = "#1e293b", size: int = 16) -> QIcon:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <polyline points="23 4 23 10 17 10"/>
      <path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/>
    </svg>
    """
    return svg_to_icon(svg, size)


def icon_edit(color: str = "#2563eb", size: int = 15) -> QIcon:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/>
      <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/>
    </svg>
    """
    return svg_to_icon(svg, size)


def icon_save(color: str = "#ffffff", size: int = 16) -> QIcon:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <path d="M19 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11l5 5v11a2 2 0 0 1-2 2z"/>
      <polyline points="17 21 17 13 7 13 7 21"/>
      <polyline points="7 3 7 8 15 8"/>
    </svg>
    """
    return svg_to_icon(svg, size)


def icon_close(color: str = "#334155", size: int = 15) -> QIcon:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2"
         stroke-linecap="round" xmlns="http://www.w3.org/2000/svg">
      <line x1="18" y1="6" x2="6" y2="18"/>
      <line x1="6" y1="6" x2="18" y2="18"/>
    </svg>
    """
    return svg_to_icon(svg, size)


def icon_batch_print(color: str = "#cbd5e1", size: int = 20) -> QIcon:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <path d="M6 8V3h12v5"/>
      <path d="M6 17H4a2 2 0 0 1-2-2v-4a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2h-2"/>
      <rect x="6" y="13" width="12" height="8" rx="1"/>
      <line x1="9" y1="16.5" x2="15" y2="16.5"/>
      <line x1="9" y1="19" x2="13" y2="19"/>
    </svg>
    """
    return svg_to_icon(svg, size)


def icon_sliders(color: str = "#334155", size: int = 15) -> QIcon:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <line x1="4" y1="7" x2="20" y2="7"/>
      <circle cx="9" cy="7" r="2.2" fill="#ffffff"/>
      <line x1="4" y1="17" x2="20" y2="17"/>
      <circle cx="15" cy="17" r="2.2" fill="#ffffff"/>
    </svg>
    """
    return svg_to_icon(svg, size)


def icon_arrow_up(color: str = "#334155", size: int = 15) -> QIcon:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <line x1="12" y1="19" x2="12" y2="5"/>
      <polyline points="6 11 12 5 18 11"/>
    </svg>
    """
    return svg_to_icon(svg, size)


def icon_arrow_down(color: str = "#334155", size: int = 15) -> QIcon:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2.2"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <line x1="12" y1="5" x2="12" y2="19"/>
      <polyline points="6 13 12 19 18 13"/>
    </svg>
    """
    return svg_to_icon(svg, size)


def icon_gear(color: str = "#334155", size: int = 15) -> QIcon:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="2"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <circle cx="12" cy="12" r="3"/>
      <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09a1.65 1.65 0 0 0-1-1.51 1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09a1.65 1.65 0 0 0 1.51-1 1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33h.08a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51h.08a1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82v.08a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z"/>
    </svg>
    """
    return svg_to_icon(svg, size)


def pixmap_sheets(color: str = "#2563eb", size: int = 20) -> QPixmap:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/>
      <polyline points="14 2 14 8 20 8"/>
      <line x1="8" y1="13" x2="16" y2="13"/>
      <line x1="8" y1="17" x2="13" y2="17"/>
    </svg>
    """
    return svg_to_pixmap(svg, size)


def pixmap_tag(color: str = "#334155", size: int = 18) -> QPixmap:
    svg = f"""
    <svg viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.9"
         stroke-linecap="round" stroke-linejoin="round" xmlns="http://www.w3.org/2000/svg">
      <path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/>
      <circle cx="7" cy="7" r="1.3" fill="{color}" stroke="none"/>
    </svg>
    """
    return svg_to_pixmap(svg, size)


def icon_pdf_badge(size: int = 22) -> QIcon:
    svg = """
    <svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
      <path d="M5 2h9.5L20 7.5V20a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a2 2 0 0 1 1-2z"
            fill="#ffffff" stroke="#dc2626" stroke-width="1.5"/>
      <path d="M14.5 2v5.5H20" fill="#fee2e2" stroke="#dc2626" stroke-width="1.3"/>
      <rect x="2.5" y="11" width="19" height="8.5" rx="2" fill="#dc2626"/>
      <text x="12" y="17.2" text-anchor="middle" fill="#ffffff"
            font-family="Segoe UI, Arial, sans-serif" font-size="6.4" font-weight="700">PDF</text>
    </svg>
    """
    return svg_to_icon(svg, size)


_CUSTOM_DROPLET_PALETTE: tuple[tuple[str, str], ...] = (
    ("#0ea5e9", "#2563eb"),  # ocean blue
    ("#10b981", "#059669"),  # emerald green
    ("#8b5cf6", "#6d28d9"),  # violet
    ("#f59e0b", "#d97706"),  # amber gold
    ("#14b8a6", "#0f766e"),  # teal
    ("#6366f1", "#4338ca"),  # indigo
)


def icon_print_type(print_type: str, size: int = 18) -> QIcon:
    """Return a colored ink droplet icon matching built-in or custom print types."""
    if print_type == PrintType.COLOR_LASER:
        svg = """
        <svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <linearGradient id="laserGrad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stop-color="#06b6d4"/>
              <stop offset="45%" stop-color="#ec4899"/>
              <stop offset="100%" stop-color="#f59e0b"/>
            </linearGradient>
          </defs>
          <path d="M12 2.5C12 2.5 5.5 10.2 5.5 14.8a6.5 6.5 0 0 0 13 0C18.5 10.2 12 2.5 12 2.5z"
                fill="url(#laserGrad)"/>
          <path d="M9.5 15.2a2.8 2.8 0 0 0 2.5 2.5" fill="none" stroke="#ffffff"
                stroke-width="1.6" stroke-linecap="round" opacity="0.8"/>
        </svg>
        """
    elif print_type == PrintType.COLOR_INKJET:
        svg = """
        <svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <linearGradient id="inkGrad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stop-color="#f43f5e"/>
              <stop offset="100%" stop-color="#c026d3"/>
            </linearGradient>
          </defs>
          <path d="M12 2.5C12 2.5 5.5 10.2 5.5 14.8a6.5 6.5 0 0 0 13 0C18.5 10.2 12 2.5 12 2.5z"
                fill="url(#inkGrad)"/>
          <path d="M9.5 15.2a2.8 2.8 0 0 0 2.5 2.5" fill="none" stroke="#ffffff"
                stroke-width="1.6" stroke-linecap="round" opacity="0.8"/>
        </svg>
        """
    elif print_type == PrintType.BLACK_AND_WHITE:
        svg = """
        <svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
          <path d="M12 2.5C12 2.5 5.5 10.2 5.5 14.8a6.5 6.5 0 0 0 13 0C18.5 10.2 12 2.5 12 2.5z"
                fill="#1e293b"/>
          <path d="M9.5 15.2a2.8 2.8 0 0 0 2.5 2.5" fill="none" stroke="#94a3b8"
                stroke-width="1.6" stroke-linecap="round"/>
        </svg>
        """
    else:
        palette_idx = sum(ord(ch) for ch in print_type) % len(_CUSTOM_DROPLET_PALETTE)
        c1, c2 = _CUSTOM_DROPLET_PALETTE[palette_idx]
        svg = f"""
        <svg viewBox="0 0 24 24" xmlns="http://www.w3.org/2000/svg">
          <defs>
            <linearGradient id="customGrad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stop-color="{c1}"/>
              <stop offset="100%" stop-color="{c2}"/>
            </linearGradient>
          </defs>
          <path d="M12 2.5C12 2.5 5.5 10.2 5.5 14.8a6.5 6.5 0 0 0 13 0C18.5 10.2 12 2.5 12 2.5z"
                fill="url(#customGrad)"/>
          <path d="M9.5 15.2a2.8 2.8 0 0 0 2.5 2.5" fill="none" stroke="#ffffff"
                stroke-width="1.6" stroke-linecap="round" opacity="0.8"/>
        </svg>
        """
    return svg_to_icon(svg, size)
