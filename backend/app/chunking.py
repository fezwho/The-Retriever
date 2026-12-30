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
        chunks.append(
            CodeChunk(path, language, kind, symbol, start_line + i, start_line + j - 1, "\n".join(lines[i:j]))
        )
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

    first = next((n for n in root.named_children if is_def(_inner(n))), None)
    if first is None:
        return window_chunks(path, language, source)

    out: list[CodeChunk] = []
    preamble = "\n".join(source.splitlines()[: first.start_point[0]])
    if preamble.strip():  # imports and top-level constants before the first definition
        out.extend(window_chunks(path, language, preamble, 1, "<top>", "preamble"))

    def add(node, kind: str, symbol: str) -> None:
        text = src[node.start_byte : node.end_byte].decode(errors="replace")
        start, end = node.start_point[0] + 1, node.end_point[0] + 1
        if len(text) > MAX_CHARS:  # an oversized function: keep the symbol, split by lines
            out.extend(window_chunks(path, language, text, start, symbol, "part"))
        else:
            out.append(CodeChunk(path, language, kind, symbol, start, end, text))

    def walk(parent, prefix: str) -> None:
        for outer in parent.named_children:
            inner = _inner(outer)
            if not is_def(inner):
                continue
            symbol = prefix + _name(inner)
            body = inner.child_by_field_name("body")
            if inner.type in CONTAINERS and body is not None and outer.end_byte - outer.start_byte > MAX_CHARS:
                header = src[outer.start_byte : body.start_byte].decode(errors="replace").strip()
                out.append(
                    CodeChunk(
                        path,
                        language,
                        "class_header",
                        symbol,
                        outer.start_point[0] + 1,
                        body.start_point[0] + 1,
                        header,
                    )
                )
                walk(body, symbol + ".")  # a big class becomes one chunk per method
            else:
                add(outer, inner.type, symbol)

    walk(root, "")
    return out
