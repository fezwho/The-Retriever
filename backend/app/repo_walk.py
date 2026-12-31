import hashlib
import os
from pathlib import Path

from app.chunking import EXT, LANGS, CodeChunk, chunk_code, window_chunks
from app.config import settings
from app.secretscan import redact

SKIP_DIRS = {
    ".git",
    "node_modules",
    "vendor",
    "dist",
    "build",
    "__pycache__",
    ".venv",
    "venv",
    ".next",
    "target",
    ".idea",
    ".mypy_cache",
}
SKIP_NAMES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "uv.lock", "Cargo.lock"}
SECRET_EXT = {".pem", ".key", ".p12", ".pfx"}
TEXT_EXT = set(EXT) | {
    ".md",
    ".mdx",
    ".rst",
    ".txt",
    ".toml",
    ".yaml",
    ".yml",
    ".json",
    ".sh",
    ".go",
    ".java",
    ".rs",
    ".c",
    ".h",
    ".cpp",
    ".cs",
    ".rb",
    ".php",
    ".sql",
    ".html",
    ".css",
}
MAX_FILE_BYTES = 200_000
MAX_FILES = 5000
INDEX_VERSION = 2  # raise it when chunking or the embedded text changes, so every file is indexed again


def file_hash(redacted: str) -> str:
    """Hashes what gets indexed, not the raw file: new redaction rules or a new model also count as a change."""
    return hashlib.sha256(f"{INDEX_VERSION}\0{settings.code_embed_model}\0{redacted}".encode()).hexdigest()


def language_of(path: str) -> str:
    ext = Path(path).suffix.lower()
    return EXT.get(ext) or ext.lstrip(".")


def clean_source(data: bytes) -> tuple[str, list[str]]:
    """The only text that may leave the clone, for the index and the file viewer alike."""
    # git on Windows checks files out with CRLF: without this, every hash depends on the platform
    return redact(data.decode("utf-8", errors="replace").replace("\r\n", "\n"))


def chunk_file(path: str, text: str) -> list[CodeChunk]:
    language = language_of(path)
    return chunk_code(path, text, language) if language in LANGS else window_chunks(path, language, text)


def chunk_repo(root: Path) -> tuple[list[CodeChunk], dict[str, str], dict]:
    """Returns the chunks, a hash per indexed file, and stats."""
    hashes: dict[str, str] = {}
    chunks: list[CodeChunk] = []
    stats: dict = {"files": 0, "languages": {}, "redactions": {}, "skipped": {}}

    def skip(reason: str) -> None:
        stats["skipped"][reason] = stats["skipped"].get(reason, 0) + 1

    for dirpath, dirnames, filenames in os.walk(root):  # os.walk does not follow symlinked directories
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            full = Path(dirpath) / name
            ext = full.suffix.lower()
            if full.is_symlink():  # an untrusted repo could point a link at files outside the clone
                skip("symlink")
            elif name in SKIP_NAMES or name.endswith(".min.js"):
                skip("generated")
            elif name.startswith(".env") or ext in SECRET_EXT or name.startswith("id_rsa"):
                skip("secret_file")
            elif ext not in TEXT_EXT:
                skip("other_type")
            elif full.stat().st_size > MAX_FILE_BYTES:
                skip("too_large")
            elif stats["files"] >= MAX_FILES:
                skip("file_cap")
            else:
                data = full.read_bytes()
                if b"\x00" in data:
                    skip("binary")
                    continue
                text, found = clean_source(data)  # redact BEFORE chunking
                for kind in found:
                    stats["redactions"][kind] = stats["redactions"].get(kind, 0) + 1
                rel = full.relative_to(root).as_posix()
                hashes[rel] = file_hash(text)
                language = language_of(rel)
                stats["files"] += 1
                stats["languages"][language] = stats["languages"].get(language, 0) + 1
                chunks.extend(chunk_file(rel, text))
    stats["chunks"] = len(chunks)
    return chunks, hashes, stats
