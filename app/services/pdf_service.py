import os
from typing import Any
import pymupdf  # Modern PyMuPDF library for reading PDF documents


def extract_text_from_pdf(file_path: str) -> dict[str, Any]:
    """
    Opens a PDF file and extracts clean text page by page.

    Args:
        file_path: The disk location of the uploaded PDF file.

    Returns:
        A dictionary containing file metadata, total pages, and a list of page texts.
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"PDF file not found at path: {file_path}")

    pages_content: list[dict[str, Any]] = []
    full_text_parts: list[str] = []

    # Open the PDF document using PyMuPDF
    doc = pymupdf.open(file_path)
    total_pages = len(doc)

    try:
        # Loop through every page, starting page numbering at 1 (human-readable)
        for page_number, page in enumerate(doc, start=1):
            raw_text = page.get_text("text")
            cleaned_text = raw_text.strip()

            pages_content.append(
                {
                    "page_number": page_number,
                    "text": cleaned_text,
                    "character_count": len(cleaned_text),
                }
            )

            if cleaned_text:
                full_text_parts.append(f"--- Page {page_number} ---\n{cleaned_text}")
    finally:
        # Always close the PDF file handle even if an error happens
        doc.close()

    return {
        "file_name": os.path.basename(file_path),
        "total_pages": total_pages,
        "pages": pages_content,
        "combined_text": "\n\n".join(full_text_parts),
    }