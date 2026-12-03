from typing import List, Optional  # noqa: F401

from sqlalchemy import and_, func, or_
from sqlalchemy.orm import Session  # noqa: F401

from . import bookmark_file, models, schemas


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


# --- accounts ------------------------------------------------------------

def get_or_create_user(db: Session, email: str) -> models.User:
    email = normalize_email(email)
    user = db.query(models.User).filter(models.User.email == email).first()
    if user is None:
        user = models.User(email=email)
        db.add(user)
        db.commit()
        db.refresh(user)
    return user


def get_user_by_email(db: Session, email: str) -> Optional[models.User]:
    return db.query(models.User).filter(models.User.email == normalize_email(email)).first()


def get_user(db: Session, user_id: int) -> Optional[models.User]:
    return db.query(models.User).filter(models.User.id == user_id).first()


def list_users(db: Session) -> List[models.User]:
    return db.query(models.User).order_by(func.lower(models.User.email)).all()


def add_user(db: Session, email: str):
    """Let someone in (an administrator's decision). Returns (user, changed): a person whose access was removed is
    restored, and someone who already has access is left as they are."""
    user = get_user_by_email(db, email)
    if user is not None:
        restored = user.status != models.USER_ACTIVE
        user.status = models.USER_ACTIVE
        db.commit()
        return user, restored
    user = models.User(email=normalize_email(email))
    db.add(user)
    db.commit()
    db.refresh(user)
    return user, True


def set_user_status(db: Session, user: models.User, status: str) -> models.User:
    user.status = status
    db.commit()
    return user


# --- importing a browser's bookmarks file ------------------------------------

def import_file(db: Session, profile: str, parsed: bookmark_file.Parsed) -> schemas.ImportResult:
    """Adds every link in the file, keeping each address once and remembering each (profile, folder) it was in. Repeating an import
    changes nothing; importing another profile adds that profile's places to the addresses you already have."""
    profile = " ".join(profile.split())
    have = {b.url_key: b for b in db.query(models.Bookmark).all()}  # already limited to the signed-in person (owned.py)
    placed = {
        (key, folder)
        for key, folder in db.query(models.Bookmark.url_key, models.Place.folder).join(models.Place).filter(models.Place.profile == profile)
    }
    new_bookmarks, already_had, new_places = set(), set(), 0
    for link in parsed.links:
        key = bookmark_file.url_key(link.url)
        bookmark = have.get(key)
        if bookmark is None:
            bookmark = models.Bookmark(url=link.url.strip(), url_key=key, title=link.title, added_at=link.added_at)
            db.add(bookmark)
            have[key] = bookmark
            new_bookmarks.add(key)
        else:
            if key not in new_bookmarks:
                already_had.add(key)
            if not bookmark.title and link.title:
                bookmark.title = link.title
            if link.added_at and (bookmark.added_at is None or link.added_at < bookmark.added_at):
                bookmark.added_at = link.added_at
        if (key, link.folder) not in placed:
            bookmark.places.append(models.Place(profile=profile, folder=link.folder, added_at=link.added_at))
            placed.add((key, link.folder))
            new_places += 1
    db.commit()
    return schemas.ImportResult(
        profile=profile,
        links_in_file=len(parsed.links),
        new_bookmarks=len(new_bookmarks),
        already_had=len(already_had),
        new_places=new_places,
        skipped=parsed.skipped,
    )


# --- finding them -----------------------------------------------------------

def _like(word: str) -> str:
    return "%" + word.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _in_folder(folder: str):
    """A folder and every folder inside it."""
    return or_(models.Place.folder == folder, models.Place.folder.like(_like(folder + bookmark_file.FOLDER_SEPARATOR)[1:], escape="\\"))


SORTS = {
    "newest": (models.Bookmark.added_at.is_(None), models.Bookmark.added_at.desc(), models.Bookmark.id.desc()),
    "oldest": (models.Bookmark.added_at.is_(None), models.Bookmark.added_at.asc(), models.Bookmark.id.asc()),
    "title": (func.lower(models.Bookmark.title), models.Bookmark.id),
}


