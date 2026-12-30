"""Which file imports which, read from the source with tree-sitter. Nothing in the repo is executed."""

import posixpath
from pathlib import PurePosixPath

from tree_sitter import Parser, Query, QueryCursor

from app.chunking import LANGS
from app.repo_walk import language_of

_JS = """
(import_statement source: (string) @source)
(export_statement source: (string) @source)
(call_expression function: [(import) (identifier) @call] arguments: (arguments . (string) @source))
"""
_QUERIES = {
    "python": Query(LANGS["python"], "[(import_statement) (import_from_statement)] @import"),
    **{lang: Query(LANGS[lang], _JS) for lang in ("javascript", "typescript", "tsx")},
}
JS_SUFFIXES = (".ts", ".tsx", ".d.ts", ".js", ".jsx", ".mjs")


def _python_imports(node) -> list[tuple[int, str, list[str]]]:
    """(leading dots, module, imported names) for one import statement."""

    def dotted(n) -> str:
        n = n.child_by_field_name("name") if n.type == "aliased_import" else n
        return n.text.decode()

    names = [dotted(n) for n in node.children_by_field_name("name")]
    if node.type == "import_statement":
        return [(0, name, []) for name in names]
    module = node.child_by_field_name("module_name").text.decode()
    bare = module.lstrip(".")
    return [(len(module) - len(bare), bare.strip(), names)]


class Resolver:
    """Turns an import into a file of the same repo, or into nothing when it points outside or is ambiguous."""

    def __init__(self, paths: list[str]):
        self.paths = set(paths)
        packages = {posixpath.dirname(p) for p in paths if posixpath.basename(p) == "__init__.py"}
        self.root_of = {p: self._root(p, packages) for p in paths if p.endswith(".py")}
        self.roots = {"", *self.root_of.values()}

    @staticmethod
    def _root(path: str, packages: set[str]) -> str:
        folder = posixpath.dirname(path)
        while folder in packages and folder:
            folder = posixpath.dirname(folder)
        return folder

    def _module(self, folder: str, module: str) -> str | None:
        base = posixpath.join(folder, *module.split(".")) if module else folder
        return next((p for p in (f"{base}.py", posixpath.join(base, "__init__.py")) if p in self.paths), None)

    def _python_target(self, folder: str, module: str, names: list[str]) -> set[str]:
        # `from pkg import thing`: thing is a module of its own, or something defined in pkg
        found = {self._module(folder, f"{module}.{n}" if module else n) or self._module(folder, module) for n in names}
        return (found or {self._module(folder, module)}) - {None}

    def python(self, path: str, dots: int, module: str, names: list[str]) -> set[str]:
        if dots:
            folder = posixpath.dirname(path)
            for _ in range(dots - 1):
                if not folder:
                    return set()  # climbs out of the repo
                folder = posixpath.dirname(folder)
            return self._python_target(folder, module, names)
        # the importing file's own source root first, then the repo root, then a root only if it is the single match
        for root in dict.fromkeys((self.root_of[path], "")):
            if found := self._python_target(root, module, names):
                return found
        matches = [found for root in self.roots if (found := self._python_target(root, module, names))]
        return matches[0] if len(matches) == 1 else set()

    def javascript(self, path: str, source: str) -> set[str]:
        if not source.startswith("."):
            return set()  # a package, or an alias from a build config, which is not read
        base = posixpath.normpath(posixpath.join(posixpath.dirname(path), source))
        stem = str(PurePosixPath(base).with_suffix("")) if base.endswith((".js", ".jsx", ".mjs")) else None
        candidates = [
            base,
            *(base + s for s in JS_SUFFIXES),
            *((stem + s for s in JS_SUFFIXES) if stem else ()),  # TypeScript writes ./a.js for a.ts
            *(posixpath.join(base, "index" + s) for s in JS_SUFFIXES),
        ]
        return {next((c for c in candidates if c in self.paths), None)} - {None}


def import_graph(files: dict[str, str]) -> list[tuple[str, str]]:
    """Edges (importing file, imported file) among the given sources, keyed by path."""
    sources = {p: text for p, text in files.items() if language_of(p) in LANGS}
    resolver, edges = Resolver(list(sources)), set()
    parsers = {name: Parser(language) for name, language in LANGS.items()}
    for path, text in sources.items():
        language = language_of(path)
        root = parsers[language].parse(text.encode()).root_node
        for _, captures in QueryCursor(_QUERIES[language]).matches(root):
            targets: set[str] = set()
            if language == "python":
                for node in captures["import"]:
                    for dots, module, names in _python_imports(node):
                        targets |= resolver.python(path, dots, module, names)
            elif not (call := captures.get("call")) or call[0].text == b"require":
                targets = resolver.javascript(path, captures["source"][0].text.decode()[1:-1])
            edges |= {(path, target) for target in targets if target != path}
    return sorted(edges)
