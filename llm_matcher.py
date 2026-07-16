"""
llm_matcher.py
--------------
A SECOND way of checking whether a sentence is in a document - this
one asks an LLM (GPT-4o) instead of doing a plain text comparison.

Why we need this at all:
  Our main matcher (matcher.py) does a normalized substring check.
  It's instant and free, but it's also very literal - if the document
  has even a slightly different word order, a typo, or an odd line
  break in the middle of the sentence (which happens sometimes with
  PDF extraction), it can miss a match that a human would clearly see
  as "yes, that's basically the same sentence."

  This file is used ONLY as a fallback: main.py first tries the fast,
  free substring check, and only calls this (slower, paid) function if
  that check came back False - as a second opinion before giving up.

Setup required: an environment variable called OPENAI_API_KEY must be
set with a valid OpenAI API key. If it isn't set, this feature is
automatically skipped (see is_configured() below).
"""

import json
import os

from openai import OpenAI

MODEL_NAME = "gpt-4o"

# How much of the document to send to the LLM. Sending the whole
# document is usually fine for typical files, but this caps it so an
# enormous document doesn't blow up cost or hit token limits.
MAX_DOCUMENT_CHARACTERS = 20_000


def is_configured() -> bool:
    """
    Check whether an OpenAI API key is available.
    Used so the rest of the app can skip the LLM step gracefully
    instead of crashing when no key has been set up.
    """
    return bool(os.environ.get("OPENAI_API_KEY"))


def llm_confirms_match(document_text: str, sentence: str) -> bool:
    """
    Ask GPT-4o: "does this near-exact sentence appear in this document?"

    This is intentionally strict - we want NEAR-EXACT wording, not
    "same general idea." We tell the model that explicitly, so it
    doesn't say "yes" just because the topic is similar.

    Returns True or False. If anything goes wrong (no API key, network
    error, unexpected response), it safely returns False rather than
    raising an error - since this is only a fallback check, a failure
    here should never crash the main request.
    """
    if not is_configured():
        return False

    trimmed_document = document_text[:MAX_DOCUMENT_CHARACTERS]

    instructions = (
        "You check whether a specific sentence appears in a document, "
        "allowing for near-exact wording only (small differences like "
        "punctuation, capitalization, extra spaces, or line breaks in "
        "the middle of the sentence are fine). Do NOT say yes just "
        "because the general topic or meaning is similar - the wording "
        "must be essentially the same. "
        'Respond with ONLY this JSON and nothing else: {"found": true} '
        'or {"found": false}'
    )

    user_message = (
        f"Sentence to look for:\n{sentence}\n\n"
        f"Document text:\n{trimmed_document}"
    )

    try:
        client = OpenAI()  # reads the OPENAI_API_KEY environment variable automatically
        response = client.chat.completions.create(
            model=MODEL_NAME,
            temperature=0,  # temperature=0 means "be as consistent/deterministic as possible"
            messages=[
                {"role": "system", "content": instructions},
                {"role": "user", "content": user_message},
            ],
        )
        raw_reply = response.choices[0].message.content.strip()
        parsed_reply = json.loads(raw_reply)
        return bool(parsed_reply.get("found", False))
    except Exception:
        # Any failure here (bad key, network issue, unexpected reply
        # format) just falls back to "no LLM confirmation available."
        return False
