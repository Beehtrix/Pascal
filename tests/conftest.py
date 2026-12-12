"""Shared test isolation (#836).

An ambient ``REVIEW_CACHE_DIR`` exported in the developer shell (a
documented operator knob) silently re-points every cwd-isolated
cache test at one shared directory: ``engine.cache.cache_dir()``
resolves the env var before the cwd-relative ``data/cache``
default, so tmp-cwd isolation collapses and stale answers leak
across tests (the fixed batch key makes the collisions
deterministic). Scrub the cache-routing vars per test via
monkeypatch so the ambient environment cannot reach the suite;
tests that exercise env handling (test_cache) set their own values
through monkeypatch inside the test body, which still works
because monkeypatch records and restores around the test.
"""

import pytest

_CACHE_ENV_VARS = (
    "REVIEW_CACHE_DIR",
    "REVIEW_CACHE_MAX_FILES",
    "REVIEW_CACHE_MAX_AGE_DAYS",
)


@pytest.fixture(autouse=True)
def _scrub_ambient_cache_env(monkeypatch):
    for var in _CACHE_ENV_VARS:
        monkeypatch.delenv(var, raising=False)
