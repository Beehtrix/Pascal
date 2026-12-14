"""The one type the whole spike passes around: a review comment."""

from __future__ import annotations

import math
from dataclasses import dataclass

SEVERITIES = ("blocker", "major", "minor", "nit")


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
        confidence = (
            self.confidence
            if isinstance(self.confidence, (int, float))
            and not isinstance(self.confidence, bool)
            and math.isfinite(self.confidence)
            else 0.0
        )
        line = (
            self.line
            if isinstance(self.line, int) and not isinstance(self.line, bool)
            else 0
        )
        path = self.path if isinstance(self.path, str) else ""
        return (rank, -confidence, path, line)
