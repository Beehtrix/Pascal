"""Regression #836: an ambient REVIEW_CACHE_DIR exported in the
developer shell must not defeat tmp-cwd isolation.

The env var is set at import time to simulate a shell export that
predates the pytest process; the autouse fixture in
tests/conftest.py must scrub it per test so cache_dir() falls back
to the cwd-relative default. Without the scrub this asserts the
shared ambient path instead and fails in any environment.
"""

import os
from pathlib import Path

from engine import cache

os.environ["REVIEW_CACHE_DIR"] = "/tmp/ambient-shared-cache-836"


def test_ambient_review_cache_dir_is_scrubbed_per_test(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert cache.cache_dir() == Path("data/cache")
