"""
debug_extract.py
----------------
A small standalone helper - NOT part of the API itself - to see exactly
what text gets extracted from a document, so we can diagnose false
negatives (cases where a heading is clearly there but the API says
"not found").

Usage:
    python debug_extract.py "C:\\path\\to\\your\\document.pdf"

This will print the full extracted text to your terminal, so you can
visually check whether the heading you're searching for actually shows
up correctly, gets misspelled by OCR, or is missing/split weirdly.
"""

import sys

from extractors import extract_text

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python debug_extract.py \"path/to/document\"")
        sys.exit(1)

    file_path = sys.argv[1]

    print(f"Extracting text from: {file_path}\n")
    print("-" * 60)

    try:
        text = extract_text(file_path)
        if not text.strip():
            print("(No text was extracted - the document appears empty, "
                  "or OCR found nothing readable.)")
        else:
            print(text)
    except Exception as error:
        print(f"ERROR while extracting: {error}")

    print("-" * 60)



  