# AGENTS.md — PDF Print Calculator

Persistent project context and handoff guide for AI coding agents working on **PDF Print Calculator**.

---

## 1. Project Overview

**PDF Print Calculator** is a Windows desktop application built with **Python 3.12**, **PySide6 (Qt 6 + QtPdf)**, **pypdf**, **SQLite**, and **PyInstaller**. It counts PDF pages, computes per-document paper consumption and costs in **LKR**, generates printable summary reports, and executes **Batch PDF Printing** directly to Windows printers (including per-PDF native printer driver settings) with an automatic summary report printed at the end.

- **Repository:** `https://github.com/DarkPhoenix2016/pdf-print-calculator`
- **Virtual Environment:** `.venv\Scripts\python.exe` / `.venv\Scripts\pytest.exe`
- **Persistent Settings DB:** `%LOCALAPPDATA%\PDFPrintCalculator\settings.db`
- **Current Released Version:** `v1.1.0` (`4c6c7ea`, branch `main` & `release/v1.1.0`, GitHub Release published with `PDFPrintCalculator.exe`)
- **Current Development Branch (`dev` / `origin/dev` — Pending Release `v1.2.0`):** AES-128/AES-256 encrypted PDF support (`pypdf[crypto]` + `cryptography`), Batch Print tab, native Windows per-PDF printer driver settings (`DEVMODEW`), real PDF preview panel (`PySide6.QtPdf`), and per-PDF Print Side / Pages-per-Side / Print Type / Price overrides with cross-tab sync and mixed-rate reporting.

---

## 2. Where We Left Off (Handoff State)

### Completed & Released (`v1.1.0`)
- Added per-PDF `cost_per_paper` and `cost` calculations on `DocumentCalculation`.
- Created Adobe-style **Print Preview & Printer Options** dialog ([app/ui/print_dialog.py](app/ui/print_dialog.py)) triggered from **Print Report** or `Ctrl+P`, featuring printer dropdown, copies, grayscale, save ink/toner, page ranges (`All` / `Current` / `Pages` + `More Options`), sizing modes (`Size` / `Poster` / `Multiple` / `Booklet`), orientation (`Auto` / `Portrait` / `Landscape`), `Page Setup...`, `Properties`, `Advanced`, live preview canvas, and direct PDF export.
- Updated report table ([app/report.py](app/report.py)) with columns: `#`, **Name (PDF File)**, **Page Count**, **Paper Count**, **Cost Per Paper (LKR)**, **Cost for PDF (LKR)**, and a highlighted **Total** sum row.
- Fixed high-DPI footer font double-scaling (`Page X of Y`).
- Published GitHub Release `v1.1.0` with `PDFPrintCalculator.exe`.

### Implemented & Synced on `dev` (Ready for Testing / `v1.2.0` Release)
- **AES-Encrypted PDF Support** (`ed1f3ee`): `pypdf[crypto]>=4.2.0` (`cryptography`), `--hidden-import cryptography` in `build_exe.py`, robust `PyPdfError`/`DependencyError`/`NotImplementedError` handling in `app/pdf_service.py`.
- **Batch Print Workspace** ([app/ui/batch_print_page.py](app/ui/batch_print_page.py), [app/batch_print.py](app/batch_print.py)):
  - New **Batch Print** sidebar tab + **Batch Print PDFs** button on the Calculate tab.
  - Add PDFs, Add Folder, Drag & Drop, Remove, Reorder (`↑` / `↓`), Select All / per-row Include checkboxes, and inline `Copies` spinboxes.
  - **Live Right-Side Preview Panel** with two tabs:
    - **Selected PDF**: renders real PDF pages via `PySide6.QtPdf.QPdfDocument` with per-PDF page range, orientation, `< / slider / >` page nav, and live N-up + grayscale preview.
    - **End Summary Page**: renders the exact summary receipt table that auto-prints at the end of the batch.
  - **Auto-print end summary** (enabled by default): prints all selected PDFs in sequence and automatically prints the Summary Report at the end (or exports all PDFs + Summary into one combined PDF via `Save as PDF (Built-in)`).
- **Native Windows Printer-Specific Driver Settings** ([app/win_print.py](app/win_print.py)):
  - Opens the real Windows `DocumentPropertiesW` Printing Preferences dialog globally (`Driver Properties...`) or per PDF (`Driver...` on each queue row).
  - Captures full `DEVMODEW` binary buffer (220-byte header + vendor `dmDriverExtra`) and prints via Windows GDI (`CreateDCW`, `StartDocW`, `StartPage`, `StretchDIBits`) to preserve all driver-specific settings (trays, media types, duplexing, quality, etc.).
