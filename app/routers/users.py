"""The Users list the dashboard's Users page drives: an administrator lets people in and takes their access away.

Only administrators may use any of this. Everyone's data stays completely private to them either way: an administrator
cannot read another person's data through this app, only manage who has an account. Adding someone does not email them: the
dashboard's Users page sends one email for every app they were just let into."""
import re

from fastapi import APIRouter, Depends, HTTPException
from shared_python import accounts_gate
from shared_python.accounts_gate import Account
from sqlalchemy.orm import Session

from .. import config, crud, models, schemas
from ..deps import get_db

router = APIRouter(prefix="/api/users", tags=["users"], dependencies=[Depends(accounts_gate.require_admin)])

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _out(user: models.User) -> schemas.UserOut:
    return schemas.UserOut(id=user.id, email=user.email, status=user.status, is_admin=user.email in config.ADMIN_EMAILS)


@router.get("", response_model=list[schemas.UserOut])
def list_users(db: Session = Depends(get_db)):
    return [_out(u) for u in crud.list_users(db)]


@router.post("", response_model=schemas.UserOut)
def add_user(body: schemas.UserAdd, db: Session = Depends(get_db)):
    email = crud.normalize_email(body.email)
    if not _EMAIL.match(email):
        raise HTTPException(status_code=400, detail="That doesn't look like an email address")
    user, _changed = crud.add_user(db, email)
    return _out(user)


@router.patch("/{user_id}", response_model=schemas.UserOut)
def set_status(user_id: int, body: schemas.UserStatus, db: Session = Depends(get_db), admin: Account = Depends(accounts_gate.require_admin)):
    user = crud.get_user(db, user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="No such person")
    if user.email in config.ADMIN_EMAILS or user.id == admin.id:
        raise HTTPException(status_code=409, detail="An administrator's access can't be changed here")
    return _out(crud.set_user_status(db, user, body.status))
