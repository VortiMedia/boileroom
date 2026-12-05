#!/usr/bin/env python3
"""A stand-in for the worker, the reader and the open step. It calls no model.

The tests name it in a real config file, so the pipeline runs it as it runs a model CLI.
What it does for a ticket is read from BEHAVIORS/<ticket>.json:

    {"build": "ok", "fix": "ok", "reader": ["block", "pass"]}

Every call is appended to BEHAVIORS/calls.log as "<action> <ticket>".
"""
import json
import subprocess
import sys
import time
from pathlib import Path


def git(folder, *arguments):
    subprocess.run(["git", "-C", str(folder), *arguments], check=True, capture_output=True)


def report(state, reason=""):
    print("Some words before the report.")
    print(json.dumps({"state": state, "files": ["words.txt"], "reason": reason}))


def build(plan, ticket, worktree, proof_file, checkout, live):
    kind = plan.get("build", "ok")
    word = plan.get("word", ticket)
    if kind == "sleep":
        time.sleep(30)
    if kind == "limit":
        print("You have hit your usage limit.")
        return 1
    if kind == "silent":
        print("All done, I think.")
        return 0
    if kind == "blocked":
        report("blocked", "needs a key nobody gave me")
        return 0
    proof_file.write_text(f"grep -qx {word} {live}/words.txt\n", encoding="utf-8")
    if kind == "already":
        report("already-done")
        return 0
    with open(worktree / "words.txt", "a", encoding="utf-8") as words:
        words.write(f"{word}\n")
    if kind == "bad-check":
        (worktree / "BROKEN").write_text("x\n", encoding="utf-8")
    if kind == "no-commit":
        report("built")
        return 0
    git(worktree, "add", "-A")
    git(worktree, "commit", "-m", f"Add {word}")
    if plan.get("main_moves"):  # another change lands on the base while this ticket is being built
        with open(checkout / "words.txt", "a", encoding="utf-8") as words:
            words.write("other\n")
        git(checkout, "commit", "-am", "Another landing")
    report("built")
    return 0


def fix(plan, worktree):
    if plan.get("fix", "ok") == "ok" and (worktree / "BROKEN").exists():
        git(worktree, "rm", "-q", "BROKEN")
        git(worktree, "commit", "-m", "Remove what broke the check")
    report("built")
    return 0


def read(plan, calls):
    answers = plan.get("reader", ["pass"])
    answer = answers[min(calls, len(answers) - 1)]
    if answer == "limit":
        print("usage limit reached")
        return 1
    print(json.dumps({"verdict": answer, "reason": f"the stand-in says {answer}"}))
    return 0


def main(action, behaviors, ticket, *rest):
    folder = Path(behaviors)
    plan_file = folder / f"{ticket}.json"
    plan = json.loads(plan_file.read_text(encoding="utf-8")) if plan_file.is_file() else {}
    log = folder / "calls.log"
    line = f"{action} {ticket}"
    before = log.read_text(encoding="utf-8").splitlines().count(line) if log.is_file() else 0
    with open(log, "a", encoding="utf-8") as calls:
        calls.write(line + "\n")
    sys.stdin.read()
    if action == "build":
        return build(plan, ticket, Path(rest[0]), Path(rest[1]), Path(rest[2]), Path(rest[3]))
    if action == "fix":
        return fix(plan, Path(rest[0]))
    if action == "reader":
        return read(plan, before)
    return 0  # "open" and "notify" only leave their line in the log


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
