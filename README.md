# PDF Print Calculator

[![Release](https://img.shields.io/github/v/release/DarkPhoenix2016/pdf-print-calculator?style=flat-square&color=2563eb)](https://github.com/DarkPhoenix2016/pdf-print-calculator/releases/latest)
[![CI](https://img.shields.io/github/actions/workflow/status/DarkPhoenix2016/pdf-print-calculator/ci.yml?branch=main&style=flat-square&label=tests)](https://github.com/DarkPhoenix2016/pdf-print-calculator/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776ab?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![PySide6](https://img.shields.io/badge/GUI-PySide6-41cd52?style=flat-square&logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![License: MIT](https://img.shields.io/badge/License-MIT-0f172a?style=flat-square)](LICENSE)

A modern Windows desktop application built with **PySide6**, **pypdf**, and **SQLite** to count PDF pages, calculate paper sheet consumption individually for each document, and estimate total printing costs in **LKR**.

---

## Screenshots

### Calculate Tab
![Calculate Tab](docs/screenshots/calculate.png)

### Batch Print Tab
![Batch Print Tab](docs/screenshots/batch_print.png)

### Price Settings Tab
![Price Settings Tab](docs/screenshots/price_settings.png)

### Print Preview & Printer Options
![Print Preview Dialog](docs/screenshots/print_preview.png)

---

## Features

### 1. Calculate Tab
- **Flexible PDF Loading**: Add individual PDF files, scan an entire folder (recursively), or drag and drop PDFs/folders directly onto the window — including AES-128 and AES-256 owner-restricted PDFs and Unicode filenames.
- **Per-Document Breakdown & Individual Overrides (`⚙`)**: Displays each PDF's filename, actual page count, adjusted even page count, selected pages per side, and individual paper consumption. Click the **⚙** gear icon on any PDF row to override its **Print Side**, **Pages per Side**, **Print Type**, or **Price per Paper** independently of the main options.
- **Multi-Select Removal**: Select multiple PDFs using row checkboxes (or the Select All header checkbox) and remove them in one click.
- **Printing Options**:
  - **Print Side**: `Single Side` / `Double Side (Duplex)`
  - **Pages per Side**: Dropdown with `1`, `2`, `4`, `8`, `16`, `32`
  - **Print Type**: Built-in (`Color - Laser`, `Color - Ink Jet`, `Black & White`) plus any custom print types you create
- **Live Summary & Manual Override**:
  - Auto-loads the saved price per paper from SQLite for the active `(Print Side, Print Type)` combination.
  - Edit the price spinbox directly anytime for a **Manual Price Override** without altering your saved settings (with a one-click reset back to the saved price).
  - Displays total files, total pages, adjusted pages, pages per paper, **Total Papers to Print**, and **Total Cost (LKR)** (with exact mixed-rate totals when per-PDF overrides are active).
- **Clear / Reset**: Removes all loaded PDFs, resets printing options to defaults, clears any manual price override, and reloads default saved pricing.
- **Print Report & Live Print Preview (`Ctrl+P`)**: Opens a full-featured Print Preview dialog with system printer selection, copies, grayscale & ink-saver modes, page ranges (`All` / `Current` / `Pages` + odd/even/reverse), sizing & handling (`Size` / `Poster` / `Multiple` / `Booklet`), orientation, page setup, and direct PDF export. The generated report includes a complete table of **PDF File Name**, **Page Count**, **Paper Count**, **Cost Per Paper**, **Cost for PDF**, and a final **Total** sum row.
- **Batch Print Shortcut**: Click **Batch Print PDFs** to jump straight into the Batch Print workspace with all loaded files, options, and per-PDF overrides synced automatically.

### 2. Batch Print Tab
- **PDF Queue Management**: Add files, scan folders, drag and drop PDFs, remove items, reorder the queue (`↑`/`↓`), toggle per-file inclusion, and set inline **Copies** per PDF.
- **Live PDF & Summary Preview Panel**: Powered by `PySide6.QtPdf`, preview real rendered pages of any selected PDF (with per-PDF page range, orientation, `< / slider / >` page navigation, and live N-up + grayscale preview), or switch to **End Summary Page** to inspect the exact receipt printed at the end.
- **Per-PDF Print Options (`⚙`) & Native Windows Printer Driver Settings (`Driver...`)**:
  - Click **⚙** on any row to customize **Print Side**, **Pages per Side**, **Print Type**, and **Price** for that PDF (synced two-way with the Calculate tab).
  - Click **Driver...** (per PDF) or **Driver Properties...** (global) to open the real Windows printer-specific Printing Preferences dialog (`DocumentPropertiesW`), capturing the full `DEVMODEW` buffer and printing natively via Windows GDI to preserve trays, media types, duplexing, and quality profiles.
- **Auto-Print End Summary Report**: Enabled by default — prints all selected PDFs in order and automatically prints the full cost & paper summary report at the end (or exports everything + summary into one combined PDF via **Save as PDF (Built-in)**).

### 3. Price Settings Tab
- **Independent Pricing**: Configure prices per paper independently for every `(Print Side × Print Type)` combination.
- **Custom Print Types**: Click **+ Add Print Type** to create new print types (e.g., *Color - Glossy*, *Photo Paper*, *Draft B&W*) with custom Single Side and Double Side prices, and delete custom types anytime.
- **Persistent SQLite Storage**: All custom print types and configured prices are saved automatically in `%LOCALAPPDATA%\PDFPrintCalculator\settings.db` and remembered across restarts.
- **Quick Reset**: Reset any built-in combination individually or restore all built-in default example prices in one click.

---

## Calculation Logic

Paper consumption is calculated **individually for each PDF** and then summed together so separate documents are never treated as one continuous print job.

### Step 1 — Adjust Page Count (Odd → Next Even)

$$
P_{\text{adjusted}} =
\begin{cases}
P + 1 & \text{if } P \text{ is odd} \\
P & \text{if } P \text{ is even}
\end{cases}
$$

### Step 2 — Calculate Paper Count per PDF

$$
\text{PaperCount} = \left\lceil \frac{P_{\text{adjusted}}}{\text{PagesPerSide} \times \text{Sides}} \right\rceil
$$

### Step 3 — Total Printing Cost (LKR)

$$
\text{TotalCost} = \left(\sum \text{PaperCount}_i\right) \times \text{PricePerPaper}
$$

**Worked Example:**
- Original PDF: **15 pages** → Adjusted pages: **16**
- Print Side: **Double Side** (`Sides = 2`), Pages per Side: **2**
- $\text{PaperCount} = 16 \div (2 \times 2) = \mathbf{4\text{ papers}}$

---

## Default Example Prices

These example rates are seeded on first launch and can be edited anytime in **Price Settings**:

| Print Side  | Print Type      | Price / Paper (LKR) |
| ----------- | --------------- | ------------------: |
| Single Side | Color - Laser   |               40.00 |
| Single Side | Color - Ink Jet |               30.00 |
| Single Side | Black & White   |               10.00 |
| Double Side | Color - Laser   |               38.00 |
| Double Side | Color - Ink Jet |               28.00 |
| Double Side | Black & White   |               10.00 |

---

## Quick Start

### Option A — Download Windows Executable (Recommended)
1. Download `PDFPrintCalculator.exe` from the [Latest Release](https://github.com/DarkPhoenix2016/pdf-print-calculator/releases/latest).
2. Double-click `PDFPrintCalculator.exe` to launch — no Python installation required.

### Option B — Run From Source

```powershell
git clone https://github.com/DarkPhoenix2016/pdf-print-calculator.git
cd pdf-print-calculator
python -m venv .venv
.venv\Scripts\pip.exe install -r requirements.txt
.venv\Scripts\python.exe main.py
```

---

## Development

### Running Tests

```powershell
.venv\Scripts\pytest.exe -v
```

### Building the Standalone Windows `.exe`

```powershell
.venv\Scripts\python.exe build_exe.py
```

The single-file executable is generated at `dist\PDFPrintCalculator.exe`.

---

## Tech Stack & Project Structure

| Component          | Technology              |
| ------------------ | ----------------------- |
| Desktop GUI        | PySide6 (Qt 6 + QtPdf)  |
| PDF Page Counting  | pypdf[crypto]           |
| Native Win32 Print | winspool.drv + gdi32    |
| Settings Storage   | SQLite                  |
| Core Calculations  | Python 3.12             |
| Windows Executable | PyInstaller             |
| Automated Testing  | pytest                  |

```text
pdf-print-calculator/
├── main.py                        # Application entry point
├── build_exe.py                   # PyInstaller Windows .exe build script
├── pyproject.toml                 # Project metadata & pytest config
├── requirements.txt               # Python dependencies
├── app/
│   ├── __init__.py                # App version & metadata
│   ├── models.py                  # Print options, per-PDF overrides & dataclasses
│   ├── calculator.py              # Pure page/paper/cost calculation engine
│   ├── pdf_service.py             # PDF page counting & folder scanning (pypdf + AES)
│   ├── report.py                  # Report HTML, text summary & pagination helpers
│   ├── win_print.py               # Win32 DEVMODEW driver dialogs & GDI printing
│   ├── batch_print.py             # Batch print engine & QtPdf N-up sheet composer
│   ├── database.py                # SQLite persistence for print types & prices
│   └── ui/
│       ├── icons.py               # Crisp inline SVG icons
│       ├── styles.py              # Light Fusion palette & QSS stylesheet
│       ├── main_window.py         # Sidebar navigation & two-way tab sync
│       ├── calculate_page.py      # Calculate workspace & per-PDF options trigger
│       ├── batch_print_page.py    # Batch Print queue, driver setup & live PDF preview
│       ├── pdf_settings_dialog.py # Per-PDF Print Side/Pages/Type/Price modal
│       ├── print_dialog.py        # Live Print Preview & Printer Options dialog
│       ├── settings_page.py       # Price Settings & custom print types UI
│       └── about_page.py          # Formula & app information page
├── tests/
│   ├── test_calculator.py         # Calculation logic unit tests
│   ├── test_database.py           # SQLite persistence unit tests
│   ├── test_pdf_service.py        # PDF reader, folder scan & AES encryption tests
│   ├── test_report.py             # Report table, cost & page-range tests
│   ├── test_batch_print.py        # DEVMODEW, QtPdf rendering, per-PDF overrides & batch tests
│   └── test_ui.py                 # Headless PySide6 UI integration tests
└── .github/
    └── workflows/ci.yml           # Automated Windows test workflow
```

---

## Contributing & License

- Contributions are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md).
- Release history is tracked in [CHANGELOG.md](CHANGELOG.md).
- Security reporting instructions are in [SECURITY.md](SECURITY.md).
- Licensed under the [MIT License](LICENSE).
