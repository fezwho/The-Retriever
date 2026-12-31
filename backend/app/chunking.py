import re
from dataclasses import dataclass

import tree_sitter_javascript as tsjs
import tree_sitter_python as tspy
import tree_sitter_typescript as tsts
from tree_sitter import Language, Parser

LANGS = {
    "python": Language(tspy.language()),
    "javascript": Language(tsjs.language()),
    "typescript": Language(tsts.language_typescript()),
    "tsx": Language(tsts.language_tsx()),
}
EXT = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".ts": "typescript",
    ".tsx": "tsx",
}
WRAPPERS = {"decorated_definition": "definition", "export_statement": "declaration"}
CONTAINERS = {"class_definition", "class_declaration", "abstract_class_declaration"}
DEFINITIONS = {
    "function_definition",
    "function_declaration",
    "method_definition",
    "lexical_declaration",
    "interface_declaration",
    "type_alias_declaration",
    "enum_declaration",
    *CONTAINERS,
}
MAX_CHARS = 2000


@dataclass
class CodeChunk:
    path: str
    language: str
    kind: str
    symbol: str
    start_line: int
    end_line: int
    text: str


def window_chunks(
    path: str,
    language: str,
    text: str,
    start_line: int = 1,
    symbol: str = "",
    kind: str = "window",
    overlap_lines: int = 5,
) -> list[CodeChunk]:
    lines = text.splitlines()
    chunks, i = [], 0
    while i < len(lines):
        j, size = i, 0
        while j < len(lines) and size + len(lines[j]) + 1 <= MAX_CHARS:
            size += len(lines[j]) + 1
            j += 1
        j = max(j, i + 1)  # a single huge line still advances
        # Only a single line can be longer: minified code or embedded data. Its end is dropped, because the language
        # model would otherwise be sent all of it.
        body = "\n".join(lines[i:j])[:MAX_CHARS]
        chunks.append(CodeChunk(path, language, kind, symbol, start_line + i, start_line + j - 1, body))
        if j >= len(lines):
            break
        i = max(j - overlap_lines, i + 1)
    return chunks


def _inner(node):
    if node.type in WRAPPERS:
        return node.child_by_field_name(WRAPPERS[node.type]) or node
    return node


def _name(node) -> str:
    n = node.child_by_field_name("name")
    if n is None and node.type == "lexical_declaration":
        decl = next((c for c in node.named_children if c.type == "variable_declarator"), None)
        n = decl.child_by_field_name("name") if decl else None
    return n.text.decode() if n else "?"


def chunk_code(path: str, source: str, language: str) -> list[CodeChunk]:
    src = source.encode()
    root = Parser(LANGS[language]).parse(src).root_node

    def is_def(node) -> bool:
        if node.type not in DEFINITIONS:
            return False
        if node.type == "lexical_declaration":  # keep `const f = () => ...`, skip plain constants
            text = src[node.start_byte : node.end_byte]
            return b"=>" in text or b"function" in text
        return True

    if not any(is_def(_inner(n)) for n in root.named_children):
        return window_chunks(path, language, source)

    out: list[CodeChunk] = []
    classes: list[tuple[int, int, str]] = []  # first line, last line, symbol: outer classes come first

    def add(start_byte: int, start: int, node, kind: str, symbol: str) -> None:
        text = src[start_byte : node.end_byte].decode(errors="replace")
        if len(text) > MAX_CHARS:  # an oversized function: keep the symbol, split by lines
            out.extend(window_chunks(path, language, text, start, symbol, "part"))
        else:
            out.append(CodeChunk(path, language, kind, symbol, start, node.end_point[0] + 1, text))

    def walk(parent, prefix: str) -> None:
        comments: list = []  # directly above the next definition, so they describe it
        for outer in parent.named_children:
            if comments and outer.start_point[0] > comments[-1].end_point[0] + 1:
                comments = []
            if outer.type == "comment":
                # a comment at the end of a code line belongs to that line, not to what follows
                line_start = src.rfind(b"\n", 0, outer.start_byte) + 1
                if not src[line_start : outer.start_byte].strip():
                    comments.append(outer)
                continue
            top, comments = (comments[0] if comments else outer), []
            inner = _inner(outer)
            if not is_def(inner):
                continue
            symbol = prefix + _name(inner)
            body = inner.child_by_field_name("body")
            start = top.start_point[0] + 1
            if inner.type in CONTAINERS and body is not None and outer.end_byte - outer.start_byte > MAX_CHARS:
                classes.append((start, outer.end_point[0] + 1, symbol))
                walk(body, symbol + ".")  # a big class becomes one chunk per method, plus what is left of it
            else:
                add(top.start_byte, start, outer, inner.type, symbol)

    walk(root, "")
    out.extend(_leftovers(path, language, source, out, classes))
    return sorted(out, key=lambda c: c.start_line)


def _leftovers(
    path: str, language: str, source: str, chunks: list[CodeChunk], classes: list[tuple[int, int, str]]
) -> list[CodeChunk]:
    """Everything outside a definition: imports, constants, class headers and docstrings, top-level calls.
    Without this, whatever follows the first definition of a file could never be found."""
    lines = source.split("\n")
    covered = {n for c in chunks for n in range(c.start_line, c.end_line + 1)}
    first = min((c.start_line for c in chunks), default=len(lines) + 1)
    first = min([first, *(start for start, _, _ in classes)])

    def owner(n: int) -> tuple[int, int, str] | None:
        return next((c for c in reversed(classes) if c[0] <= n <= c[1]), None)

    out: list[CodeChunk] = []
    n = 1
    while n <= len(lines):
        if n in covered:
            n += 1
            continue
        start, cls = n, owner(n)
        while n <= len(lines) and n not in covered and owner(n) == cls:
            n += 1
        block = lines[start - 1 : n - 1]
        while block and not block[0].strip():
            block, start = block[1:], start + 1
        if not re.search(r"\w\w", "\n".join(block)):  # blank lines and closing brackets
            continue
        if cls:
            symbol, kind = cls[2], "class_header" if start == cls[0] else "class_body"
        else:
            symbol, kind = "<top>", "preamble" if start < first else "top"
        out.extend(window_chunks(path, language, "\n".join(block).rstrip(), start, symbol, kind))
    return out