- **Per-PDF Print Side / Pages per Side / Print Type / Price Overrides** ([app/ui/pdf_settings_dialog.py](app/ui/pdf_settings_dialog.py)):
  - Main interface keeps shared default options clean (`Print Side`, `Pages per Side`, `Print Type`, `Price per Paper`).
  - Every PDF row in **both** the **Calculate** tab (Col 7 `Options`) and **Batch Print** tab (Col 5 `Settings`) has a compact **gear icon (`⚙`)** that opens `PdfOptionsDialog`.
  - Custom gear icons highlight blue; customized PDFs compute their own paper count & cost and sync two-way between **Calculate** and **Batch Print**.
  - Report HTML annotates customized PDFs with a subtle options subtitle and displays per-PDF rates and exact summed total (`Mixed (per-PDF)` when multiple rates apply).
- **Build & Tests:**
  - Removed `PySide6.QtPdf` and `PySide6.QtPdfWidgets` from `EXCLUDED_MODULES` and kept `--hidden-import cryptography` in [build_exe.py](build_exe.py) so PyInstaller bundles both QtPdf and AES decryption.
  - All **71 pytest tests pass** (including [tests/test_batch_print.py](tests/test_batch_print.py) and AES encryption tests in [tests/test_pdf_service.py](tests/test_pdf_service.py)).

### Potential Next Steps (Ask User Before Proceeding)
1. Confirm whether any UI/behavior tweaks are needed after testing `Batch Print` and per-PDF `⚙` settings.
2. When ready to release **`v1.2.0`**:
   - Bump version to `1.2.0` in `app/__init__.py` and `pyproject.toml`.
   - Update `CHANGELOG.md`, `README.md`, and add `docs/screenshots/batch_print.png`.
   - Run `.venv\Scripts\pytest.exe -v` and `.venv\Scripts\python.exe build_exe.py`.
   - Commit on branch `release/v1.2.0`, merge `--no-ff` into `main`, tag `v1.2.0`, push `main`, `release/v1.2.0`, and `v1.2.0`.
   - Publish GitHub Release `v1.2.0` with `dist\PDFPrintCalculator.exe` and its SHA-256 checksum.

---

## 3. Architecture & File Map

```text
E:\PDF_Page_Counter\
├── main.py                        # App entry point (Fusion light palette + APP_STYLESHEET)
├── build_exe.py                   # PyInstaller one-file Windows .exe builder (includes QtPdf)
├── pyproject.toml                 # Package metadata & pytest config
├── requirements.txt               # PySide6, pypdf, pyinstaller, pytest
├── CHANGELOG.md                   # Keep a Changelog history
├── README.md                      # User documentation & screenshots
├── app/
│   ├── __init__.py                # APP_NAME, APP_VERSION, CURRENCY_CODE ("LKR")
│   ├── models.py                  # PrintSide, PrintType, PdfDocument, PrintOptions,
│   │                              # PdfPrintOverride, DocumentCalculation, CalculationSummary
│   ├── calculator.py              # Pure odd-to-even adjustment, paper count, Decimal cost & summary
│   ├── pdf_service.py             # pypdf page counting & recursive folder loader
│   ├── database.py                # SQLite repository for print types & (Side x Type) prices
│   ├── report.py                  # Report HTML (normal/grayscale/save-ink/mixed-rate),
│   │                              # plain-text summary, parse_page_range, booklet imposition
│   ├── win_print.py               # Win32 ctypes DEVMODEW (220B), DocumentPropertiesW, GDI printing
│   ├── batch_print.py             # BatchPrintItem, BatchPrintSettings, PdfSheetComposer (QtPdf),
│   │                              # calculate_batch_summary, execute_batch_print
│   └── ui/
│       ├── icons.py               # Crisp 2x DPR inline SVG icons (gear, sliders, printer, PDF badge...)
│       ├── styles.py              # Light Fusion palette & QSS stylesheet
│       ├── main_window.py         # Sidebar (Calculate, Batch Print, Price Settings, About) + 2-way sync
│       ├── calculate_page.py      # Step 1 PDF table (Col 0-7 incl. gear), Step 2 Options, Summary
│       ├── batch_print_page.py    # Queue table, shared setup, live PDF & End Summary preview
│       ├── pdf_settings_dialog.py # Reusable per-PDF Print Side/Pages/Type/Price modal
│       ├── print_dialog.py        # Adobe-style Report Print Preview dialog & ReportDocumentRenderer
│       ├── settings_page.py       # Price Settings & custom print types management
│       └── about_page.py          # Formula & app info page
└── tests/
    ├── test_calculator.py         # Calculation logic unit tests
    ├── test_database.py           # SQLite persistence tests
    ├── test_pdf_service.py        # PDF loading & error handling tests
    ├── test_report.py             # Report HTML, per-PDF costs, page ranges & booklet tests
    ├── test_batch_print.py        # DEVMODEW, N-up, QtPdf rendering, per-PDF overrides & batch PDF tests
    └── test_ui.py                 # End-to-end Calculate, Price Settings & PrintPreviewDialog tests
```

