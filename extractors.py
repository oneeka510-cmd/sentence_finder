"""
extractors.py
-------------
This file's only job: given a file path, return the plain text inside it.

Think of it as four separate "readers", one per file type:
  - .docx           -> read directly with python-docx
  - .doc            -> convert to .docx first (using LibreOffice), then read that
  - .pdf            -> try normal text extraction first; if a page has no text
                        (meaning it's a scanned image), fall back to OCR on that page
  - image files     -> (.jpg, .png, .bmp, .tiff, etc) run OCR directly, since a
                        standalone image has no "real text" to try first

Nothing here is saved to disk permanently - any converted files are
written to a temporary folder that gets deleted automatically.
"""

import os
import subprocess
import sys
import tempfile
from urllib.parse import unquote, urlparse

import fitz  # this is the import name for the PyMuPDF library
import pytesseract
from docx import Document
from PIL import Image

# Image file extensions we'll treat as "run OCR directly on this" -
# these are all formats Pillow (the Python image library we use) can
# open natively.
SUPPORTED_IMAGE_EXTENSIONS = {
    ".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".tif", ".gif", ".webp",
}

# Tesseract "Page Segmentation Mode" (PSM) setting. The default mode
# (fully automatic layout detection) can scramble reading order on
# scanned tables/forms - it sometimes reads across columns instead of
# down them, mixing up which label goes with which value.
# PSM 6 ("assume a single uniform block of text") tends to preserve
# reading order more reliably for structured documents like forms and
# simple tables, which is why we use it as our default here.
TESSERACT_CONFIG = "--psm 6"


def _configure_tesseract_path() -> None:
    """
    Tell pytesseract exactly where the Tesseract program is installed,
    WITHOUT requiring it to be added to the system PATH.

    This only matters on Windows - on Mac/Linux, package managers like
    brew/apt already put tesseract somewhere Python can find it
    automatically, so this function does nothing there.

    If pytesseract can already find tesseract on its own (e.g. it IS
    on PATH), we leave it alone.
    """
    if sys.platform != "win32":
        return

    if pytesseract.pytesseract.tesseract_cmd not in ("tesseract", None):
        return  # already configured elsewhere, don't override

    common_install_locations = [
        r"C:\Program Files\Tesseract-OCR\tesseract.exe",
        r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    ]

    for candidate_path in common_install_locations:
        if os.path.exists(candidate_path):
            pytesseract.pytesseract.tesseract_cmd = candidate_path
            return
    # If none of the common locations match, we leave tesseract_cmd as
    # the default ("tesseract") - pytesseract will then raise its usual
    # clear error message if it truly isn't installed anywhere.


_configure_tesseract_path()


def _normalize_path(path: str) -> str:
    """
    Convert a "file://" URL-style path (e.g. what a browser or some
    file pickers produce) into a normal filesystem path.

    Example:
        file:///C:/Users/mishr/Downloads/Vessel_Forms.pdf
        -> C:\\Users\\mishr\\Downloads\\Vessel_Forms.pdf   (on Windows)

    If the path doesn't start with "file://", it's returned unchanged -
    this function only kicks in for that specific URL-style format.
    """
    if not path.startswith("file://"):
        return path

    parsed = urlparse(path)
    # parsed.path might look like "/C:/Users/mishr/Downloads/Vessel_Forms.pdf"
    # - the leading slash before the drive letter needs to be stripped,
    # and any %20-style URL encoding needs to be decoded.
    decoded_path = unquote(parsed.path)

    # We detect a Windows drive letter by the path's own shape
    # ("/C:/...") rather than checking the server's operating system,
    # since this path came from wherever the CLIENT is running, which
    # may be different from the server.
    looks_like_windows_drive_path = (
        len(decoded_path) >= 3
        and decoded_path[0] == "/"
        and decoded_path[2] == ":"
    )
    if looks_like_windows_drive_path:
        decoded_path = decoded_path.lstrip("/")
        decoded_path = decoded_path.replace("/", "\\")

    return decoded_path


def extract_text_from_docx(path: str) -> str:
    """Read a .docx file and return all its paragraph text as one string."""
    document = Document(path)
    paragraphs = [para.text for para in document.paragraphs]
    return "\n".join(paragraphs)


