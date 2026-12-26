"""Windows native printer driver settings (DEVMODEW) and GDI raw-DEVMODE printing."""

from __future__ import annotations

from dataclasses import dataclass
import sys
from typing import Callable, Iterable

from PySide6.QtGui import QImage

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    DM_UPDATE = 1
    DM_COPY = 2
    DM_PROMPT = 4
    DM_MODIFY = 8
    DM_OUT_BUFFER = DM_COPY
    DM_IN_PROMPT = DM_PROMPT
    DM_IN_BUFFER = DM_MODIFY

    IDOK = 1

    DM_ORIENTATION = 0x00000001
    DM_PAPERSIZE = 0x00000002
    DM_COPIES = 0x00000100
    DM_COLOR = 0x00000800
    DM_DUPLEX = 0x00001000

    DMORIENT_PORTRAIT = 1
    DMORIENT_LANDSCAPE = 2

    DMCOLOR_MONOCHROME = 1
    DMCOLOR_COLOR = 2

    DMDUP_SIMPLEX = 1
    DMDUP_VERTICAL = 2
    DMDUP_HORIZONTAL = 3

    HORZRES = 8
    VERTRES = 10
    LOGPIXELSX = 88
    LOGPIXELSY = 90

    BI_RGB = 0
    DIB_RGB_COLORS = 0
    SRCCOPY = 0x00CC0020

    _DMPAPER_NAMES: dict[int, str] = {
        1: "Letter",
        5: "Legal",
        8: "A3",
        9: "A4",
        11: "A5",
        13: "B5",
    }

    class _PrinterFields(ctypes.Structure):
        _fields_ = [
            ("dmOrientation", ctypes.c_short),
            ("dmPaperSize", ctypes.c_short),
            ("dmPaperLength", ctypes.c_short),
            ("dmPaperWidth", ctypes.c_short),
            ("dmScale", ctypes.c_short),
            ("dmCopies", ctypes.c_short),
            ("dmDefaultSource", ctypes.c_short),
            ("dmPrintQuality", ctypes.c_short),
        ]

    class _DisplayFields(ctypes.Structure):
        _fields_ = [
            ("dmPositionX", ctypes.c_long),
            ("dmPositionY", ctypes.c_long),
            ("dmDisplayOrientation", wintypes.DWORD),
            ("dmDisplayFixedOutput", wintypes.DWORD),
        ]

    class _DevModeUnion1(ctypes.Union):
        _anonymous_ = ("_printer", "_display")
        _fields_ = [
            ("_printer", _PrinterFields),
            ("_display", _DisplayFields),
        ]

    class _DevModeUnion2(ctypes.Union):
        _fields_ = [
            ("dmDisplayFlags", wintypes.DWORD),
            ("dmNup", wintypes.DWORD),
        ]

    class DEVMODEW(ctypes.Structure):
        """Standard Win32 DEVMODEW header (220 bytes)."""

        _anonymous_ = ("_u1", "_u2")
        _fields_ = [
            ("dmDeviceName", wintypes.WCHAR * 32),
            ("dmSpecVersion", wintypes.WORD),
            ("dmDriverVersion", wintypes.WORD),
            ("dmSize", wintypes.WORD),
            ("dmDriverExtra", wintypes.WORD),
            ("dmFields", wintypes.DWORD),
            ("_u1", _DevModeUnion1),
            ("dmColor", ctypes.c_short),
            ("dmDuplex", ctypes.c_short),
            ("dmYResolution", ctypes.c_short),
            ("dmTTOption", ctypes.c_short),
            ("dmCollate", ctypes.c_short),
            ("dmFormName", wintypes.WCHAR * 32),
            ("dmLogPixels", wintypes.WORD),
            ("dmBitsPerPel", wintypes.DWORD),
            ("dmPelsWidth", wintypes.DWORD),
            ("dmPelsHeight", wintypes.DWORD),
            ("_u2", _DevModeUnion2),
            ("dmDisplayFrequency", wintypes.DWORD),
            ("dmICMMethod", wintypes.DWORD),
            ("dmICMIntent", wintypes.DWORD),
            ("dmMediaType", wintypes.DWORD),
            ("dmDitherType", wintypes.DWORD),
            ("dmReserved1", wintypes.DWORD),
            ("dmReserved2", wintypes.DWORD),
            ("dmPanningWidth", wintypes.DWORD),
            ("dmPanningHeight", wintypes.DWORD),
        ]

    class DOCINFOW(ctypes.Structure):
        _fields_ = [
            ("cbSize", ctypes.c_int),
            ("lpszDocName", wintypes.LPCWSTR),
            ("lpszOutput", wintypes.LPCWSTR),
            ("lpszDatatype", wintypes.LPCWSTR),
            ("fwType", wintypes.DWORD),
        ]

    class BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD),
            ("biWidth", wintypes.LONG),
            ("biHeight", wintypes.LONG),
            ("biPlanes", wintypes.WORD),
            ("biBitCount", wintypes.WORD),
            ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD),
            ("biXPelsPerMeter", wintypes.LONG),
            ("biYPelsPerMeter", wintypes.LONG),
            ("biClrUsed", wintypes.DWORD),
            ("biClrImportant", wintypes.DWORD),
        ]

    class BITMAPINFO(ctypes.Structure):
        _fields_ = [
            ("bmiHeader", BITMAPINFOHEADER),
            ("bmiColors", wintypes.DWORD * 3),
        ]

    _winspool = ctypes.WinDLL("winspool.drv", use_last_error=True)
    _gdi32 = ctypes.WinDLL("gdi32.dll", use_last_error=True)

    _winspool.OpenPrinterW.argtypes = [
        wintypes.LPWSTR,
        ctypes.POINTER(wintypes.HANDLE),
        ctypes.c_void_p,
    ]
    _winspool.OpenPrinterW.restype = wintypes.BOOL

    _winspool.ClosePrinter.argtypes = [wintypes.HANDLE]
    _winspool.ClosePrinter.restype = wintypes.BOOL

    _winspool.DocumentPropertiesW.argtypes = [
        wintypes.HWND,
        wintypes.HANDLE,
        wintypes.LPWSTR,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    _winspool.DocumentPropertiesW.restype = wintypes.LONG

    _gdi32.CreateDCW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        wintypes.LPCWSTR,
        ctypes.c_void_p,
    ]
    _gdi32.CreateDCW.restype = wintypes.HDC

    _gdi32.DeleteDC.argtypes = [wintypes.HDC]
    _gdi32.DeleteDC.restype = wintypes.BOOL

    _gdi32.GetDeviceCaps.argtypes = [wintypes.HDC, ctypes.c_int]
    _gdi32.GetDeviceCaps.restype = ctypes.c_int

    _gdi32.StartDocW.argtypes = [wintypes.HDC, ctypes.POINTER(DOCINFOW)]
    _gdi32.StartDocW.restype = ctypes.c_int

    _gdi32.EndDoc.argtypes = [wintypes.HDC]
    _gdi32.EndDoc.restype = ctypes.c_int

    _gdi32.AbortDoc.argtypes = [wintypes.HDC]
    _gdi32.AbortDoc.restype = ctypes.c_int

    _gdi32.StartPage.argtypes = [wintypes.HDC]
    _gdi32.StartPage.restype = ctypes.c_int

    _gdi32.EndPage.argtypes = [wintypes.HDC]
    _gdi32.EndPage.restype = ctypes.c_int

    _gdi32.StretchDIBits.argtypes = [
        wintypes.HDC,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_void_p,
        ctypes.POINTER(BITMAPINFO),
        wintypes.UINT,
        wintypes.DWORD,
    ]
    _gdi32.StretchDIBits.restype = ctypes.c_int


