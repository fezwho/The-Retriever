import re
import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class JobCreate(BaseModel):
    kind: Literal["noop"]  # an allowlist: unknown job kinds are rejected with a 422
    payload: dict = Field(default_factory=dict)


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    kind: str
    payload: dict
    status: str
    progress: int
    attempts: int
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


GITHUB_URL = re.compile(r"^https://github\.com/([A-Za-z0-9][A-Za-z0-9-]{0,38})/([A-Za-z0-9_.-]{1,100})(?:\.git)?/?$")


class RepoCreate(BaseModel):
    url: str

    @field_validator("url")
    @classmethod
    def only_github(cls, v: str) -> str:
        m = GITHUB_URL.match(v.strip())
        if not m or m.group(2) in {".", ".."}:
            raise ValueError("only public https://github.com/<owner>/<name> URLs are allowed")
        name = m.group(2).removesuffix(".git")
        return f"https://github.com/{m.group(1)}/{name}"  # canonical form


class RepoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    url: str
    owner: str
    name: str
    status: str
    job_id: uuid.UUID | None
    stats: dict
    error: str | None
    created_at: datetime
    indexed_at: datetime | None


class FileEntry(BaseModel):
    path: str
    language: str


class Symbol(BaseModel):
    name: str
    kind: str
    start_line: int


class FileContent(BaseModel):
    path: str
    language: str
    content: str
    symbols: list[Symbol]


class Graph(BaseModel):
    files: list[FileEntry]
    imports: list[tuple[str, str]]  # (importing file, imported file)


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500)


IssueText = Annotated[str, Field(min_length=10, max_length=10_000)]


class ImpactRequest(BaseModel):
    text: IssueText


class ImpactSymbol(BaseModel):
    name: str
    start_line: int
    end_line: int


class ImpactFile(BaseModel):
    path: str
    score: float
    named: bool  # the text mentions this file itself
    symbols: list[ImpactSymbol]
    relevant: bool | None = None  # what a reviewer said, if anyone did


class Impact(BaseModel):
    source: list[ImpactFile]
    other: list[ImpactFile]  # tests, docs and config


class ImpactMark(BaseModel):
    text: IssueText
    path: str = Field(min_length=1, max_length=1000)
    relevant: bool | None  # None takes a mark back


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=500)
    mode: Literal["dense", "bm25", "hybrid"] = "hybrid"
    k: int = Field(default=10, ge=1, le=20)
