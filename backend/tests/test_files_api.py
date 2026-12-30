import uuid

import pytest
from sqlalchemy import insert, update

from app.config import settings
from app.db import SessionLocal
from app.models import Repo, RepoFile

SOURCE = 'KEY = "AKIAABCDEFGHIJKLMNOP"\r\n\r\n\r\ndef first():\r\n    pass\r\n\r\n\r\nclass Second:\r\n    pass\r\n'


@pytest.fixture
async def url(client, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "repos_dir", str(tmp_path))
    repo_id = (await client.post("/repos", json={"url": "https://github.com/encode/httpx"})).json()["id"]
    clone = tmp_path / repo_id
    (clone / "pkg").mkdir(parents=True)
    (clone / "pkg" / "a.py").write_bytes(SOURCE.encode())
    (clone / ".env").write_text("SECRET=1")
    (tmp_path / "outside.py").write_text("private = 1")
    async with SessionLocal() as s:
        rows = [{"repo_id": uuid.UUID(repo_id), "path": p, "hash": "x"} for p in ("pkg/a.py", "README.md")]
        await s.execute(insert(RepoFile), rows)
        await s.execute(update(Repo).values(status="ready"))
        await s.commit()
    return f"/repos/{repo_id}/files"


async def test_lists_indexed_files_with_their_language(client, url):
    assert (await client.get(url)).json() == [
        {"path": "README.md", "language": "md"},
        {"path": "pkg/a.py", "language": "python"},
    ]


async def test_content_is_redacted_and_has_an_outline(client, url):
    body = (await client.get(f"{url}/content", params={"path": "pkg/a.py"})).json()
    assert "AKIA" not in body["content"] and "[REDACTED:aws_access_key]" in body["content"]
    assert [(s["name"], s["start_line"]) for s in body["symbols"]] == [("first", 4), ("Second", 8)]


@pytest.mark.parametrize("path", [".env", "../outside.py", "pkg/../../outside.py", "/etc/passwd", ".git/config"])
async def test_only_indexed_paths_can_be_read(client, url, path):
    assert (await client.get(f"{url}/content", params={"path": path})).status_code == 404


async def test_a_file_missing_from_disk_is_a_404(client, url):
    assert (await client.get(f"{url}/content", params={"path": "README.md"})).status_code == 404


async def test_files_are_unavailable_while_indexing(client, url):
    async with SessionLocal() as s:
        await s.execute(update(Repo).values(status="indexing"))
        await s.commit()
    assert (await client.get(url)).status_code == 409


async def test_graph_covers_code_files_that_are_on_disk(client, url, tmp_path):
    repo_id = url.split("/")[2]
    (tmp_path / repo_id / "pkg" / "b.py").write_text("import pkg.a\nimport pkg.gone")
    async with SessionLocal() as s:
        rows = [{"repo_id": uuid.UUID(repo_id), "path": p, "hash": "x"} for p in ("pkg/b.py", "pkg/gone.py")]
        await s.execute(insert(RepoFile), rows)
        await s.commit()
    body = (await client.get(f"/repos/{repo_id}/graph")).json()
    assert [f["path"] for f in body["files"]] == ["pkg/a.py", "pkg/b.py"]  # no README, no missing file
    assert body["imports"] == [["pkg/b.py", "pkg/a.py"]]
