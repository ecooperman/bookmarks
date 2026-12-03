"""What the dashboard's stats pages ask this app: for each account, when they were last here and how much they keep, as numbers
and dates only (never a title, a name or a note). Administrators only. The counts run inside `owned.unscoped()` because every
table here is private to its owner: this is the one place everyone's rows are counted together.

Add one line to `measures` for each table people create, e.g.
    "things": usage.per_user(db, models.Thing.owner_id, models.Thing.created_at),
(the label is what the dashboard shows). Until then the page shows only who has an account and when they were last here."""
from fastapi import APIRouter, Depends
from shared_python import accounts_gate, owned, usage  # noqa: F401
from sqlalchemy.orm import Session

from .. import models
from ..deps import get_db

router = APIRouter(prefix="/api/admin/stats", tags=["stats"], dependencies=[Depends(accounts_gate.require_admin)])


@router.get("")
def stats(db: Session = Depends(get_db)):
    with owned.unscoped():
        return usage.build(db, models.User, {
            "bookmarks": usage.per_user(db, models.Bookmark.owner_id, models.Bookmark.created_at),
        })
