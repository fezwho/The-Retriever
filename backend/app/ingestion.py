from dataclasses import dataclass
from pathlib import Path
import re
from collections import Counter

from pypdf import PdfReader


@dataclass
class Chunk:
    text: str
    source: str       # file name, used for citations
    page: int         # 1-based page number
    chunk_index: int  # position within the document


def load_pdf(path: Path) -> list[tuple[int, str]]:
    reader = PdfReader(path)
    return [(i + 1, page.extract_text() or "") for i, page in enumerate(reader.pages)]


def split_text(
    text: str,
    chunk_size: int = 1000,
    overlap: int = 150,
    separators: tuple[str, ...] = ("\n\n", "\n", ". ", " "),
) -> list[str]:
    text = text.strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]
    if not separators:  # no natural boundary left, so hard cut
        step = max(1, chunk_size - overlap)
        return [text[i : i + chunk_size] for i in range(0, len(text), step)]

    sep, rest = separators[0], separators[1:]

    # 1. Break into pieces on the coarsest separator; recurse on oversized pieces
    pieces: list[str] = []
    for part in text.split(sep):
        if len(part) > chunk_size:
            pieces.extend(split_text(part, chunk_size, overlap, rest))
        elif part.strip():
            pieces.append(part)

    # 2. Greedily merge pieces back up to chunk_size, carrying overlap forward safely
    chunks: list[str] = []
    current = ""
    for piece in pieces:
        candidate = f"{current}{sep}{piece}" if current else piece
        if len(candidate) <= chunk_size:
            current = candidate
        else:
            if current:
                chunks.append(current)
            tail = current[-overlap:] if overlap else ""
            prefixed = f"{tail}{sep}{piece}" if tail else piece
            # If prepending overlap pushed the chunk over chunk_size, trim tail so it fits
            if len(prefixed) > chunk_size and tail:
                keep = max(0, chunk_size - len(sep) - len(piece))
                prefixed = f"{tail[-keep:]}{sep}{piece}" if keep > 0 else piece
            current = prefixed
    if current:
        chunks.append(current)
    return chunks


def ingest_pdf(path: Path) -> list[Chunk]:
    chunks: list[Chunk] = []
    for page_no, text in strip_repeated_lines(load_pdf(path)):
        for piece in split_text(text):
            chunks.append(Chunk(piece, path.name, page_no, len(chunks)))
    return chunks


def _key(line: str) -> str:
    # normalize digits so "Page 4" and "Page 5" count as the same repeated line
    return re.sub(r"\d+", "#", line.strip())


def strip_repeated_lines(pages: list[tuple[int, str]], min_ratio: float = 0.3) -> list[tuple[int, str]]:
    if len(pages) < 4:
        return pages
    counts = Counter(
        key for _, text in pages for key in {_key(l) for l in text.splitlines() if l.strip()}
    )
    limit = min_ratio * len(pages)
    return [
        (n, "\n".join(l for l in text.splitlines() if not l.strip() or counts[_key(l)] < limit))
        for n, text in pages
    ]