"""
matcher.py
----------
This file's only job: decide whether a target sentence appears inside a
larger piece of document text.

We don't do a raw, literal comparison because document extraction often
introduces small formatting differences that don't change the meaning
of the text at all - things like:
  - "Hello   World"  vs  "Hello World"   (extra spaces)
  - "Hello\nWorld"    vs  "Hello World"   (line break instead of space)
  - "HELLO WORLD"     vs  "hello world"   (different capitalization)

So before comparing, we "normalize" both pieces of text the same way:
lowercase everything, and collapse any run of whitespace into a single
space. Then we just check if one is a substring of the other.
"""

import re


def normalize(text: str) -> str:
    """
    Make text easier to compare reliably:
      1. Lowercase it.
      2. Replace any whitespace (spaces, tabs, line breaks, multiple
         spaces in a row) with a single space.
      3. Trim leading/trailing spaces.
    """
    lowered = text.lower()
    collapsed_whitespace = re.sub(r"\s+", " ", lowered)
    return collapsed_whitespace.strip()


def _remove_all_whitespace(text: str) -> str:
    """Strip every space, tab, and line break, leaving one solid string."""
    return re.sub(r"\s+", "", text)


def _keep_only_letters_and_numbers(text: str) -> str:
    """
    Strip EVERYTHING that isn't a letter or a number - not just
    whitespace, but punctuation, table-border artifacts, stray OCR
    symbols, underscores, pipes, dashes, etc.

    This is a more aggressive fallback than _remove_all_whitespace.
    It exists because OCR on scanned TABLES sometimes misreads a
    gridline or cell border as a stray character sitting between two
    words (e.g. "Date_of_Birth" or "Date|of Birth" instead of a plain
    space), which would otherwise break a match even after whitespace
    is removed.
    """
    return re.sub(r"[^a-z0-9]", "", text)


def find_sentence(document_text: str, sentence: str) -> bool:
    """
    Return True if `sentence` appears inside `document_text`
    (after normalizing both), otherwise False.

    An empty document, or an empty/blank sentence, always returns False.

    We check three ways, each more forgiving than the last:
      1. Normal check - lowercase, single spaces between words.
      2. Whitespace-free check - all spaces removed entirely.
         Handles OCR merging/dropping spaces (e.g. "is due" -> "isdue").
      3. Letters/numbers-only check - all punctuation and symbols
         removed too, not just whitespace. Handles OCR misreading
         table borders/gridlines as stray characters between words
         (e.g. "Date_of_Birth" or "Date|of Birth").
    """
    if not document_text.strip() or not sentence.strip():
        return False

    normalized_document = normalize(document_text)
    normalized_sentence = normalize(sentence)

    if normalized_sentence in normalized_document:
        return True

    # Fallback 1: ignore whitespace entirely.
    if _remove_all_whitespace(normalized_sentence) in _remove_all_whitespace(normalized_document):
        return True

    # Fallback 2: ignore whitespace AND punctuation/symbols entirely.
    return _keep_only_letters_and_numbers(normalized_sentence) in _keep_only_letters_and_numbers(normalized_document)


def find_sentence_with_highlight(document_text: str, sentence: str) -> tuple[bool, str | None]:
    """
    Same check as find_sentence, but if the sentence is found, also
    returns a copy of the ORIGINAL (non-normalized) text with the
    matching part wrapped in **double asterisks** as a simple highlight.

    Returns a tuple: (found: bool, highlighted_text: str or None)
    highlighted_text is None when nothing was found.
    """
    if not document_text.strip() or not sentence.strip():
        return False, None

    normalized_document = normalize(document_text)
    normalized_sentence = normalize(sentence)

    position = normalized_document.find(normalized_sentence)
    if position == -1:
        return False, None

    # Because normalizing changes character positions (spaces get
    # collapsed), we can't perfectly map back to the exact original
    # spot. Instead, we do a simpler, forgiving highlight: build a
    # case-insensitive regex from the sentence, allowing flexible
    # whitespace, and apply it to the original text directly.
    pattern = re.escape(sentence.strip())
    pattern = re.sub(r"\\\s+", r"\\s+", pattern)  # allow flexible whitespace
    highlighted_text = re.sub(
        pattern,
        lambda match: f"**{match.group(0)}**",
        document_text,
        count=1,
        flags=re.IGNORECASE,
    )

    return True, highlighted_text