def extract_text_from_doc(path: str) -> str:
    """
    Read an old-style .doc file.

    python-docx can only read the newer .docx format, so for the legacy
    .doc format we first convert it to .docx using LibreOffice running
    in "headless" mode (no window, just a command-line conversion),
    then read that converted file normally.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        # Ask LibreOffice to convert the .doc file into .docx format,
        # and place the result inside our temporary folder.
        result = subprocess.run(
            [
                "soffice",
                "--headless",
                "--convert-to", "docx",
                "--outdir", temp_dir,
                path,
            ],
            capture_output=True,
            text=True,
            timeout=60,
        )

        if result.returncode != 0:
            raise RuntimeError(f"Could not convert .doc file: {result.stderr}")

        # LibreOffice names the output file the same as the input,
        # just with a .docx extension instead of .doc
        original_name = os.path.splitext(os.path.basename(path))[0]
        converted_path = os.path.join(temp_dir, f"{original_name}.docx")

        if not os.path.exists(converted_path):
            raise RuntimeError("Conversion finished but output file was not found")

        return extract_text_from_docx(converted_path)


def extract_text_from_pdf(path: str) -> str:
    """
    Read a .pdf file, page by page.

    For each page:
      1. Try pulling text directly (fast, works for normal PDFs).
      2. If that page has no text at all, it's probably a scanned image
         of a page rather than real text - so we render that page as an
         image and run OCR (Optical Character Recognition) on it to
         "read" the text out of the picture.
    """
    all_text_pieces = []

    pdf_document = fitz.open(path)
    try:
        for page in pdf_document:
            page_text = page.get_text().strip()

            if page_text:
                # Real, selectable text was found - use it directly.
                all_text_pieces.append(page_text)
            else:
                # No text found -> treat this page as a scanned image
                # and run OCR on it instead.
                ocr_text = _ocr_pdf_page(page)
                all_text_pieces.append(ocr_text)
    finally:
        pdf_document.close()

    return "\n".join(all_text_pieces)


def _ocr_pdf_page(page) -> str:
    """
    Render a single PDF page as an image, then run OCR on that image
    to extract any text it contains.
    """
    # zoom=2 renders at roughly double resolution, which noticeably
    # improves OCR accuracy on small or slightly blurry text.
    pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2))
    image_bytes = pixmap.tobytes("png")

    # We use delete=False here and close the file explicitly before
    # reopening it with PIL. On Windows, a file that's still open
    # (as NamedTemporaryFile keeps it) cannot be opened a second time
    # by another handle - it raises "Permission denied". Writing,
    # closing, then reopening avoids that. We clean the file up
    # ourselves afterward in the `finally` block.
    temp_image_file = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
    try:
        temp_image_file.write(image_bytes)
        temp_image_file.close()  # fully release the file so PIL can open it

        image = Image.open(temp_image_file.name)
        return pytesseract.image_to_string(image, config=TESSERACT_CONFIG)
    finally:
        os.remove(temp_image_file.name)


def extract_text_from_image(path: str) -> str:
    """
    Read a standalone image file (.jpg, .png, .bmp, .tiff, etc) by
    running OCR directly on it - there's no "real text" to try first
    since an image file is just pixels, unlike a PDF which might
    already contain selectable text.
    """
    image = Image.open(path)
    return pytesseract.image_to_string(image, config=TESSERACT_CONFIG)


def extract_text(path: str) -> str:
    """
    Main entry point: figures out the file type from its extension,
    calls the right reader function, and always returns a string
    (an empty string "" if nothing could be extracted).
    """
    path = _normalize_path(path)

    if not os.path.exists(path):  # It checks the server's file system
        raise FileNotFoundError(f"No file exists at path: {path}")

    extension = os.path.splitext(path)[1].lower()

    if extension == ".docx":
        text = extract_text_from_docx(path)
    elif extension == ".doc":
        text = extract_text_from_doc(path)
    elif extension == ".pdf":
        text = extract_text_from_pdf(path)
    elif extension in SUPPORTED_IMAGE_EXTENSIONS:
        text = extract_text_from_image(path)
    else:
        raise ValueError(f"Unsupported file type: {extension}")

    return text or ""




