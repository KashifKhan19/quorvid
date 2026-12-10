"""Which API key (if any) the request being handled was authenticated with.

Set by services/auth.get_current_user and read where jobs are created and credits charged, so a key's daily
spending limit can be enforced and every job knows which key made it. Lives in its own module to avoid import
cycles between db.py and services/auth.py."""

from __future__ import annotations

from contextvars import ContextVar
from typing import Optional

current_api_key: ContextVar[Optional[dict]] = ContextVar("current_api_key", default=None)
