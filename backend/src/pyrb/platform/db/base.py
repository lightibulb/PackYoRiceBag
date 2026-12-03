"""Declarative base and constraint naming conventions (P0.3 D4).

No ORM models are declared in P1.1. This exists so Alembic has a target metadata
and so future models inherit one consistent constraint naming scheme.
"""

from __future__ import annotations

from typing import Final

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

NAMING_CONVENTION: Final[dict[str, str]] = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Base for all future ORM models. Empty by design in P1.1."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
