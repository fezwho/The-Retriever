"""The impact view: issue text in, likely files out, and the reviewer's marks on them."""

import hashlib

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app import impact
from app.api.files import ready_repo
from app.deps import get_session
from app.models import ImpactReview, Repo, RepoFile
from app.schemas import Impact, ImpactMark, ImpactRequest

router = APIRouter(prefix="/repos/{repo_id}/impact", tags=["impact"])


def text_hash(text: str) -> str:
    return hashlib.sha256(" ".join(text.split()).encode()).hexdigest()


@router.post("", response_model=Impact)
async def find_impact(
    body: ImpactRequest, repo: Repo = Depends(ready_repo), session: AsyncSession = Depends(get_session)
):
    paths = list(await session.scalars(select(RepoFile.path).where(RepoFile.repo_id == repo.id)))
    result = await impact.find(str(repo.id), body.text, paths)
    rows = await session.execute(
        select(ImpactReview.path, ImpactReview.relevant).where(
            ImpactReview.repo_id == repo.id, ImpactReview.text_hash == text_hash(body.text)
        )
    )
    marks = {path: relevant for path, relevant in rows}
    for entry in [*result["source"], *result["other"]]:
        entry["relevant"] = marks.get(entry["path"])
    return result


@router.put("/marks", status_code=204)
async def mark_file(body: ImpactMark, repo: Repo = Depends(ready_repo), session: AsyncSession = Depends(get_session)):
    if await session.get(RepoFile, (repo.id, body.path)) is None:
        raise HTTPException(status_code=404, detail="file not found in the index")
    key = {"repo_id": repo.id, "text_hash": text_hash(body.text), "path": body.path}
    if body.relevant is None:
        await session.execute(delete(ImpactReview).filter_by(**key))
    else:
        values = {"text": body.text, "commit": repo.stats.get("commit"), "relevant": body.relevant}
        await session.execute(
            insert(ImpactReview).values(**key, **values).on_conflict_do_update(index_elements=list(key), set_=values)
        )
    await session.commit()
