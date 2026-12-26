# Changelog

All notable changes to **PDF Print Calculator** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.2.0] - 2026-12-26

### Added
- **Batch Print Workspace** (`BatchPrintPage`, `app/batch_print.py`):
  - Dedicated **Batch Print** sidebar tab (and **Batch Print PDFs** shortcut from Calculate) with add/folder/drag-and-drop, remove, queue reordering (`↑`/`↓`), per-row include checkboxes, and inline copy counts.
  - **Live Right-Side Preview Panel** powered by `PySide6.QtPdf.QPdfDocument`, letting users preview each selected PDF (with per-PDF page range, orientation, `< / slider / >` nav, and live N-up + grayscale rendering) or switch to **End Summary Page** to preview the auto-printed receipt.
  - **Auto-print End Summary Report**: Automatically prints the summary report table at the end of the batch (or exports all PDFs + Summary into one combined PDF via `Save as PDF (Built-in)`).
- **Native Windows Printer Driver Settings** (`app/win_print.py`):
  - Open the real Windows Printing Preferences dialog (`DocumentPropertiesW`) globally (`Driver Properties...`) or per PDF (`Driver...`), capturing full `DEVMODEW` buffers and printing via Windows GDI (`CreateDCW` / `StretchDIBits`) to preserve vendor-specific driver settings.
- **Per-PDF Print Options & Mixed-Rate Pricing** (`app/ui/pdf_settings_dialog.py`):
  - Compact gear icon (`⚙`) on every PDF row in both **Calculate** and **Batch Print** to customize **Print Side**, **Pages per Side**, **Print Type**, and **Price per Paper** per file with two-way sync and mixed-rate summary reporting.
- **Automated Tests**: Added `tests/test_batch_print.py` and AES-encrypted PDF regression tests in `tests/test_pdf_service.py` (71 tests total).

### Fixed
- **AES-Encrypted PDF Loading**: Added `pypdf[crypto]>=4.2.0` (pulling in `cryptography`) to `requirements.txt` and `pyproject.toml`, and included `--hidden-import cryptography` in `build_exe.py`, enabling AES-128 and AES-256 owner-restricted PDFs (with an empty user password) to be loaded and counted properly.
- **PDF Error Handling**: Updated `app/pdf_service.py` to catch `PyPdfError`, `DependencyError`, and `NotImplementedError` so PDF read/decryption failures are consistently surfaced in the UI warning dialog instead of escaping unhandled.

## [1.1.0] - 2026-12-22

### Added
- **Interactive Print Preview & Printer Options Dialog** (`PrintPreviewDialog`) triggered directly from the **Print Report** button or **`Ctrl+P`** shortcut:
  - System printer selector (`QPrinterInfo.availablePrinters()`, including *Microsoft Print to PDF*) plus a built-in **Save as PDF (Built-in)** fallback powered by `QPdfWriter`.
  - Printer **Properties** (paper size, duplex mode, resolution DPI, color mode), **Advanced** setup (resolution, duplex, copy collation, header/footer toggle, plain-text clipboard copy), **Page Setup...** (A4, Letter, Legal, A5, A3, orientation, margins), and **Help** dialogs.
  - **Copies** selector, **Print in grayscale (black and white)**, and **Save ink/toner** toggles with instant live preview updates.
  - **Pages to Print**: `All`, `Current`, or custom `Pages` ranges (e.g., `1-3, 5`) plus expandable **More Options** (`All / Odd / Even` subset and `Reverse pages`).
  - **Page Sizing & Handling**: working `Size` (`Fit`, `Actual size`, `Shrink oversized pages`, `Custom Scale %`), `Poster` (tile scale, overlap, cut marks), `Multiple` (2/4/6/9-up with horizontal/vertical order & page borders), and `Booklet` (saddle-stitch spread imposition with left/right binding).
  - **Orientation**: `Auto`, `Portrait`, and `Landscape` with live dimension readout and reflow.
  - **Report Content & Export**: switch between `Full Table & Summary`, `Table & Totals Only`, and `Detailed (with Adjusted Pages)`, plus one-click **Save as PDF...**.
  - Live interactive preview pane with dynamic scale readout, paper dimensions, `<` / slider / `>` navigation, and `Page X of Y` counter.
- **Per-PDF Cost Breakdown & Total Sum Table**:
  - Added `cost_per_paper` and `cost` fields to `DocumentCalculation`.
  - Printable report table now displays `#`, **Name (PDF File)**, **Page Count**, **Paper Count**, **Cost Per Paper (LKR)**, **Cost for PDF (LKR)**, and a highlighted final **Total** row summing all PDFs.
- **Automated Tests**:
  - Added `tests/test_report.py` and Print Preview UI integration tests in `tests/test_ui.py` (61 tests total).

### Fixed
- Fixed high-DPI font double-scaling on the printed report footer (`Page X of Y`) by sizing the footer in canonical 96-DPI pixel units matching the rest of the report across all printer/PDF DPIs.

## [1.0.0] - 2026-12-19

### Added
- **Calculate Tab**
  - Add individual PDF files, scan entire folders recursively, or drag and drop PDFs/folders directly onto the application window.
  - Display each PDF's filename, actual page count, adjusted even page count, pages per side, and individual paper sheet consumption.
  - Automatic odd-to-even page adjustment ($P_{\text{adjusted}} = P + 1$ if odd, else $P$) and per-PDF paper calculation ($\lceil P_{\text{adjusted}} \div (\text{PagesPerSide} \times \text{Sides}) \rceil$).
  - Multi-select checkboxes (including a Select All header checkbox) and **Remove Selected** action.
  - Print options: **Print Side** (`Single Side`, `Double Side (Duplex)`), **Pages per Side** dropdown (`1`, `2`, `4`, `8`, `16`, `32`), and **Print Type** (built-in and user-created).
  - Live **Calculation Rule** panel with dynamic formula examples.
  - **Summary** card showing total files, pages, adjusted pages, pages per paper, total papers to print, auto-loaded price per paper, editable **Manual Price Override** (with one-click reset), and total cost in **LKR**.
  - **Clear / Reset** to wipe loaded PDFs, restore default print options, clear manual overrides, and reload saved settings.
  - **Print Report** supporting PDF export, native printing, and copying a formatted summary to clipboard.
- **Price Settings Tab**
  - Configure prices independently for every `(Print Side × Print Type)` combination.
  - Create custom print types with independent Single Side and Double Side prices, and delete custom types when no longer needed.
  - Reset individual built-in combinations or restore all built-in defaults.
  - Persistent SQLite storage at `%LOCALAPPDATA%\PDFPrintCalculator\settings.db`.
- **Packaging & Quality**
  - Standalone Windows executable build script (`build_exe.py`) powered by PyInstaller.
  - Automated unit and headless PySide6 UI integration test suite (43 tests).
  - GitHub Actions CI workflow for automated testing on Windows.