@dataclass(frozen=True)
class DriverSettingsResult:
    """Result from opening a native Windows printer driver preferences dialog."""

    devmode_bytes: bytes
    summary: str
    copies: int | None = None
    is_duplex: bool | None = None
    is_grayscale: bool | None = None
    orientation: str | None = None  # "portrait" | "landscape" | None


def summarize_devmode(devmode_bytes: bytes) -> DriverSettingsResult:
    """Extract human-readable metadata from a Win32 DEVMODEW byte buffer."""
    if not IS_WINDOWS or len(devmode_bytes) < ctypes.sizeof(DEVMODEW):
        return DriverSettingsResult(devmode_bytes=devmode_bytes, summary="Custom Driver")

    dm = DEVMODEW.from_buffer_copy(devmode_bytes[: ctypes.sizeof(DEVMODEW)])
    parts: list[str] = []

    orientation: str | None = None
    if dm.dmFields & DM_ORIENTATION:
        if dm.dmOrientation == DMORIENT_LANDSCAPE:
            orientation = "landscape"
            parts.append("Landscape")
        elif dm.dmOrientation == DMORIENT_PORTRAIT:
            orientation = "portrait"
            parts.append("Portrait")

    if dm.dmFields & DM_PAPERSIZE:
        paper_name = _DMPAPER_NAMES.get(int(dm.dmPaperSize))
        if paper_name:
            parts.append(paper_name)

    is_grayscale: bool | None = None
    if dm.dmFields & DM_COLOR:
        if dm.dmColor == DMCOLOR_MONOCHROME:
            is_grayscale = True
            parts.append("B&W")
        elif dm.dmColor == DMCOLOR_COLOR:
            is_grayscale = False
            parts.append("Color")

    is_duplex: bool | None = None
    if dm.dmFields & DM_DUPLEX:
        if dm.dmDuplex in (DMDUP_VERTICAL, DMDUP_HORIZONTAL):
            is_duplex = True
            parts.append("Duplex")
        elif dm.dmDuplex == DMDUP_SIMPLEX:
            is_duplex = False

    copies: int | None = None
    if (dm.dmFields & DM_COPIES) and dm.dmCopies > 0:
        copies = int(dm.dmCopies)
        if copies > 1:
            parts.append(f"{copies}x")

    summary = " • ".join(parts) if parts else "Custom Driver"
    return DriverSettingsResult(
        devmode_bytes=devmode_bytes,
        summary=summary,
        copies=copies,
        is_duplex=is_duplex,
        is_grayscale=is_grayscale,
        orientation=orientation,
    )


