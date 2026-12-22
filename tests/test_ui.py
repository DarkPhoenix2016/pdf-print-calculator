"""Headless PySide6 integration tests for MainWindow, CalculatePage, and PriceSettingsPage."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from pypdf import PdfReader, PdfWriter

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

from app.database import PriceSettingsRepository
from app.models import PrintSide, PrintType
from app.report import ReportContentMode
from app.ui.main_window import MainWindow
from app.ui.print_dialog import BUILTIN_PDF_PRINTER_ID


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


def test_end_to_end_calculation_override_settings_and_clear(
    qapp: QApplication, tmp_path: Path
) -> None:
    repo = PriceSettingsRepository(tmp_path / "settings.db")
    window = MainWindow(repository=repo)
    calc = window.calculate_page
    settings = window.settings_page

    # Create 3 PDFs: 15 pages, 48 pages, 7 pages
    f1 = _make_pdf(tmp_path / "Project_Proposal.pdf", 15)
    f2 = _make_pdf(tmp_path / "Lecture_Notes.pdf", 48)
    f3 = _make_pdf(tmp_path / "Report.pdf", 7)

    calc.add_pdf_paths([f1, f2, f3])
    assert calc.pdf_table.rowCount() == 3

    # Verify dropdown contains exactly 1, 2, 4, 8, 16, 32
    assert [
        calc.pages_per_side_combo.itemData(i)
        for i in range(calc.pages_per_side_combo.count())
    ] == [1, 2, 4, 8, 16, 32]

    # Select Double Side, 2 Pages per Side, Black & White (saved default = 10.00)
    calc.print_side_combo.setCurrentIndex(
        calc.print_side_combo.findData(PrintSide.DOUBLE.value)
    )
    calc.pages_per_side_combo.setCurrentIndex(
        calc.pages_per_side_combo.findData(2)
    )
    calc.print_type_combo.setCurrentIndex(
        calc.print_type_combo.findData(PrintType.BLACK_AND_WHITE)
    )

    # 15->16 (4 papers), 48->48 (12 papers), 7->8 (2 papers) => 18 papers * 10.00 = LKR 180.00
    assert calc.pdf_table.item(0, 4).text() == "16"
    assert calc.pdf_table.item(0, 6).text() == "4"
    assert calc.pdf_table.item(1, 6).text() == "12"
    assert calc.pdf_table.item(2, 6).text() == "2"
    assert calc.summary_total_files.text() == "3"
    assert calc.summary_total_pages.text() == "70"
    assert calc.summary_adjusted_pages.text() == "72"
    assert calc.summary_pages_per_paper.text() == "4"
    assert calc.summary_total_papers.text() == "18"
    assert calc.price_spin.value() == pytest.approx(10.00)
    assert calc.summary_total_cost.text() == "LKR 180.00"

    # Pages per side dropdown supports up to 32 (15->16: 1, 48->48: 1, 7->8: 1 => 3 papers)
    calc.pages_per_side_combo.setCurrentIndex(
        calc.pages_per_side_combo.findData(32)
    )
    assert calc.pages_per_side_combo.currentData() == 32
    assert calc.summary_pages_per_paper.text() == "64"
    assert calc.summary_total_papers.text() == "3"
    assert calc.summary_total_cost.text() == "LKR 30.00"

    # Restore 2 pages/side for remaining assertions
    calc.pages_per_side_combo.setCurrentIndex(
        calc.pages_per_side_combo.findData(2)
    )

    # Manual price override -> 15.00 => 18 * 15 = LKR 270.00, DB untouched
    calc.price_spin.setValue(15.00)
    assert calc.is_manual_price_override is True
    assert calc.summary_total_cost.text() == "LKR 270.00"
    assert repo.get_price(PrintSide.DOUBLE, PrintType.BLACK_AND_WHITE) == 10.00

    # Clear manual override restores 10.00
    calc.clear_manual_price_override()
    assert calc.is_manual_price_override is False
    assert calc.price_spin.value() == pytest.approx(10.00)
    assert calc.summary_total_cost.text() == "LKR 180.00"

    # Create a custom print type in Price Settings -> appears live in Calculate tab!
    settings.add_new_print_type("Color - Glossy", 55.00, 50.00)
    glossy_idx = calc.print_type_combo.findData("Color - Glossy")
    assert glossy_idx >= 0
    calc.print_type_combo.setCurrentIndex(glossy_idx)
    assert calc.price_spin.value() == pytest.approx(50.00)
    assert calc.summary_total_cost.text() == "LKR 900.00"

    # Delete custom print type -> Calculate tab falls back gracefully
    settings.delete_custom_print_type("Color - Glossy", confirm=False)
    assert calc.print_type_combo.findData("Color - Glossy") == -1
    assert calc.current_options().print_type == PrintType.BLACK_AND_WHITE

    # Update price in Price Settings tab -> Calculate tab updates live!
    settings.select_for_editing(PrintSide.DOUBLE, PrintType.BLACK_AND_WHITE)
    settings.editor_price_spin.setValue(12.50)
    settings.save_current_editor_price()
    assert calc.price_spin.value() == pytest.approx(12.50)
    assert calc.summary_total_cost.text() == "LKR 225.00"

    # Remove selected PDFs (check row 0 and row 2 -> keep row 1 with 48 pages / 12 papers)
    calc._row_checkboxes[0].setChecked(True)
    calc._row_checkboxes[2].setChecked(True)
    calc.remove_selected_files()
    assert calc.pdf_table.rowCount() == 1
    assert calc.summary_total_papers.text() == "12"
    assert calc.summary_total_cost.text() == "LKR 150.00"

    # Clear / Reset wipes PDFs, resets options, clears manual override, reloads saved price
    calc.price_spin.setValue(99.00)
    assert calc.is_manual_price_override is True
    calc.clear_all()
    assert calc.pdf_table.rowCount() == 0
    assert calc.pages_per_side_combo.currentData() == 1
    assert calc.is_manual_price_override is False
    assert calc.summary_total_files.text() == "0"
    assert calc.summary_total_papers.text() == "0"
    assert calc.summary_total_cost.text() == "LKR 0.00"
    # Default options after reset: Single Side + Black & White (saved = 10.00)
    assert calc.price_spin.value() == pytest.approx(10.00)

    window.close()


def test_print_preview_dialog_options_navigation_and_pdf_export(
    qapp: QApplication, tmp_path: Path
) -> None:
    repo = PriceSettingsRepository(tmp_path / "settings.db")
    window = MainWindow(repository=repo)
    calc = window.calculate_page

    # Create enough PDFs to span multiple printed pages so navigation & page ranges are exercised
    pdf_paths = [
        _make_pdf(tmp_path / f"Document_{i:02d}.pdf", (i % 9) + 3)
        for i in range(1, 36)
    ]
    calc.add_pdf_paths(pdf_paths)
    calc.print_side_combo.setCurrentIndex(
        calc.print_side_combo.findData(PrintSide.DOUBLE.value)
    )
    calc.pages_per_side_combo.setCurrentIndex(
        calc.pages_per_side_combo.findData(2)
    )

    dlg = calc.create_print_dialog()
    assert dlg.windowTitle() == "Print"
    assert dlg.printer_combo.findData(BUILTIN_PDF_PRINTER_ID) >= 0

    # Default A4 Portrait dimensions & multiple pages
    assert dlg.dimensions_label.text() == "8.27 x 11.69 Inches"
    total_sheets = dlg._renderer.sheet_count
    assert total_sheets >= 2
    assert dlg.page_counter_label.text() == f"Page 1 of {total_sheets}"

    # Navigate to page 2 via next button
    dlg.next_page_btn.click()
    assert dlg.page_counter_label.text() == f"Page 2 of {total_sheets}"
    assert dlg.preview_canvas.current_sheet == 1

    # Switch to Landscape -> dimensions flip
    dlg.orient_landscape_radio.setChecked(True)
    assert dlg.dimensions_label.text() == "11.69 x 8.27 Inches"

    # Switch back to Portrait and test Custom Scale
    dlg.orient_portrait_radio.setChecked(True)
    dlg.size_custom_radio.setChecked(True)
    dlg.custom_scale_spin.setValue(85)
    assert dlg.scale_label.text() == "Scale: 85%"

    # Toggle Grayscale, Save ink/toner, and Report Content modes
    dlg.grayscale_check.setChecked(True)
    dlg.save_ink_check.setChecked(True)
    dlg.content_mode_combo.setCurrentIndex(
        dlg.content_mode_combo.findData(ReportContentMode.TABLE_ONLY)
    )
    dlg.content_mode_combo.setCurrentIndex(
        dlg.content_mode_combo.findData(ReportContentMode.FULL)
    )

    # Test Multiple (2-up) & Booklet & Poster modes cleanly
    dlg.mode_multiple_btn.click()
    assert dlg.sizing_stack.currentIndex() == 2
    dlg.mode_booklet_btn.click()
    assert dlg.sizing_stack.currentIndex() == 3
    dlg.mode_poster_btn.click()
    assert dlg.sizing_stack.currentIndex() == 1
    dlg.mode_size_btn.click()
    assert dlg.sizing_stack.currentIndex() == 0

    # Export specific page range "1" -> output PDF must exist and have 1 page
    dlg.pages_range_radio.setChecked(True)
    dlg.pages_range_edit.setText("1")
    out_pdf_single = tmp_path / "single_page_report.pdf"
    dlg.export_to_pdf(str(out_pdf_single))
    assert out_pdf_single.exists()
    assert len(PdfReader(str(out_pdf_single)).pages) == 1

    # Export all pages -> output PDF matches full sheet count
    dlg.pages_all_radio.setChecked(True)
    out_pdf_all = tmp_path / "full_report.pdf"
    dlg.export_to_pdf(str(out_pdf_all))
    assert out_pdf_all.exists()
    assert len(PdfReader(str(out_pdf_all)).pages) == dlg._renderer.sheet_count

    dlg.close()
    window.close()
