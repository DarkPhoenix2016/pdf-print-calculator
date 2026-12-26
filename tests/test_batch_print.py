"""Tests for Batch Print engine, DEVMODE summarization, PDF preview, and UI sync."""

from __future__ import annotations

import ctypes
import os
from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.batch_print import (
    BatchPrintItem,
    BatchPrintSettings,
    PdfSheetComposer,
    calculate_batch_summary,
    execute_batch_print,
    nup_grid_for,
)
from app.database import PriceSettingsRepository
from app.models import PdfDocument, PdfPrintOverride, PrintOptions, PrintSide, PrintType
from app.report import build_report_html
from app.ui.main_window import MainWindow
from app.ui.pdf_settings_dialog import PdfOptionsDialog
from app.ui.print_dialog import BUILTIN_PDF_PRINTER_ID
from app.win_print import IS_WINDOWS, summarize_devmode


@pytest.fixture(scope="session")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _make_pdf(path: Path, pages: int) -> str:
    writer = PdfWriter()
    for _ in range(pages):
        writer.add_blank_page(width=595, height=842)
    with path.open("wb") as handle:
        writer.write(handle)
    return str(path)


@pytest.mark.skipif(not IS_WINDOWS, reason="Win32 DEVMODEW layout is Windows-specific")
def test_devmode_struct_size_and_summary() -> None:
    from app.win_print import (
        DEVMODEW,
        DMCOLOR_MONOCHROME,
        DMDUP_VERTICAL,
        DMORIENT_LANDSCAPE,
        DM_COLOR,
        DM_COPIES,
        DM_DUPLEX,
        DM_ORIENTATION,
        DM_PAPERSIZE,
    )

    assert ctypes.sizeof(DEVMODEW) == 220

    dm = DEVMODEW()
    dm.dmSize = ctypes.sizeof(DEVMODEW)
    dm.dmFields = DM_ORIENTATION | DM_PAPERSIZE | DM_COLOR | DM_DUPLEX | DM_COPIES
    dm.dmOrientation = DMORIENT_LANDSCAPE
    dm.dmPaperSize = 9  # A4
    dm.dmColor = DMCOLOR_MONOCHROME
    dm.dmDuplex = DMDUP_VERTICAL
    dm.dmCopies = 3

    res = summarize_devmode(bytes(dm))
    assert res.orientation == "landscape"
    assert res.is_grayscale is True
    assert res.is_duplex is True
    assert res.copies == 3
    assert "Landscape" in res.summary
    assert "A4" in res.summary
    assert "B&W" in res.summary
    assert "Duplex" in res.summary
    assert "3x" in res.summary


def test_nup_grid_orientations() -> None:
    assert nup_grid_for(1, False) == (1, 1)
    assert nup_grid_for(2, False) == (1, 2)
    assert nup_grid_for(2, True) == (2, 1)
    assert nup_grid_for(4, False) == (2, 2)
    assert nup_grid_for(8, True) == (4, 2)


def test_calculate_batch_summary_respects_included_ranges_and_copies() -> None:
    items = [
        BatchPrintItem(
            document=PdfDocument("/tmp/a.pdf", "a.pdf", 10),
            included=True,
            copies=2,
            page_range="1-4",  # 4 pages -> 2 papers/copy * 2 copies = 4 papers
        ),
        BatchPrintItem(
            document=PdfDocument("/tmp/b.pdf", "b.pdf", 7),
            included=False,  # unchecked => excluded
            copies=1,
        ),
        BatchPrintItem(
            document=PdfDocument("/tmp/c.pdf", "c.pdf", 5),
            included=True,
            copies=1,  # 5->6 pages -> 3 papers (single side, 2/side)
        ),
    ]
    opts = PrintOptions(
        print_side=PrintSide.SINGLE,
        pages_per_side=2,
        print_type=PrintType.BLACK_AND_WHITE,
    )
    summary = calculate_batch_summary(items, opts, price_per_paper=10.00)
    assert summary.total_files == 2
    assert summary.items[0].document.file_name == "a.pdf (×2)"
    assert summary.items[0].paper_count == 4
    assert summary.items[0].cost == 40.00
    assert summary.items[1].document.file_name == "c.pdf"
    assert summary.items[1].paper_count == 3
    assert summary.items[1].cost == 30.00
    assert summary.total_papers == 7
    assert summary.total_cost == 70.00


