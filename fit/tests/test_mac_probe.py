"""CI's Mac probe: started again while GitHub has no Mac free, and never when a Mac ran it and failed.

`.github/mac-probe.sh` is run whole, against a stand-in `gh` that answers from a list."""

import json
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).parents[2]
NO_MAC = ("cancelled", "")  # GitHub gave up queueing: no runner ever took the job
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
    print(plan[started - 1][1])
else:
    polled = here / f"polled{started}"
    if not polled.exists():
        polled.touch()
        sys.exit(1)  # the first look at each run fails, as a network blip does
    print(plan[started - 1][0])
"""


def run(tmp_path: Path, plan: list[object], tries: int = 4) -> tuple[int, str, str, str]:
    """The script's exit code, words, outputs and calls, when GitHub answers `plan` in turn."""
    gh = tmp_path / "gh"
    gh.write_text(FAKE_GH)
    gh.chmod(0o755)
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    output = tmp_path / "output"
    done = subprocess.run(
        ["bash", str(ROOT / ".github/mac-probe.sh")],
        env={
            **os.environ,
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "FAKE": str(tmp_path),
            "REPO": "o/r",
            "REF": "main",
            "SHA": "abc",
            "TRIES": str(tries),
            "PAUSE": "0",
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
    code, _, output, calls = run(tmp_path, [("success", "GitHub Actions 7")])
    assert code == 0
    assert output == "run=1001\n"
    assert "ref=main" in calls
    assert "inputs[sha]=abc" in calls


def test_no_mac_free_is_tried_again(tmp_path: Path) -> None:
    code, words, output, _ = run(tmp_path, [NO_MAC, "refused", NO_MAC, ("success", "Mac 7")])
    assert code == 0, words
    assert output == "run=1004\n"


def test_a_mac_that_ran_it_and_failed_is_not_tried_again(tmp_path: Path) -> None:
    for i, conclusion in enumerate(("failure", "cancelled", "timed_out")):
        folder = tmp_path / str(i)
        folder.mkdir()
        code, words, output, calls = run(folder, [(conclusion, "Mac 7"), ("success", "Mac 8")])
        assert code == 1
        assert conclusion in words
        assert output == ""
        assert calls.count("/dispatches") == 1


def test_no_mac_all_day_says_so_and_fails(tmp_path: Path) -> None:
    code, words, output, _ = run(tmp_path, [NO_MAC, NO_MAC], tries=2)
    assert code == 1
    assert "no Mac free" in words
    assert output == ""
