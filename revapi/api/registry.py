"""
QueryIdRegistry — manages the rotating `voyagerXxxDashYyy.<hash>` queryIds.

The registry is backed by a database table (`query_id_registry`) so that
all worker processes share the same view. A simple in-memory cache is
populated on `load()` and written through on `set()`.

Two backends are supported:
- SQLAlchemy-based: pass a `revapi.db.DBQueryIdRegistry` (or anything
  with `all()`, `get(family)`, `set(family, hash)`)
- raw DB-API: pass a `sqlite3` / `psycopg2` connection that can
  `execute()` and `commit()` directly

Use:
    reg = QueryIdRegistry(db_registry_or_conn)
    reg.load()
    qid = reg.get("voyagerIdentityDashProfiles")
    reg.set("voyagerIdentityDashProfiles", "voyagerIdentityDashProfiles.deadbeef...")
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any, Optional


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class QueryIdRegistry:
    """
    A read-mostly registry of `family -> hash` mappings for GraphQL queryIds.

    Thread-safe (single in-process lock; the underlying DB is the
    cross-process synchronization point).

    The constructor accepts either:
    - a `revapi.db.DBQueryIdRegistry` (recommended) — full read/write
    - a raw DB-API connection (legacy / tests) — uses execute/commit
    """

    def __init__(self, backing: Any) -> None:
        self._backing = backing
        self._cache: dict[str, str] = {}
        self._loaded = False
        self._lock = threading.RLock()
        # Detect which backend we have.
        self._is_db_registry = (
            hasattr(backing, "all") and hasattr(backing, "get") and hasattr(backing, "set")
            and not (hasattr(backing, "execute") and not hasattr(backing, "all"))
        )

    def load(self) -> None:
        """Read all known queryIds from the DB into memory."""
        with self._lock:
            if self._is_db_registry:
                self._cache = dict(self._backing.all())
            else:
                cursor = self._backing.execute(
                    "SELECT family, hash FROM query_id_registry"
                )
                self._cache = {row[0]: row[1] for row in cursor.fetchall()}
            self._loaded = True

    def get(self, family: str) -> Optional[str]:
        with self._lock:
            return self._cache.get(family)

    def get_or_default(self, family: str, default: str) -> str:
        return self.get(family) or default

    def set(self, family: str, hash_value: str) -> None:
        """Write-through update. Used by `refresh.py` after a successful re-capture."""
        with self._lock:
            self._cache[family] = hash_value
            if self._is_db_registry:
                self._backing.set(family, hash_value)
            else:
                self._backing.execute(
                    """
                    INSERT INTO query_id_registry (family, hash, last_updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT (family) DO UPDATE SET
                        hash = EXCLUDED.hash,
                        last_updated_at = EXCLUDED.last_updated_at
                    """,
                    (family, hash_value, now_utc()),
                )
                self._backing.commit()

    def known_families(self) -> list[str]:
        with self._lock:
            return list(self._cache.keys())

    def __contains__(self, family: str) -> bool:
        with self._lock:
            return family in self._cache
