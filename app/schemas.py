from datetime import datetime
from typing import List, Literal, Optional  # noqa: F401

from pydantic import BaseModel, ConfigDict, Field  # noqa: F401


class Me(BaseModel):
    """Who is signed in (GET /api/me)."""

    id: int
    email: str
    is_admin: bool
    logout_url: Optional[str] = None


class UserOut(BaseModel):
    id: int
    email: str
    status: str
    is_admin: bool = False


class UserAdd(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class UserStatus(BaseModel):
    status: Literal["active", "removed"]


MAX_FILE_CHARS = 30_000_000  # a bookmarks file with every favicon inlined is a few MB; this is far above any real one


class ImportIn(BaseModel):
    """One browser's exported bookmarks file, read in the page, and the name of the browser profile it came from."""

    profile: str = Field(min_length=1, max_length=60)
    html: str = Field(min_length=1, max_length=MAX_FILE_CHARS)


class ImportResult(BaseModel):
    profile: str
    links_in_file: int  # web links read from the file
    new_bookmarks: int  # addresses you did not have before
    already_had: int  # addresses you had (from this or another profile); their new places are still added
    new_places: int  # (address, folder) pairs new for this profile
    skipped: int  # bookmarks that are not web links (browser pages, bookmarklets)


class PlaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    profile: str
    folder: str
    added_at: Optional[datetime] = None


class BookmarkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    url: str
    title: str
    added_at: Optional[datetime] = None
    verdict: Literal["", "keep", "discard"]  # "" = not decided yet
    favorite: bool
    places: List[PlaceOut]


class BookmarkChange(BaseModel):
    """PATCH /api/bookmarks/{id}: what you decided about it. Starring one also keeps it; discarding one, or putting it back
    to undecided, takes its star away (a favorite is always a keeper)."""

    verdict: Optional[Literal["", "keep", "discard"]] = None
    favorite: Optional[bool] = None


class BookmarkPage(BaseModel):
    total: int  # how many match, for "Show more"
    items: List[BookmarkOut]


class ProfileCount(BaseModel):
    name: str
    count: int


class FolderCount(BaseModel):
    profile: str
    folder: str
    count: int


class VerdictCounts(BaseModel):
    undecided: int
    keep: int
    discard: int
    favorite: int


class Facets(BaseModel):
    """What the filters offer: every profile and every folder, each with how many bookmarks are in it."""

    total: int
    verdicts: VerdictCounts
    profiles: List[ProfileCount]
    folders: List[FolderCount]
