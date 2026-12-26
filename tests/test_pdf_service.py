"""Unit tests for PDF loading and page counting with pypdf."""

from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.errors import DependencyError

from app.pdf_service import (
    count_pdf_pages,
    load_pdf_files,
    load_pdfs_from_folder,
)


def _create_sample_pdf(
    path: Path,
    num_pages: int,
    *,
    user_password: str | None = None,
    owner_password: str | None = None,
    algorithm: str = "AES-128",
) -> Path:
    writer = PdfWriter()
    for _ in range(num_pages):
        writer.add_blank_page(width=595, height=842)
    if user_password is not None or owner_password is not None:
        writer.encrypt(
            user_password=user_password or "",
            owner_password=owner_password,
            algorithm=algorithm,
        )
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


@pytest.mark.parametrize("algorithm", ["AES-128", "AES-256"])
def test_load_aes_encrypted_owner_restricted_pdf_with_unicode_name(
    tmp_path: Path, algorithm: str
) -> None:
    pdf_path = _create_sample_pdf(
        tmp_path / f"6 ශ්‍රේණිය - ගණිතය ({algorithm}).pdf",
        9,
        user_password="",
        owner_password="owner-secret",
        algorithm=algorithm,
    )

    assert count_pdf_pages(pdf_path) == 9

    result = load_pdf_files([pdf_path])
    assert result.errors == []
    assert len(result.documents) == 1
    assert result.documents[0].page_count == 9
    assert result.documents[0].file_name == pdf_path.name


def test_load_password_protected_aes_pdf_reports_error(tmp_path: Path) -> None:
    locked_pdf = _create_sample_pdf(
        tmp_path / "locked.pdf",
        4,
        user_password="secret",
        owner_password="owner-secret",
        algorithm="AES-128",
    )

    result = load_pdf_files([locked_pdf])
    assert result.documents == []
    assert len(result.errors) == 1
    assert result.errors[0][0] == "locked.pdf"
    assert "password-protected" in result.errors[0][1].lower()


def test_load_pdf_files_catches_pypdf_dependency_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    pdf_path = _create_sample_pdf(tmp_path / "aes_doc.pdf", 3)

    def _raise_dependency_error(_path: Path) -> int:
        raise DependencyError("cryptography>=3.1 is required for AES algorithm")

    monkeypatch.setattr("app.pdf_service.count_pdf_pages", _raise_dependency_error)

    result = load_pdf_files([pdf_path])
    assert result.documents == []
    assert len(result.errors) == 1
    assert result.errors[0][0] == "aes_doc.pdf"
    assert "cryptography" in result.errors[0][1]
