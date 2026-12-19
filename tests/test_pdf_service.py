"""Unit tests for PDF loading and page counting with pypdf."""

from pathlib import Path

from pypdf import PdfWriter

from app.pdf_service import (
    count_pdf_pages,
    load_pdf_files,
    load_pdfs_from_folder,
)


def _create_sample_pdf(path: Path, num_pages: int) -> Path:
    writer = PdfWriter()
    for _ in range(num_pages):
        writer.add_blank_page(width=595, height=842)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as handle:
        writer.write(handle)
    return path


def test_count_and_load_individual_pdfs(tmp_path: Path) -> None:
    p1 = _create_sample_pdf(tmp_path / "Project_Proposal.pdf", 15)
    p2 = _create_sample_pdf(tmp_path / "Lecture_Notes.pdf", 48)

    assert count_pdf_pages(p1) == 15
    assert count_pdf_pages(p2) == 48

    result = load_pdf_files([p1, p2, p1])
    assert len(result.documents) == 2
    assert result.skipped_duplicates == 1
    assert result.errors == []
    assert [d.page_count for d in result.documents] == [15, 48]


def test_load_folder_recursively_and_handle_corrupt_files(tmp_path: Path) -> None:
    _create_sample_pdf(tmp_path / "root_doc.pdf", 7)
    _create_sample_pdf(tmp_path / "sub" / "nested_doc.pdf", 12)
    bad_pdf = tmp_path / "corrupt.pdf"
    bad_pdf.write_bytes(b"not a real pdf document")
    (tmp_path / "notes.txt").write_text("ignore me", encoding="utf-8")

    result = load_pdfs_from_folder(tmp_path)
    loaded_names = sorted(doc.file_name for doc in result.documents)
    assert loaded_names == ["nested_doc.pdf", "root_doc.pdf"]
    assert len(result.errors) == 1
    assert result.errors[0][0] == "corrupt.pdf"
