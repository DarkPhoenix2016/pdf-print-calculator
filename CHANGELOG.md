# Changelog

All notable changes to **PDF Print Calculator** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
