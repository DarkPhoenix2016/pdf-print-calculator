# Contributing to PDF Print Calculator

Thank you for your interest in contributing! This guide covers setting up a local development environment, running tests, and submitting pull requests.

## Development Setup

1. **Fork and clone** the repository:
   ```powershell
   git clone https://github.com/DarkPhoenix2016/pdf-print-calculator.git
   cd pdf-print-calculator
   ```

2. **Create a virtual environment and install dependencies**:
   ```powershell
   python -m venv .venv
   .venv\Scripts\pip.exe install -r requirements.txt
   ```

3. **Run the application**:
   ```powershell
   .venv\Scripts\python.exe main.py
   ```

## Running Tests

Run the full unit and headless UI integration test suite before submitting changes:

```powershell
.venv\Scripts\pytest.exe -v
```

## Building the Windows Executable

```powershell
.venv\Scripts\python.exe build_exe.py
```

The generated executable will be placed in `dist/PDFPrintCalculator.exe`.

## Pull Request Guidelines

- Keep changes focused and well-structured across `app/models.py`, `app/calculator.py`, `app/database.py`, `app/pdf_service.py`, and `app/ui/`.
- Add or update unit/UI tests in `tests/` for any new feature or bug fix.
- Update `README.md` and `CHANGELOG.md` when adding user-visible changes.
- Ensure all tests pass cleanly (`pytest -v`).
