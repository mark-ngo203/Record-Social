"""Import every model so that `import app.models` registers all tables on Base.metadata.

Alembic compares Base.metadata with the database, so a model missing here is
invisible to `alembic revision --autogenerate`.
"""
from .album import Album
from .album_vote import AlbumVote
from .candidate_nominator import CandidateNominator
from .candidate_pool import CandidatePool
from .group import Group
from .group_user import GroupUser
from .revoked_token import RevokedToken
from .round import Round
from .user import User

__all__ = [
    "Album",
    "AlbumVote",
    "CandidateNominator",
    "CandidatePool",
    "Group",
    "GroupUser",
    "RevokedToken",
    "Round",
    "User",
]
