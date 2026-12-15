from dataclasses import dataclass
from datetime import datetime, timezone
from math import ceil
from typing import Generic, TypeVar

from fastapi import Query
from pydantic import BaseModel

T = TypeVar("T")


@dataclass(frozen=True)
class PageParams:
    page: int
    size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.size


def page_params(page: int = Query(1, ge=1, description="1-based page number"),
                size: int = Query(20, ge=1, le=100, description="Items per page (max 100)")
                ) -> PageParams:
    """FastAPI dependency so every list endpoint paginates the same way."""
    return PageParams(page=page, size=size)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    size: int
    pages: int

    @classmethod
    def build(cls, items: list, total: int, params: PageParams) -> "Page[T]":
        return cls(items=items, total=total, page=params.page, size=params.size,
                   pages=ceil(total / params.size) if total else 0)


def to_utc(value: datetime | None) -> datetime | None:
    """Store and compare every timestamp in UTC. A time without a zone is treated as UTC.
    (SQLite hands datetimes back without a zone, so this also normalises values read from it.)"""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
