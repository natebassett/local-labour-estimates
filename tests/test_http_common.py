"""Tests for the request helpers shared by the download clients."""

from typing import Self

import pytest

from local_labour_estimates.ingest import http_common
from local_labour_estimates.ingest.http_common import session_or_new


class FakeSession:
    """Records whether it was closed, like a ``requests.Session`` used in ``with``."""

    def __init__(self) -> None:
        """Start open."""
        self.closed = False

    def __enter__(self) -> Self:
        """Return itself, as ``requests.Session`` does."""
        return self

    def __exit__(self, *exc_info: object) -> None:
        """Close on leaving the ``with`` block."""
        self.closed = True


def test_given_session_is_reused_and_left_open() -> None:
    """A caller's session is used as it is, and the caller still owns it."""
    given = FakeSession()

    with session_or_new(given) as session:  # type: ignore[arg-type]
        assert session is given

    assert not given.closed


def test_new_session_is_created_and_closed_afterwards(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without a session, a new one is made and closed when the block ends."""
    created: list[FakeSession] = []

    def make_session() -> FakeSession:
        """Stand in for ``requests.Session()``, keeping each session made."""
        created.append(FakeSession())
        return created[-1]

    monkeypatch.setattr(http_common.requests, "Session", make_session)

    with session_or_new(None) as session:
        assert session is created[0]
        assert not created[0].closed

    assert created[0].closed
