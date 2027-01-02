"""Plain text extraction, bounded page-local source coordinates."""
from dataclasses import dataclass
from io import BytesIO
from pathlib import PureWindowsPath
import re

from pypdf import PdfReader
from app.identity.service import Denied, require

MAX_BYTES = 20 * 1024 * 1024
MAX_TEXT = 2_000_000
MAX_PAGES = 500
CHUNK_SIZE = 240
CONFIG_ID = "text-v1:pypdf7.4.1:240chars:bge-small-zh-v1.5-75c43b0:512"


@dataclass(frozen=True)
class Piece:
    page: int
    paragraph: int
    start: int
    end: int
    text: str


def validate_file(filename, raw):
    require(isinstance(filename, str) and 0 < len(filename) <= 128, 422)
    require(not any(c in filename for c in '/\\:\x00') and filename not in ('.','..')
            and filename == filename.strip() and not filename.endswith('.')
            and not any(ord(c) < 32 for c in filename), 422)
    require(isinstance(raw, bytes) and raw, 422)
    require(len(raw) <= MAX_BYTES, 413)
    ext = PureWindowsPath(filename).suffix.lower()
    require(ext in ('.pdf', '.md', '.txt'), 415)
    require((ext == '.pdf') == raw.startswith(b'%PDF-'), 415)
    return ext


def parse(filename, raw):
    ext = validate_file(filename, raw)
    try:
        if ext == '.pdf':
            reader = PdfReader(BytesIO(raw), strict=True)
            require(not reader.is_encrypted and 0 < len(reader.pages) <= MAX_PAGES, 422)
            pages = []
            size = 0
            for page in reader.pages:
                text = page.extract_text() or ""
                require(text.strip(), 422)  # image-only or mixed scanned pages unsupported
                size += len(text)
                require(size <= MAX_TEXT, 422)
                pages.append(text)
        else:
            pages = [raw.decode("utf-8-sig")]
    except Denied:
        raise
    except Exception as exc:
        raise Denied(422) from exc
    require(sum(map(len, pages)) <= MAX_TEXT, 422)
    pieces = []
    for page_no, text in enumerate(pages, 1):
        require(not any(ord(c) < 32 and c not in '\r\n\t\f' for c in text), 422)
        # Positions refer to decoded/extracted page before whitespace normalization.
        boundaries = [0]
        for match in re.finditer(r"\r?\n[ \t]*\r?\n", text):
            boundaries.extend([match.start(), match.end()])
        boundaries.append(len(text))
        for paragraph, (lo, hi) in enumerate(zip(boundaries[::2], boundaries[1::2]), 1):
            for start in range(lo, hi, CHUNK_SIZE):
                end = min(start + CHUNK_SIZE, hi)
                clean = " ".join(text[start:end].split())
                if clean:
                    pieces.append(Piece(page_no, paragraph, start, end, clean))
    require(pieces, 422)
    return pieces
