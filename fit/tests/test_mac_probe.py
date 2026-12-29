"""CI's Mac probe: asked for again while GitHub has no Mac free, never when a Mac ran it and failed.

`.github/mac-probe.sh` is run whole, against a stand-in `gh` that answers from a list."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
# (the run's conclusion, its job's, the machine that took the job). GitHub gave up queueing: the job
# is cancelled with no machine, and the run it fails says "failure" (ci run 51604086349, attempt 3).
NO_MAC = ("failure", "cancelled", "")
PASSED = ("success", "success", "GitHub Actions 7")

# The script only ever runs on CI's Linux, and the stand-in `gh` needs a shebang.
pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="runs only on CI's Linux")

FAKE_GH = """#!/usr/bin/env python3
import json, os, pathlib, sys
here = pathlib.Path(os.environ["FAKE"])
plan = json.loads((here / "plan.json").read_text())
seen = here / "started"
started = int(seen.read_text()) if seen.exists() else 0
call = " ".join(sys.argv[1:])
with (here / "calls").open("a") as log:
    log.write(call + "\\n")
if "/dispatches" in call:
    started += 1
    seen.write_text(str(started))
    if plan[started - 1] == "refused":
        sys.exit(1)
    print(1000 + started)
elif "/jobs" in call:
    late = here / f"late{started}"
    if not late.exists():
        late.touch()
        print("\\t")  # the run can end a moment before its job says how
    else:
        print("\\t".join(plan[started - 1][1:]))
else:
    polled = here / f"polled{started}"
    if plan[started - 1] == "gone" or not polled.exists():
        polled.touch()
        sys.exit(1)  # the first look at each run fails, as a network blip does
    print(plan[started - 1][0])
"""


def run(
    tmp_path: Path, plan: list[object], tries: int = 4, limit: int = 60
) -> tuple[int, str, str, str]:
    """The script's exit code, words, outputs and calls, when GitHub answers `plan` in turn."""
    gh = tmp_path / "gh"
    gh.write_text(FAKE_GH)
    gh.chmod(0o755)
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    output = tmp_path / "output"
    done = subprocess.run(  # noqa: S603
        ["bash", str(ROOT / ".github/mac-probe.sh")],  # noqa: S607
        env={
            **os.environ,
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "FAKE": str(tmp_path),
            "REPO": "o/r",
            "REF": "main",
            "SHA": "abc",
            "TRIES": str(tries),
            "PAUSE": "0",
            "LIMIT": str(limit),
            "RUNNER_TEMP": str(tmp_path),
            "GITHUB_OUTPUT": str(output),
        },
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    said = output.read_text() if output.exists() else ""
    return done.returncode, done.stdout + done.stderr, said, (tmp_path / "calls").read_text()


def test_a_mac_that_ran_it_hands_its_run_on(tmp_path: Path) -> None:
    code, _, output, calls = run(tmp_path, [PASSED])
    assert code == 0
    assert output == "run=1001\n"
    assert "ref=main" in calls
    assert "inputs[sha]=abc" in calls


def test_no_mac_free_is_tried_again(tmp_path: Path) -> None:
    code, words, output, _ = run(tmp_path, [NO_MAC, "refused", NO_MAC, PASSED])
    assert code == 0, words
    assert output == "run=1004\n"


def test_a_mac_that_ran_it_and_failed_is_not_tried_again(tmp_path: Path) -> None:
    for i, conclusion in enumerate(("failure", "cancelled", "timed_out")):
        folder = tmp_path / str(i)
        folder.mkdir()
        code, words, output, calls = run(folder, [("failure", conclusion, "Mac 7"), PASSED])
        assert code == 1
        assert conclusion in words
        assert output == "run=1001\n"  # its hash, if it got that far, is still compared
        assert calls.count("/dispatches") == 1


def test_no_mac_all_day_says_so_and_fails(tmp_path: Path) -> None:
    code, words, output, _ = run(tmp_path, [NO_MAC, NO_MAC], tries=2)
    assert code == 1
    assert "no Mac free" in words
    assert output == ""


def test_a_github_that_starts_nothing_is_not_called_a_lack_of_macs(tmp_path: Path) -> None:
    code, words, _, calls = run(tmp_path, ["refused"] * 30, tries=2)
    assert code == 1
    assert "would not start" in words
    assert "no Mac free" not in words
    assert calls.count("/dispatches") == 10


def test_a_run_that_cannot_be_read_ends_the_wait(tmp_path: Path) -> None:
    code, words, _, _ = run(tmp_path, ["gone"])
    assert code == 1
    assert "would not say" in words


def test_out_of_time_it_says_so_before_github_kills_it(tmp_path: Path) -> None:
    code, words, _, calls = run(tmp_path, [NO_MAC] * 4, limit=0)
    assert code == 1
    assert "no Mac free in 1 tries" in words
    assert calls.count("/dispatches") == 1


def test_the_run_it_waits_on_is_named_for_the_clean_up(tmp_path: Path) -> None:
    run(tmp_path, [NO_MAC, PASSED])
    assert (tmp_path / "mac-run").read_text() == "1002\n"
