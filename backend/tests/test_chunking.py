from app.chunking import MAX_CHARS, chunk_code
from app.repo_walk import chunk_repo
from app.secretscan import redact

PY = "import os\n\nX = 1\n\n\ndef top():\n    return 1\n\n\nclass A:\n    def m(self):\n        return 2\n"
TS = (
    "export const add = (a: number, b: number) => a + b;\n\n"
    "export function sub(a: number, b: number) {\n  return a - b;\n}\n"
)


def test_python_symbols_and_lines():
    chunks = chunk_code("a.py", PY, "python")
    by_symbol = {c.symbol: c for c in chunks}
    assert chunks[0].kind == "preamble"
    assert (by_symbol["top"].start_line, by_symbol["top"].end_line) == (6, 7)
    assert by_symbol["A"].start_line == 10


def test_oversized_class_is_split_into_methods():
    methods = "".join(f"    def m{i}(self):\n        return {i} + {i} + {i} + {i}\n\n" for i in range(60))
    chunks = chunk_code("b.py", "class Big:\n" + methods, "python")
    symbols = [c.symbol for c in chunks]
    assert "Big.m0" in symbols and "Big.m59" in symbols
    assert any(c.kind == "class_header" for c in chunks)


def test_typescript_arrow_and_export():
    symbols = {c.symbol for c in chunk_code("m.ts", TS, "typescript")}
    assert {"add", "sub"} <= symbols


def test_redaction_preserves_line_count():
    text = 'a = 1\nKEY = "AKIAABCDEFGHIJKLMNOP"\nb = 2\n'
    out, found = redact(text)
    assert "AKIA" not in out and found == ["aws_access_key"]
    assert out.count("\n") == text.count("\n")


def test_generic_secret_flagged_but_placeholder_is_not():
    _, found = redact('SECRET_TOKEN = "k8Jd92Lx0QpZm4RvTs7YwA3c"')
    assert found == ["generic_assignment"]
    _, found = redact('api_key = "xxxxxxxxxxxxxxxxxxxx"')
    assert found == []


def test_line_endings_do_not_change_hashes_or_chunks(tmp_path):
    results = []
    for name, ending in (("unix", "\n"), ("windows", "\r\n")):
        root = tmp_path / name
        root.mkdir()
        (root / "a.py").write_bytes(PY.replace("\n", ending).encode())
        results.append(chunk_repo(root)[:2])
    assert results[0] == results[1]


def test_every_line_with_content_is_in_a_chunk():
    long_class = 'class Big:\n    """What Big is for."""\n\n    LIMIT = 5\n\n' + "".join(
        f"    def m{i}(self):\n        return {i} + {i} + {i} + {i}\n\n" for i in range(60)
    )
    python = "import os\n\n\ndef f():\n    return 1\n\n\nTIMEOUT = 5\n\n\n" + long_class + "\nAFTER = Big()\n"
    typescript = TS + '\ntest("adds", () => {\n  expect(add(1, 2)).toBe(3);\n});\n\nexport const LIMIT = 5;\n'
    for source, language in ((python, "python"), (typescript, "typescript")):
        chunks = chunk_code("x", source, language)
        covered = {n for c in chunks for n in range(c.start_line, c.end_line + 1)}
        lost = [line for n, line in enumerate(source.split("\n"), 1) if n not in covered and line.strip(" ;})")]
        assert lost == []
        lines = source.split("\n")
        for c in chunks:  # citations depend on these line numbers
            assert c.text.split("\n")[0].strip() == lines[c.start_line - 1].strip()
            assert c.text.split("\n")[-1].strip() == lines[c.end_line - 1].strip()
    header = next(c for c in chunk_code("x", python, "python") if c.kind == "class_header")
    assert "What Big is for." in header.text and "LIMIT = 5" in header.text


def test_a_doc_comment_stays_with_its_function():
    source = (
        "const a = 1; // about a\n/** Adds. */\n// @pure\nexport function add() {}\n\n// alone\n\nfunction sub() {}\n"
    )
    by_symbol = {c.symbol: c for c in chunk_code("m.ts", source, "typescript")}
    assert by_symbol["add"].text.startswith("/** Adds. */") and by_symbol["add"].start_line == 2
    assert by_symbol["sub"].start_line == 8


def test_no_chunk_is_larger_than_the_limit():
    blob = "x" * 50_000
    sources = {
        "python": f'def f():\n    return "{blob}"\n\n\nDATA = "{blob}"\nLAST = 1\n',
        "typescript": f'const a = () => "{blob}";\nconst data = "{blob}";\nconst last = 1;\n',
    }
    for language, source in sources.items():
        chunks = chunk_code("x", source, language)
        assert max(len(c.text) for c in chunks) <= MAX_CHARS
        assert any("last" in c.text.lower() for c in chunks)
