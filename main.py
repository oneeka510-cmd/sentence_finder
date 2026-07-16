# """
# main.py
# -------
# This is the actual API server. It exposes one endpoint:

#     POST /check-sentence

# which accepts a JSON body like:

#     {
#         "path": "/some/folder/document.pdf",
#         "sentence": "the quarterly report is due",
#         "highlight": false
#     }

# and returns:

#     {
#         "found": true,
#         "highlighted_text": null
#     }

# How it works, step by step:
#   1. Receive the path + sentence from the request.
#   2. Extract all text from the document at that path (extractors.py).
#   3. Check whether the sentence appears in that text (matcher.py).
#   4. Return true/false as JSON (plus optional highlighted text).

# Nothing is ever written to permanent storage - the document is read,
# its text is checked in memory, and the result is returned. Any
# temporary files created during conversion (for .doc files) are
# automatically deleted right after use.
# """

# from dotenv import load_dotenv

# # This reads the .env file (if one exists in the project folder) and
# # loads any variables in it (like OPENAI_API_KEY) into the environment,
# # so os.environ.get("OPENAI_API_KEY") in llm_matcher.py can find it.
# # Must run BEFORE we import llm_matcher, so the key is available
# # the moment that module checks for it.
# load_dotenv()

# from fastapi import FastAPI, HTTPException
# from pydantic import BaseModel, Field

# from extractors import extract_text
# from llm_matcher import is_configured as llm_is_configured
# from llm_matcher import llm_confirms_match
# from matcher import find_sentence, find_sentence_with_highlight

# app = FastAPI(
#     title="Sentence Finder API",
#     description="Given a document path and a sentence, checks whether that sentence exists in the document.",
#     version="1.0.0",
# )


# class CheckSentenceRequest(BaseModel):
#     path: str = Field(..., description="Full path to the PDF, DOC, or DOCX file")
#     sentence: str = Field(..., description="The sentence to search for")
#     highlight: bool = Field(
#         default=False,
#         description="If true, also return the document text with the match highlighted",
#     )


# class CheckSentenceResponse(BaseModel):
#     found: bool
#     highlighted_text: str | None = None
#     message: str | None = None
#     used_llm_fallback: bool = False


# @app.post("/check-sentence", response_model=CheckSentenceResponse)
# def check_sentence(request: CheckSentenceRequest) -> CheckSentenceResponse:
#     # Step 1: try to extract the document's text.
#     try:
#         document_text = extract_text(request.path)
#     except FileNotFoundError:
#         raise HTTPException(status_code=404, detail=f"File not found: {request.path}")
#     except ValueError as error:
#         # Raised by extract_text() for unsupported file extensions.
#         raise HTTPException(status_code=400, detail=str(error))
#     except Exception as error:
#         # Covers things like a corrupted file or a failed .doc conversion.
#         raise HTTPException(status_code=500, detail=f"Could not read document: {error}")

#     # Step 2: handle the "empty or unrelated document" case explicitly.
#     # An empty document can never contain the sentence, so we can
#     # short-circuit here with a helpful message.
#     if not document_text.strip():
#         return CheckSentenceResponse(
#             found=False,
#             message="Document appears to be empty or no text could be extracted.",
#         )

#     # Step 3: check whether the sentence is present (with or without
#     # a highlighted copy of the text, depending on what was requested).
#     if request.highlight:
#         found, highlighted_text = find_sentence_with_highlight(document_text, request.sentence)
#     else:
#         found = find_sentence(document_text, request.sentence)
#         highlighted_text = None

#     # Step 4: if the fast substring check didn't find it, ask the LLM
#     # for a second opinion - it can catch near-exact matches the plain
#     # text comparison misses (odd line breaks, small typos introduced
#     # by extraction, slightly different punctuation, etc). This only
#     # runs when needed, since it's slower and costs money per call.
#     used_llm_fallback = False
#     if not found and llm_is_configured():
#         used_llm_fallback = True
#         found = llm_confirms_match(document_text, request.sentence)
#         # Note: the LLM only confirms yes/no, it doesn't point to the
#         # exact spot in the text, so highlighted_text stays None in
#         # this case even if the LLM says it found a match.

#     return CheckSentenceResponse(
#         found=found,
#         highlighted_text=highlighted_text,
#         used_llm_fallback=used_llm_fallback,
#     )


# @app.get("/health")
# def health_check():
#     """Simple endpoint to confirm the API is running."""
#     return {"status": "ok"}