def open_printer_driver_settings(
    printer_name: str,
    parent_hwnd: int = 0,
    initial_devmode: bytes | None = None,
) -> DriverSettingsResult | None:
    """Open the native Windows printer-specific Printing Preferences dialog.

    Returns DriverSettingsResult on OK, or None if the user cancels.
    Raises RuntimeError if the printer cannot be opened or the platform is non-Windows.
    """
    if not IS_WINDOWS:
        raise RuntimeError("Native Windows printer driver preferences are only available on Windows.")

    h_printer = wintypes.HANDLE()
    if not _winspool.OpenPrinterW(printer_name, ctypes.byref(h_printer), None):
        raise RuntimeError(f"Could not open printer '{printer_name}'.")

    try:
        needed = _winspool.DocumentPropertiesW(
            wintypes.HWND(parent_hwnd),
            h_printer,
            printer_name,
            None,
            None,
            0,
        )
        if needed <= 0:
            raise RuntimeError(
                f"Printer '{printer_name}' did not expose a DEVMODE structure."
            )

        out_buf = ctypes.create_string_buffer(needed)
        in_buf = None
        flags = DM_IN_PROMPT | DM_OUT_BUFFER
        if initial_devmode and len(initial_devmode) == needed:
            in_buf = ctypes.create_string_buffer(initial_devmode, needed)
            flags |= DM_IN_BUFFER

        result = _winspool.DocumentPropertiesW(
            wintypes.HWND(parent_hwnd),
            h_printer,
            printer_name,
            out_buf,
            in_buf,
            flags,
        )
        if result != IDOK:
            return None

        return summarize_devmode(out_buf.raw)
    finally:
        _winspool.ClosePrinter(h_printer)