def test_pdf_sheet_composer_renders_pages_and_nup(qapp: QApplication, tmp_path: Path) -> None:
    pdf_path = _make_pdf(tmp_path / "sample.pdf", 5)
    composer = PdfSheetComposer(pdf_path)
    try:
        assert composer.page_count == 5
        pages = [1, 2, 3, 4, 5]
        assert composer.sheet_side_count(pages, pages_per_side=2) == 3

        img = composer.render_sheet_side_image(
            selected_pages=pages,
            side_index=0,
            width_px=400,
            height_px=280,
            pages_per_side=2,
            grayscale=True,
            draw_cell_borders=True,
        )
        assert not img.isNull()
        assert img.width() == 400
        assert img.height() == 280
    finally:
        composer.close()


def test_batch_print_page_sync_preview_reorder_and_combined_pdf_with_summary(
    qapp: QApplication, tmp_path: Path
) -> None:
    repo = PriceSettingsRepository(tmp_path / "settings.db")
    window = MainWindow(repository=repo)
    calc = window.calculate_page
    batch = window.batch_print_page

    f1 = _make_pdf(tmp_path / "Doc_Alpha.pdf", 3)
    f2 = _make_pdf(tmp_path / "Doc_Beta.pdf", 2)
    f3 = _make_pdf(tmp_path / "Doc_Gamma.pdf", 4)

    # Add 2 PDFs on Calculate tab -> auto-synced to Batch Print tab
    calc.add_pdf_paths([f1, f2])
    assert batch.queue_table.rowCount() == 2
    assert batch.items[0].document.file_name == "Doc_Alpha.pdf"
    assert batch.preview_title_label.text() == "Doc_Alpha.pdf"
    assert batch.pdf_page_label.text() == "Page 1 of 3"

    # Switch to Batch Print via Calculate button
    calc.batch_print_btn.click()
    assert window.stack.currentWidget() is batch

    # Add a 3rd PDF directly inside Batch Print -> synced back to Calculate!
    batch.add_pdf_paths([f3])
    assert batch.queue_table.rowCount() == 3
    assert calc.pdf_table.rowCount() == 3

    # Reorder row 0 down -> Doc_Beta becomes row 0, Doc_Alpha becomes row 1
    batch.queue_table.selectRow(0)
    batch.move_selected_row(1)
    assert [i.document.file_name for i in batch.items] == [
        "Doc_Beta.pdf",
        "Doc_Alpha.pdf",
        "Doc_Gamma.pdf",
    ]
    assert [d.file_name for d in calc.documents] == [
        "Doc_Beta.pdf",
        "Doc_Alpha.pdf",
        "Doc_Gamma.pdf",
    ]

    # Remove selected row (Doc_Alpha at index 1)
    batch.remove_selected_row()
    assert [i.document.file_name for i in batch.items] == ["Doc_Beta.pdf", "Doc_Gamma.pdf"]
    assert calc.pdf_table.rowCount() == 2

    # Switch preview tab to End Summary Page and back
    batch.preview_summary_tab.click()
    assert batch.preview_stack.currentIndex() == 1
    assert batch._summary_renderer is not None
    batch.preview_pdf_tab.click()
    assert batch.preview_stack.currentIndex() == 0

    # Execute batch print to Built-in PDF with auto-summary enabled:
    # Doc_Beta (2 pages) + Doc_Gamma (4 pages) + Summary Report (1 page) = 7 pages!
    out_pdf = tmp_path / "batch_with_summary.pdf"
    batch.auto_summary_check.setChecked(True)
    result = batch.run_batch_to_pdf(str(out_pdf))
    assert result.printed_pdfs == 2
    assert result.summary_printed is True
    assert result.total_physical_sides == 7
    assert out_pdf.exists()
    assert len(PdfReader(str(out_pdf)).pages) == 7

    # Also test execute_batch_print with summary disabled -> 6 pages only
    out_pdf_no_sum = tmp_path / "batch_no_summary.pdf"
    settings = BatchPrintSettings(
        printer_name=BUILTIN_PDF_PRINTER_ID,
        print_side=PrintSide.SINGLE,
        pages_per_side=1,
        include_summary_page=False,
    )
    res_no_sum = execute_batch_print(
        items=batch.items,
        settings=settings,
        print_options=calc.current_options(),
        price_per_paper=10.00,
        output_pdf_path=str(out_pdf_no_sum),
    )
    assert res_no_sum.summary_printed is False
    assert len(PdfReader(str(out_pdf_no_sum)).pages) == 6

    window.close()