"""
main.py
-------
This is the actual API server. It exposes one endpoint:

    POST /check-sentence

which accepts a JSON body like:

    {
        "path": "/some/folder/document.pdf",
        "sentence": "the quarterly report is due",
        "highlight": false
    }

`sentence` can also be a LIST of sentences/keywords instead of just
one, e.g.:

    {
        "path": "/some/folder/document.pdf",
        "sentence": ["Date of Birth", "DOB", "D.O.B."]
    }

When a list is given, the API checks each one and returns `true` if
ANY of them are found (an "OR" check) - you still get back a single
overall true/false, exactly like with one sentence.

and returns:

    {
        "found": true,
        "highlighted_text": null
    }

How it works, step by step:
  1. Receive the path + sentence (or list of sentences) from the request.
  2. Extract all text from the document at that path (extractors.py).
  3. Check whether ANY of the sentence(s) appear in that text (matcher.py).
  4. Return true/false as JSON (plus optional highlighted text).

Nothing is ever written to permanent storage - the document is read,
its text is checked in memory, and the result is returned. Any
temporary files created during conversion (for .doc files) are
automatically deleted right after use.
"""

from dotenv import load_dotenv

# This reads the .env file (if one exists in the project folder) and
# loads any variables in it (like OPENAI_API_KEY) into the environment,
# so os.environ.get("OPENAI_API_KEY") in llm_matcher.py can find it.
# Must run BEFORE we import llm_matcher, so the key is available
# the moment that module checks for it.
load_dotenv()

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from extractors import extract_text
from llm_matcher import is_configured as llm_is_configured
from llm_matcher import llm_confirms_match
from matcher import find_sentence, find_sentence_with_highlight

app = FastAPI(
    title="Sentence Finder API",
    description="Given a document path and a sentence, checks whether that sentence exists in the document.",
    version="1.0.0",
)


class CheckSentenceRequest(BaseModel):
    path: str = Field(..., description="Full path to the PDF, DOC, or DOCX file")
    sentence: str | list[str] = Field(
        ...,
        description="A single sentence/keyword to search for, OR a list of them. "
        "When a list is given, the API returns true if ANY of them are found.",
    )
    highlight: bool = Field(
        default=False,
        description="If true, also return the document text with the match highlighted",
    )


class CheckSentenceResponse(BaseModel):
    found: bool
    highlighted_text: str | None = None
    message: str | None = None
    used_llm_fallback: bool = False


@app.post("/check-sentence", response_model=CheckSentenceResponse)
def check_sentence(request: CheckSentenceRequest) -> CheckSentenceResponse:
    # Step 1: try to extract the document's text.
    try:
        document_text = extract_text(request.path)
    except FileNotFoundError:
        raise HTTPException(status_code=404, detail=f"File not found: {request.path}")
    except ValueError as error:
        # Raised by extract_text() for unsupported file extensions.
        raise HTTPException(status_code=400, detail=str(error))
    except Exception as error:
        # Covers things like a corrupted file or a failed .doc conversion.
        raise HTTPException(status_code=500, detail=f"Could not read document: {error}")

    # Step 2: handle the "empty or unrelated document" case explicitly.
    # An empty document can never contain the sentence, so we can
    # short-circuit here with a helpful message.
    if not document_text.strip():
        return CheckSentenceResponse(
            found=False,
            message="Document appears to be empty or no text could be extracted.",
        )

    # Step 3: normalize `sentence` into a list, even if only one was
    # given - this lets the rest of the logic below treat "one
    # sentence" and "many sentences" exactly the same way.
    sentences_to_check = (
        request.sentence if isinstance(request.sentence, list) else [request.sentence]
    )

    # Step 4: check each sentence in turn (fast substring check first).
    # As soon as ANY of them is found, we can stop looking - this is
    # an "OR" check, so one match is enough to make the whole result true.
    found = False
    highlighted_text = None
    for sentence in sentences_to_check:
        if request.highlight:
            sentence_found, sentence_highlighted_text = find_sentence_with_highlight(
                document_text, sentence
            )
            if sentence_found:
                found = True
                highlighted_text = sentence_highlighted_text
                break
        else:
            if find_sentence(document_text, sentence):
                found = True
                break

    # Step 5: if NONE of the sentences were found by the fast check,
    # ask the LLM for a second opinion - it can catch near-exact
    # matches the plain text comparison misses (odd line breaks, small
    # typos introduced by extraction, slightly different punctuation,
    # etc). This only runs when needed, since it's slower and costs
    # money per call. Same OR logic applies: any one confirmed match
    # is enough.                    
    used_llm_fallback = False
    if not found and llm_is_configured():
        used_llm_fallback = True
        for sentence in sentences_to_check:
            if llm_confirms_match(document_text, sentence):
                found = True
                # Note: the LLM only confirms yes/no, it doesn't point
                # to the exact spot in the text, so highlighted_text
                # stays None even if the LLM says it found a match.
                break

    return CheckSentenceResponse(
        found=found,
        highlighted_text=highlighted_text,
        used_llm_fallback=used_llm_fallback,
    )


@app.get("/health")
def health_check():
    """Simple endpoint to confirm the API is running."""
    return {"status": "ok"}

