def _with_single_copy_devmode(devmode_bytes: bytes | None) -> bytes | None:
    """Return a copy of DEVMODEW with dmCopies=1 when app handles collated passes."""
    if not IS_WINDOWS or not devmode_bytes or len(devmode_bytes) < ctypes.sizeof(DEVMODEW):
        return devmode_bytes
    buf = bytearray(devmode_bytes)
    dm = DEVMODEW.from_buffer(buf)
    if dm.dmFields & DM_COPIES:
        dm.dmCopies = 1
    return bytes(buf)


def print_images_to_windows_printer(
    printer_name: str,
    doc_title: str,
    page_images_factory: Callable[[int, int, int, int], Iterable[QImage]],
    devmode_bytes: bytes | None = None,
    force_single_copy_in_devmode: bool = True,
) -> int:
    """Print rendered QImages directly to a Windows printer using a raw DEVMODEW.

    Preserves 100% of vendor-specific driver settings (trays, media types,
    duplexing, quality profiles, watermarks, etc.).
    Returns the number of printed pages.
    """
    if not IS_WINDOWS:
        raise RuntimeError("Windows GDI printing is only supported on Windows.")

    effective_dm = (
        _with_single_copy_devmode(devmode_bytes)
        if force_single_copy_in_devmode
        else devmode_bytes
    )
    dm_buf = ctypes.create_string_buffer(effective_dm, len(effective_dm)) if effective_dm else None
    hdc = _gdi32.CreateDCW("WINSPOOL", printer_name, None, dm_buf)
    if not hdc:
        raise RuntimeError(f"Failed to create printer device context for '{printer_name}'.")

    printed_pages = 0
    doc_started = False
    try:
        page_w = max(1, _gdi32.GetDeviceCaps(hdc, HORZRES))
        page_h = max(1, _gdi32.GetDeviceCaps(hdc, VERTRES))
        dpi_x = max(72, _gdi32.GetDeviceCaps(hdc, LOGPIXELSX))
        dpi_y = max(72, _gdi32.GetDeviceCaps(hdc, LOGPIXELSY))

        doc_info = DOCINFOW()
        doc_info.cbSize = ctypes.sizeof(DOCINFOW)
        doc_info.lpszDocName = doc_title
        doc_info.lpszOutput = None
        doc_info.lpszDatatype = None
        doc_info.fwType = 0

        if _gdi32.StartDocW(hdc, ctypes.byref(doc_info)) <= 0:
            raise RuntimeError(f"Could not start print job '{doc_title}' on '{printer_name}'.")
        doc_started = True

        for raw_image in page_images_factory(page_w, page_h, dpi_x, dpi_y):
            img = raw_image.convertToFormat(QImage.Format.Format_RGB32)
            if _gdi32.StartPage(hdc) <= 0:
                raise RuntimeError(f"StartPage failed while printing '{doc_title}'.")

            bmi = BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = img.width()
            # Negative height specifies a top-down DIB matching QImage memory layout
            bmi.bmiHeader.biHeight = -img.height()
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bmi.bmiHeader.biCompression = BI_RGB
            bmi.bmiHeader.biSizeImage = img.sizeInBytes()

            bits = img.constBits()
            buf_view = bytes(bits)
            _gdi32.StretchDIBits(
                hdc,
                0,
                0,
                page_w,
                page_h,
                0,
                0,
                img.width(),
                img.height(),
                buf_view,
                ctypes.byref(bmi),
                DIB_RGB_COLORS,
                SRCCOPY,
            )

            if _gdi32.EndPage(hdc) <= 0:
                raise RuntimeError(f"EndPage failed while printing '{doc_title}'.")
            printed_pages += 1

        _gdi32.EndDoc(hdc)
        doc_started = False
        return printed_pages
    except Exception:
        if doc_started:
            _gdi32.AbortDoc(hdc)
        raise
    finally:
        _gdi32.DeleteDC(hdc)