def test_per_pdf_print_options_override_pricing_report_and_cross_tab_sync(
    qapp: QApplication, tmp_path: Path
) -> None:
    """Verify individual PDF Side/Pages-per-Side/Print-Type/Price overrides across Calculate, Batch Print, and Report."""
    repo = PriceSettingsRepository(tmp_path / "settings.db")
    window = MainWindow(repository=repo)
    calc = window.calculate_page
    batch = window.batch_print_page

    # Cover.pdf (4 pages) & Notes.pdf (15 pages)
    f_cover = _make_pdf(tmp_path / "Cover.pdf", 4)
    f_notes = _make_pdf(tmp_path / "Notes.pdf", 15)
    calc.add_pdf_paths([f_cover, f_notes])

    # Main default options: Double Side, 2 pages/side, Black & White (LKR 10.00/paper)
    calc.print_side_combo.setCurrentIndex(
        calc.print_side_combo.findData(PrintSide.DOUBLE.value)
    )
    calc.pages_per_side_combo.setCurrentIndex(
        calc.pages_per_side_combo.findData(2)
    )
    calc.print_type_combo.setCurrentIndex(
        calc.print_type_combo.findData(PrintType.BLACK_AND_WHITE)
    )

    # Without overrides: Cover=1 paper (10.00), Notes=4 papers (40.00) -> 5 papers, LKR 50.00
    assert calc.summary_total_papers.text() == "5"
    assert calc.summary_total_cost.text() == "LKR 50.00"

    # Configure Cover.pdf via PdfOptionsDialog: Single Side, 1 page/side, Color - Laser (40.00/paper)
    dlg = PdfOptionsDialog(
        document=calc.documents[0],
        repository=repo,
        default_options=calc.current_options(),
        default_price=calc.price_spin.value(),
    )
    dlg.print_side_combo.setCurrentIndex(
        dlg.print_side_combo.findData(PrintSide.SINGLE.value)
    )
    dlg.pages_per_side_combo.setCurrentIndex(
        dlg.pages_per_side_combo.findData(1)
    )
    dlg.print_type_combo.setCurrentIndex(
        dlg.print_type_combo.findData(PrintType.COLOR_LASER)
    )
    assert dlg.price_spin.value() == pytest.approx(40.00)
    cover_override = dlg.build_override()
    assert cover_override is not None
    dlg.close()

    # Apply override on Calculate -> Cover=4 papers * 40 = 160.00, Notes=4 papers * 10 = 40.00 -> Total 8 papers, LKR 200.00!
    calc.set_pdf_override(f_cover, cover_override)
    assert calc.pdf_table.item(0, 5).text() == "1"
    assert calc.pdf_table.item(0, 6).text() == "4"
    assert calc.pdf_table.item(1, 5).text() == "2"
    assert calc.pdf_table.item(1, 6).text() == "4"
    assert calc.summary_total_papers.text() == "8"
    assert calc.summary_total_cost.text() == "LKR 200.00"

    # Verify HTML report contains both individual rates (40.00 and 10.00), costs (160.00 and 40.00), and mixed total (LKR 200.00)
    html = build_report_html(calc._last_summary, calc.current_options())
    assert "40.00" in html
    assert "160.00" in html
    assert "10.00" in html
    assert "LKR 200.00" in html
    assert "Color - Laser" in html
    assert "Mixed (per-PDF)" in html

    # Verify synced automatically to Batch Print tab!
    assert batch.items[0].print_override == cover_override
    assert batch.items[1].print_override is None
    assert batch.cost_pill.text() == "LKR 200.00"

    # Batch print to PDF uses Cover=1/side (4 sides) + Notes=2/side (8 sides for 15 pages) + 1 summary = 13 pages!
    out_pdf = tmp_path / "mixed_batch.pdf"
    result = batch.run_batch_to_pdf(str(out_pdf))
    assert result.printed_pdfs == 2
    assert result.summary_printed is True
    assert len(PdfReader(str(out_pdf)).pages) == 13

    # Clear override from Batch Print -> syncs back to Calculate (back to 5 papers, LKR 50.00)
    batch.set_item_print_override(0, None)
    assert calc.summary_total_papers.text() == "5"
    assert calc.summary_total_cost.text() == "LKR 50.00"

    window.close()
