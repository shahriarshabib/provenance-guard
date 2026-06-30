"""In-memory storage for submissions + audit log.

A real deployment would back this with a database; for this assignment an
in-process store keeps the system simple and the audit log directly
inspectable, while still being structured (typed dataclasses, not ad-hoc
dicts) so it could be swapped for persistent storage without touching the
API layer.
"""
from __future__ import annotations

import itertools
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

from .pipeline import ClassificationResult

_id_counter = itertools.count(1)
_lock = threading.Lock()


@dataclass
class Appeal:
    reasoning: str
    submitted_at: str


@dataclass
class Submission:
    id: int
    content: str
    created_at: str
    result: ClassificationResult
    status: str = "final"  # "final" | "under_review"
    appeals: list[Appeal] = field(default_factory=list)


class Store:
    def __init__(self) -> None:
        self._submissions: dict[int, Submission] = {}

    def create(self, content: str, result: ClassificationResult) -> Submission:
        with _lock:
            sub_id = next(_id_counter)
            sub = Submission(
                id=sub_id,
                content=content,
                created_at=datetime.now(timezone.utc).isoformat(),
                result=result,
            )
            self._submissions[sub_id] = sub
            return sub

    def get(self, sub_id: int) -> Optional[Submission]:
        return self._submissions.get(sub_id)

    def add_appeal(self, sub_id: int, reasoning: str) -> Optional[Submission]:
        with _lock:
            sub = self._submissions.get(sub_id)
            if sub is None:
                return None
            sub.appeals.append(
                Appeal(reasoning=reasoning, submitted_at=datetime.now(timezone.utc).isoformat())
            )
            sub.status = "under_review"
            return sub

    def all_entries(self) -> list[Submission]:
        return sorted(self._submissions.values(), key=lambda s: s.id)


store = Store()
