"""PDF file discovery and page counting powered by pypdf."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Sequence

from pypdf import PdfReader
from pypdf.errors import DependencyError, PyPdfError

from app.models import PdfDocument


@dataclass
class PdfLoadResult:
    """Outcome of loading one or more PDF files."""

    documents: list[PdfDocument] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)
    skipped_duplicates: int = 0


def _natural_sort_key(path: Path) -> list[object]:
    parts = re.split(r"(\d+)", str(path).lower())
    return [int(part) if part.isdigit() else part for part in parts]


def normalize_file_path(file_path: str | os.PathLike[str]) -> str:
    """Return a canonical normalized path string for deduplication."""
    return os.path.normcase(os.path.abspath(os.fspath(file_path)))


def count_pdf_pages(file_path: str | os.PathLike[str]) -> int:
    """Read a PDF file and return its actual page count."""
    path = Path(file_path)
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {path}")

    reader = PdfReader(str(path))
    if reader.is_encrypted:
        # Many printable PDFs use an empty user password with owner restrictions.
        decrypt_result = reader.decrypt("")
        if not decrypt_result:
            raise ValueError("PDF is password-protected and cannot be read.")

    return len(reader.pages)


def find_pdfs_in_folder(folder_path: str | os.PathLike[str], recursive: bool = True) -> list[Path]:
    """Discover all PDF files within a folder, sorted naturally."""
    root = Path(folder_path)
    if not root.is_dir():
        raise NotADirectoryError(f"Folder not found: {root}")

    iterator = root.rglob("*") if recursive else root.iterdir()
    pdf_paths = [
        p for p in iterator
        if p.is_file() and p.suffix.lower() == ".pdf"
    ]
    pdf_paths.sort(key=_natural_sort_key)
    return pdf_paths


def load_pdf_files(
    file_paths: Sequence[str | os.PathLike[str]],
    existing_paths: Iterable[str] = (),
) -> PdfLoadResult:
    """Load multiple PDF files, counting pages and tracking errors/duplicates."""
    seen = {normalize_file_path(p) for p in existing_paths}
    result = PdfLoadResult()

    for raw_path in file_paths:
        path = Path(raw_path)
        norm_key = normalize_file_path(path)
        if norm_key in seen:
            result.skipped_duplicates += 1
            continue

        if path.suffix.lower() != ".pdf":
            result.errors.append((path.name or str(path), "Not a PDF file."))
            continue

        try:
            page_count = count_pdf_pages(path)
        except (
            PyPdfError,
            DependencyError,
            NotImplementedError,
            FileNotFoundError,
            PermissionError,
            ValueError,
            OSError,
        ) as exc:
            result.errors.append((path.name or str(path), str(exc)))
            continue

        seen.add(norm_key)
        result.documents.append(
            PdfDocument(
                file_path=os.path.abspath(str(path)),
                file_name=path.name,
                page_count=page_count,
            )
        )

    return result


def load_pdfs_from_folder(
    folder_path: str | os.PathLike[str],
    existing_paths: Iterable[str] = (),
    recursive: bool = True,
) -> PdfLoadResult:
    """Discover and load all PDF files inside a folder."""
    pdf_paths = find_pdfs_in_folder(folder_path, recursive=recursive)
    return load_pdf_files(pdf_paths, existing_paths=existing_paths)