SHOW = {
    "all": None,
    "undecided": models.Bookmark.verdict == models.UNDECIDED,
    "keep": models.Bookmark.verdict == models.KEEP,
    "discard": models.Bookmark.verdict == models.DISCARD,
    "favorite": models.Bookmark.favorite.is_(True),
}


def find(db: Session, q: str = "", profile: Optional[str] = None, folder: Optional[str] = None, sort: str = "newest",
         limit: int = 100, offset: int = 0, show: str = "all") -> schemas.BookmarkPage:
    """Every word of `q` must appear in the title, the address or a folder name (any case). `profile` and `folder` narrow to
    bookmarks found there (a folder includes the folders inside it). `show` narrows to one verdict, or to favorites."""
    query = db.query(models.Bookmark)
    if SHOW.get(show) is not None:
        query = query.filter(SHOW[show])
    for word in q.split():
        pattern = _like(word)
        query = query.filter(or_(
            models.Bookmark.title.like(pattern, escape="\\"),
            models.Bookmark.url.like(pattern, escape="\\"),
            models.Bookmark.places.any(models.Place.folder.like(pattern, escape="\\")),
        ))
    if profile or folder is not None:
        conditions = []
        if profile:
            conditions.append(models.Place.profile == profile)
        if folder is not None:
            conditions.append(_in_folder(folder) if folder else models.Place.folder == "")
        query = query.filter(models.Bookmark.places.any(and_(*conditions)))
    total = query.count()
    items = query.order_by(*SORTS.get(sort, SORTS["newest"])).offset(offset).limit(limit).all()
    return schemas.BookmarkPage(total=total, items=items)


# --- deciding what to keep ---------------------------------------------------------

def get_bookmark(db: Session, bookmark_id: int) -> Optional[models.Bookmark]:
    return db.query(models.Bookmark).filter(models.Bookmark.id == bookmark_id).first()  # someone else's id is None (owned.py)


def decide(db: Session, bookmark: models.Bookmark, change: schemas.BookmarkChange) -> models.Bookmark:
    """A favorite is always a keeper: starring keeps it, and anything but keep takes the star away."""
    if change.verdict is not None:
        bookmark.verdict = change.verdict
        if change.verdict != models.KEEP:
            bookmark.favorite = False
    if change.favorite is not None:
        bookmark.favorite = change.favorite
        if change.favorite:
            bookmark.verdict = models.KEEP
    db.commit()
    db.refresh(bookmark)
    return bookmark


def facets(db: Session) -> schemas.Facets:
    total = db.query(func.count(models.Bookmark.id)).scalar()
    by_verdict = dict(db.query(models.Bookmark.verdict, func.count(models.Bookmark.id)).group_by(models.Bookmark.verdict).all())
    favorites = db.query(func.count(models.Bookmark.id)).filter(models.Bookmark.favorite.is_(True)).scalar()
    profiles = (
        db.query(models.Place.profile, func.count(func.distinct(models.Place.bookmark_id)))
        .group_by(models.Place.profile).order_by(models.Place.profile).all()
    )
    # Every folder, and every folder above one (Work, for Work / Docs), each counting the bookmarks anywhere inside it once.
    inside = {}
    for profile, folder, bookmark_id in db.query(models.Place.profile, models.Place.folder, models.Place.bookmark_id):
        parts = folder.split(bookmark_file.FOLDER_SEPARATOR) if folder else [""]
        for depth in range(1, len(parts) + 1):
            inside.setdefault((profile, bookmark_file.FOLDER_SEPARATOR.join(parts[:depth])), set()).add(bookmark_id)
    folders = [(p, f, len(ids)) for (p, f), ids in sorted(inside.items())]
    return schemas.Facets(
        total=total,
        verdicts=schemas.VerdictCounts(
            undecided=by_verdict.get(models.UNDECIDED, 0), keep=by_verdict.get(models.KEEP, 0),
            discard=by_verdict.get(models.DISCARD, 0), favorite=favorites,
        ),
        profiles=[schemas.ProfileCount(name=name, count=count) for name, count in profiles],
        folders=[schemas.FolderCount(profile=p, folder=f, count=c) for p, f, c in folders],
    )
