"""Stub-`gh` simulation of the pascal-lgtm gate workflow (#1855).

The gate's step script is inline bash in
``.github/workflows/pascal-lgtm.yml``; no test referenced it, so the
fork-head behaviour shipped untested. These tests extract the actual
``run: |`` block from the workflow file and execute it against a fake
``gh`` binary, asserting the observable contract:

- fork head (#1855): no status POST is attempted at all — the
  opened-run POST can succeed on a fork head and plant an
  un-overwritable FAILURE StatusContext, while the review-run POST
  403s — and the job result follows the verdict (pass 0, fail 1);
- same-repo head: the verdict is POSTed as the ``pascal-lgtm``
  StatusContext and the job stays a neutral reporter (exit 0),
  except a failed POST fails the step loudly (#1812).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github" / "workflows" / "pascal-lgtm.yml"
HEAD_SHA = "a" * 40
PR_NUMBER = "17"
REPO = "dooodledad/Pascal"


def _extract_run_block() -> str:
    lines = WORKFLOW.read_text(encoding="utf-8").splitlines()
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if stripped == "run: |":
            run_indent = len(line) - len(line.lstrip(" "))
            block: list[str] = []
            block_indent: int | None = None
            for following in lines[idx + 1 :]:
                if not following.strip():
                    block.append("")
                    continue
                indent = len(following) - len(following.lstrip(" "))
                if indent <= run_indent:
                    break
                if block_indent is None:
                    block_indent = indent
                block.append(following[block_indent:])
            script = "\n".join(block).rstrip() + "\n"
            assert "pascal-lgtm:" in script
            return script
    raise AssertionError("no run: | block found in pascal-lgtm workflow")


FAKE_GH = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$GH_CALLS"
case "$*" in
  *" -X POST "*)
    exit "${FAKE_POST_EXIT:-0}"
    ;;
esac
if [ -n "${FAKE_GET_FAIL:-}" ]; then exit 3; fi
cat "$FAKE_REVIEWS_JSON"
"""


def _run_gate(
    tmp_path: Path,
    *,
    head_repo: str,
    approved: bool,
    post_exit: str = "0",
    get_fail: bool = False,
    null_user_approved: bool = False,
) -> tuple[int, str]:
    if approved:
        review = {
            "user": {"login": "pascal-review[bot]"},
            "commit_id": HEAD_SHA,
            "state": "APPROVED",
            "body": f"LGTM <!-- pascal:lgtm:{REPO}#{PR_NUMBER}:{HEAD_SHA} -->",
        }
        pages: list = [[review]]
        if null_user_approved:
            # A review record whose user is null must not crash the
            # filter (#1839); it precedes the real approval.
            pages[0].insert(
                0,
                {
                    "user": None,
                    "commit_id": HEAD_SHA,
                    "state": "COMMENTED",
                    "body": "noise",
                },
            )
    else:
        pages = [[]]
    reviews_json = tmp_path / "reviews.json"
    reviews_json.write_text(json.dumps(pages), encoding="utf-8")

    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    gh = bin_dir / "gh"
    gh.write_text(FAKE_GH, encoding="utf-8")
    gh.chmod(0o755)

    calls = tmp_path / "gh-calls.txt"
    calls.write_text("", encoding="utf-8")
    script = tmp_path / "gate.sh"
    script.write_text(_extract_run_block(), encoding="utf-8")

    env = dict(os.environ)
    env.update(
        {
            "PATH": f"{bin_dir}:{env.get('PATH', '')}",
            "GH_TOKEN": "test-token",
            "PR_NUMBER": PR_NUMBER,
            "HEAD_SHA": HEAD_SHA,
            "HEAD_REPO": head_repo,
            "REPO": REPO,
            "GH_CALLS": str(calls),
            "FAKE_REVIEWS_JSON": str(reviews_json),
            "FAKE_POST_EXIT": post_exit,
            "FAKE_GET_FAIL": "1" if get_fail else "",
        }
    )
    proc = subprocess.run(
        ["bash", str(script)],
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    return proc.returncode, calls.read_text(encoding="utf-8")


def _posts(calls: str) -> list[str]:
    return [line for line in calls.splitlines() if " -X POST " in line]


pytestmark = pytest.mark.skipif(
    shutil.which("bash") is None or shutil.which("python3") is None,
    reason="gate simulation needs bash and python3",
)


def test_fork_head_approved_posts_nothing_and_exits_zero(tmp_path: Path) -> None:
    code, calls = _run_gate(tmp_path, head_repo="someone/Pascal", approved=True)
    assert code == 0
    assert _posts(calls) == []


def test_fork_head_unapproved_posts_nothing_and_exits_one(tmp_path: Path) -> None:
    code, calls = _run_gate(tmp_path, head_repo="someone/Pascal", approved=False)
    assert code == 1
    assert _posts(calls) == []


def test_same_repo_approved_posts_success_status(tmp_path: Path) -> None:
    code, calls = _run_gate(tmp_path, head_repo=REPO, approved=True)
    assert code == 0
    posts = _posts(calls)
    assert len(posts) == 1
    assert "statuses/" in posts[0]
    assert "state=success" in posts[0]
    assert "context=pascal-lgtm" in posts[0]


def test_same_repo_unapproved_posts_failure_status_but_job_neutral(
    tmp_path: Path,
) -> None:
    code, calls = _run_gate(tmp_path, head_repo=REPO, approved=False)
    # Same-repo design (#1458/#1819): the posted StatusContext carries
    # the verdict; the job itself stays neutral so no red CheckRun of
    # the required name is ever left on the head.
    assert code == 0
    posts = _posts(calls)
    assert len(posts) == 1
    assert "state=failure" in posts[0]


def test_same_repo_failed_post_fails_the_step(tmp_path: Path) -> None:
    code, calls = _run_gate(tmp_path, head_repo=REPO, approved=True, post_exit="1")
    # #1812: green-with-no-required-status must never pass silently.
    assert code == 1
    assert len(_posts(calls)) == 1


def test_reviews_fetch_failure_posts_nothing_and_exits_nonzero(
    tmp_path: Path,
) -> None:
    """Regression #1839: a failed reviews fetch must fail the job
    WITHOUT posting any verdict — a posted FAILURE masquerades as a
    definitive not-approved verdict and no event re-runs the gate."""
    code, calls = _run_gate(tmp_path, head_repo=REPO, approved=True, get_fail=True)
    assert code != 0
    assert _posts(calls) == []


def test_fork_head_fetch_failure_posts_nothing_and_exits_nonzero(
    tmp_path: Path,
) -> None:
    """Regression #1839 (fork arm): same fail-closed behaviour; the
    fork CheckRun fails instead of carrying a fake verdict."""
    code, calls = _run_gate(
        tmp_path, head_repo="someone/Pascal", approved=True, get_fail=True
    )
    assert code != 0
    assert _posts(calls) == []


def test_null_user_review_does_not_crash_filter(tmp_path: Path) -> None:
    """Regression #1839: a review with user null must not crash the
    login filter; the real approval still produces a success post."""
    code, calls = _run_gate(
        tmp_path, head_repo=REPO, approved=True, null_user_approved=True
    )
    assert code == 0
    posts = _posts(calls)
    assert len(posts) == 1
    assert "state=success" in posts[0]
