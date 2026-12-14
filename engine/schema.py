"""The one type the whole spike passes around: a review comment."""

from __future__ import annotations

import math
from dataclasses import dataclass

SEVERITIES = ("blocker", "major", "minor", "nit")


def is_finite_number(value: object) -> bool:
    """True for a real, finite int or float; ``bool`` does not count.

    ``math.isfinite`` raises ``OverflowError`` on an int too large for a float
    (``10**400``), so the conversion sits inside the guard: a junk field must be
    dropped, not raised on (#1294).
    """
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(float(value))
    except OverflowError:
        return False


@dataclass(frozen=True)
class Comment:
    """A single finding the engine wants to post on a PR.

    line is the new-side line number in the PR diff (0 when unknown).
    confidence is the model's own 0..1 self-assessment; the gate enforces it.
    """

    path: str
    line: int
    severity: str
    category: str
    title: str
    body: str
    confidence: float
    reasoning: str = ""
    expert_origin: str = ""
    suggestion: str = ""  # optional single-added-line replacement; emitted as a GitHub suggestion block

    def sort_key(self) -> tuple:
        """Blockers first, then by confidence, then stable by location.

        A field of the wrong type sorts as its neutral value instead of raising:
        a hand-built Comment must not take the whole gate down (#1294).
        """
        rank = (
            SEVERITIES.index(self.severity)
            if self.severity in SEVERITIES
            else len(SEVERITIES)
        )
        confidence = self.confidence if is_finite_number(self.confidence) else 0.0
        line = (
            self.line
            if isinstance(self.line, int) and not isinstance(self.line, bool)
            else 0
        )
        path = self.path if isinstance(self.path, str) else ""
        return (rank, -confidence, path, line)
