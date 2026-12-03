from datetime import datetime

from shared_python import owned
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, false
from sqlalchemy.orm import relationship

from .database import Base

USER_ACTIVE = "active"
USER_REMOVED = "removed"

# What you decided about a bookmark while cleaning up: nothing yet, worth keeping, or not worth keeping (still archived, never deleted).
UNDECIDED = ""
KEEP = "keep"
DISCARD = "discard"
VERDICTS = (UNDECIDED, KEEP, DISCARD)


class User(Base):
    """A person with an account in this app. As scaffolded, accounts are made only for an administrator, on first sign-in
    (default-deny: signing in is not enough). Everything a person creates belongs to one User (give the table
    `owned.OwnedMixin`, see the example below), and nobody can see or change another's rows. Emails are stored lowercased."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String, nullable=False, unique=True)
    status = Column(String, nullable=False, default=USER_ACTIVE, server_default=USER_ACTIVE)
    created_at = Column(DateTime, default=datetime.utcnow)
    # When they last used the app and on how many different (UTC) days: counts only, kept by shared_python.usage for the dashboard's stats pages.
    last_seen_at = Column(DateTime, nullable=True)
    active_days = Column(Integer, nullable=False, default=0, server_default="0")


class Bookmark(Base, owned.OwnedMixin):
    """One web address, kept once however many browsers, profiles and folders it was saved in (`places` says where)."""

    __tablename__ = "bookmarks"
    __table_args__ = (UniqueConstraint("owner_id", "url_key", name="uq_bookmarks_owner_id_url_key"),)

    id = Column(Integer, primary_key=True)
    url = Column(Text, nullable=False)
    url_key = Column(Text, nullable=False, index=True)  # the address with case and a bare trailing slash evened out (bookmark_file.url_key)
    title = Column(Text, nullable=False, default="", server_default="")
    added_at = Column(DateTime, nullable=True, index=True)  # the earliest date a browser says it was bookmarked
    created_at = Column(DateTime, default=datetime.utcnow)
    verdict = Column(String, nullable=False, default=UNDECIDED, server_default=UNDECIDED, index=True)  # one of VERDICTS
    favorite = Column(Boolean, nullable=False, default=False, server_default=false(), index=True)  # always a KEEP too (crud.decide)

    places = relationship("Place", back_populates="bookmark", cascade="all, delete-orphan", order_by="Place.profile, Place.folder")


class Place(Base, owned.OwnedMixin):
    """Where a bookmark was found: which browser profile (the name given at import) and which folder in it."""

    __tablename__ = "bookmark_places"
    __table_args__ = (UniqueConstraint("bookmark_id", "profile", "folder", name="uq_bookmark_places_bookmark_id_profile_folder"),)

    id = Column(Integer, primary_key=True)
    bookmark_id = Column(Integer, ForeignKey("bookmarks.id", ondelete="CASCADE"), nullable=False, index=True)
    profile = Column(String, nullable=False, index=True)
    folder = Column(Text, nullable=False, default="", server_default="", index=True)  # "Bookmarks bar / Recipes"; "" for the top level
    added_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    bookmark = relationship("Bookmark", back_populates="places")