---

## 4. Core Calculation Rules

1. **Odd-to-Even Adjustment (per PDF):**
   - `P_adjusted = P + 1` if `P` is odd, else `P` (0 stays 0).
2. **Paper Count (per PDF, never pooled across PDFs):**
   - `PaperCount = ceil(P_adjusted / (PagesPerSide * Sides))`
   - `PagesPerSide` supports `(1, 2, 4, 8, 16, 32)`; `Sides` is `1` (Single) or `2` (Double).
3. **Per-PDF Cost & Total Cost:**
   - Each PDF uses its `PdfPrintOverride` (if set) or the main interface options/price.
   - `ItemCost = Decimal(PaperCount * Copies) * Decimal(str(PricePerPaper))` quantized to `0.01` (`ROUND_HALF_UP`).
   - `TotalCost = sum(ItemCost)` across all included PDFs.

---

## 5. Important Technical Conventions & Gotchas

- **Table Column Indices in `CalculatePage.pdf_table`:** `tests/test_ui.py` asserts exact column indices (`Col 4` = Adjusted Pages, `Col 6` = Paper Count). Keep per-PDF Settings in `Col 7` (`Options`) and do not shift `Col 0–6`.
- **High-DPI Text in `ReportDocumentRenderer`:** Because `render_sheet()` scales a canonical 96-DPI coordinate space onto high-DPI printers/PDFs (`painter.scale(sx, sy)`), any direct `QPainter.drawText()` font (like the `Page X of Y` footer) **must** use `QFont.setPixelSize(...)` instead of point size to avoid double-scaling on 300/600 DPI devices.
- **`QTextDocument` CSS 2.1 Engine:** Use `align="right"` on `<table class="summary">` (not `margin-left: auto`), wrap bordered option banners in a 1-cell `<table>`, and place the report's Total row as the final `<tr class="total-row">` inside `<tbody>` (not `<tfoot>`, which repeats awkwardly across pages in Qt).
- **Direct PDF Export:** Use `QPdfWriter` (not `QPrinter(OutputFormat.PdfFormat)`) for built-in PDF export — avoids Windows Print Spooler COM overhead and works cleanly in headless CI and sandboxed environments.
- **Qt QSS Widget Quirks:**
  - Global `APP_STYLESHEET` styles `QCheckBox::indicator:checked` without a checkmark image — use `RoundedCheckBox` (tables) or `TickCheckBox` (labeled checkboxes) for crisp painted checkmarks.
  - Escape literal ampersands in checkbox/button labels (`"Grayscale (B&&W)"`) so Qt doesn't treat `&W` as an underlined shortcut mnemonic.
  - `QRadioButton::indicator:checked` uses content-box width: `width: 7px; height: 7px; border: 5px solid #2563eb; border-radius: 8px;` produces a crisp circle.
  - Reuse `ReportPreviewCanvas.set_renderer()` instead of `removeWidget()` + `deleteLater()` to prevent transient overlapping preview canvases.
- **Sync Recursion Guard:** `MainWindow._syncing_pages` guards two-way synchronization between `CalculatePage` and `BatchPrintPage`. Always keep updates inside this guard.
- **Windows Launch vs. Headless Tests:**
  - Tests run cleanly headless with `QT_QPA_PLATFORM=offscreen` inside the sandbox.
  - Launching the interactive desktop GUI (`main.py`) writes to `%LOCALAPPDATA%\PDFPrintCalculator\settings.db` and accesses Windows printers, so it must run outside the sandbox.

---

## 6. Common Commands

```powershell
# Run full automated test suite (71 tests)
.venv\Scripts\pytest.exe -v

# Launch desktop application
.venv\Scripts\python.exe main.py

# Build standalone Windows executable (dist\PDFPrintCalculator.exe)
.venv\Scripts\python.exe build_exe.py

# Compute release SHA-256 checksum
(Get-FileHash "dist\PDFPrintCalculator.exe" -Algorithm SHA256).Hash
```
