"""Request settings, types and helpers shared by every client that downloads data.

The Nomis and Census clients send requests the same way: one at a time, with a
timeout, and with a User-Agent that names the project but no person. Defining
these once keeps the clients consistent, and lets tests use one kind of fake
session for either client.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any, Protocol

import requests

from local_labour_estimates import __version__

# Seconds to wait for a response before giving up, so a stalled request
# fails with an error instead of hanging forever.
REQUEST_TIMEOUT_SECONDS = 60

# Identifies the project without any personal details.
USER_AGENT = f"local-labour-estimates/{__version__}"


class HttpSession(Protocol):
    """Anything with a ``requests``-style ``get`` method.

    ``requests.Session`` matches this. Tests pass a small fake instead, so they
    never call a real API.
    """

    def get(self, url: str, *, timeout: float, headers: Mapping[str, str]) -> Any:
        """Send a GET request and return a response with ``content`` and ``raise_for_status``."""
        ...


@contextmanager
def session_or_new(session: HttpSession | None) -> Iterator[HttpSession]:
    """Yield the given session, or a new ``requests.Session`` that is closed afterwards.

    Args:
        session: A session to reuse, or None to create one.

    Yields:
        The session to send requests with. A given session is left open, as
        its caller owns it.
    """
    if session is not None:
        yield session
        return
    with requests.Session() as new_session:
        yield new_session
