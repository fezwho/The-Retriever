from app.chunking import chunk_code
from app.secretscan import redact

PY = (
    "import os\n\nX = 1\n\n\n"
    "def top():\n    return 1\n\n\n"
    "class A:\n    def m(self):\n        return 2\n"
)
TS = "export const add = (a: number, b: number) => a + b;\n\nexport function sub(a: number, b: number) {\n  return a - b;\n}\n"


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