"""Importing a browser's exported bookmarks file, finding bookmarks, and marking which to keep. Everything here is the signed-in person's own (owned.py)."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from .. import bookmark_file, crud, schemas
from ..deps import get_db

router = APIRouter(prefix="/api")


@router.post("/import", response_model=schemas.ImportResult)
def import_bookmarks(body: schemas.ImportIn, db: Session = Depends(get_db)):
    profile = " ".join(body.profile.split())
    if not profile:
        raise HTTPException(status_code=422, detail="Name the browser profile these came from.")
    if not bookmark_file.looks_like_bookmarks(body.html):
        raise HTTPException(status_code=400, detail="That isn't a browser bookmarks file. In Chrome: Bookmarks Manager, the ⋮ menu, Export bookmarks.")
    parsed = bookmark_file.parse(body.html)
    if not parsed.links:
        raise HTTPException(status_code=400, detail="That file has no web links in it.")
    return crud.import_file(db, profile, parsed)


@router.get("/bookmarks", response_model=schemas.BookmarkPage)
def list_bookmarks(
    q: str = Query("", max_length=200),
    profile: Optional[str] = Query(None, max_length=60),
    folder: Optional[str] = Query(None, max_length=1000),
    sort: str = Query("newest", pattern="^(newest|oldest|title)$"),
    show: str = Query("all", pattern="^(all|undecided|keep|discard|favorite)$"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
):
    return crud.find(db, q=q, profile=profile, folder=folder, sort=sort, limit=limit, offset=offset, show=show)


@router.patch("/bookmarks/{bookmark_id}", response_model=schemas.BookmarkOut)
def change_bookmark(bookmark_id: int, body: schemas.BookmarkChange, db: Session = Depends(get_db)):
    bookmark = crud.get_bookmark(db, bookmark_id)
    if bookmark is None:
        raise HTTPException(status_code=404, detail="That bookmark isn't here any more.")
    return crud.decide(db, bookmark, body)


@router.get("/facets", response_model=schemas.Facets)
def get_facets(db: Session = Depends(get_db)):
    return crud.facets(db)
