"""Run the real pipeline against a real git repository, a real ticket folder and a stand-in for the models."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
DEMO = REPO / "examples" / "demo"
STANDIN = str(REPO / "tests" / "standin.py")


class PipelineTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.app, self.live, self.tickets = self.root / "app", self.root / "live", self.root / "tickets"
        self.behaviors = self.root / "behaviors"
        for path in (self.app, self.tickets / "ready", self.behaviors):
            path.mkdir(parents=True)
        (self.app / "words.txt").write_text("first\n", encoding="utf-8")
        (self.app / "check.sh").write_text("test ! -e BROKEN && test -s words.txt\n", encoding="utf-8")
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "test")
        self.git("config", "user.email", "test@example.invalid")
        self.git("add", ".")
        self.git("commit", "-q", "-m", "First")
        for name in ("tickets.py", "release.sh"):
            (self.root / name).write_text((DEMO / name).read_text(encoding="utf-8"), encoding="utf-8")
        subprocess.run(["sh", str(self.root / "release.sh")], check=True)
        standin = [sys.executable, STANDIN]
        source = [sys.executable, "{config_dir}/tickets.py"]
        self.config = {
            "tickets": source + ["ready", "{config_dir}/tickets"],
            "claim": source + ["claim", "{config_dir}/tickets", "{ticket}"],
            "close": source + ["close", "{config_dir}/tickets", "{ticket}", "{proof_output_file}"],
            "block": source + ["block", "{config_dir}/tickets", "{ticket}", "{reason}"],
            "notify": standin + ["notify", "{config_dir}/behaviors", "pass"],
            "limit_pattern": "usage limit",
            "worker": {"build": standin + ["build", "{config_dir}/behaviors", "{ticket}", "{worktree}", "{proof_file}",
                                           "{checkout}", "{config_dir}/live"],
                       "fix": standin + ["fix", "{config_dir}/behaviors", "{ticket}", "{worktree}"]},
            "reader": {"command": standin + ["reader", "{config_dir}/behaviors", "{ticket}"]},
            "repositories": {"app": {
                "checkout": "{config_dir}/app", "base": "main", "live": "the folder {config_dir}/live",
                "check": ["sh", "check.sh"], "open": standin + ["open", "{config_dir}/behaviors", "{ticket}"],
                "land": ["git", "-C", "{checkout}", "merge", "--ff-only", "{branch}"],
                "release": ["sh", "{config_dir}/release.sh"]}},
        }

    def git(self, *arguments):
        return subprocess.run(["git", "-C", str(self.app), *arguments], check=True, capture_output=True, text=True).stdout

    def ticket(self, ticket_id, **behavior):
        ticket = {"id": ticket_id, "repository": "app", "title": f"words.txt has the line {ticket_id}"}
        (self.tickets / "ready" / f"{ticket_id}.json").write_text(json.dumps(ticket), encoding="utf-8")
        (self.behaviors / f"{ticket_id}.json").write_text(json.dumps(behavior), encoding="utf-8")

    def run_pass(self, *arguments, expect=0):
        (self.root / "boileroom.json").write_text(json.dumps(self.config), encoding="utf-8")
        run = subprocess.run(
            [sys.executable, str(REPO / "boileroom.py"), "run", "--config", str(self.root / "boileroom.json"),
             "--workers", "1", *arguments],
            capture_output=True, text=True, env=dict(os.environ, BOILEROOM_HOME=str(self.root / "home")), check=False)
        self.assertEqual(run.returncode, expect, run.stdout + run.stderr)
        return {line["ticket"]: line for line in map(json.loads, run.stdout.splitlines())}

    def receipt(self, ticket_id):
        return json.loads((self.root / "home" / "receipts" / f"{ticket_id}.json").read_text(encoding="utf-8"))

    def calls(self, line):
        return (self.behaviors / "calls.log").read_text(encoding="utf-8").splitlines().count(line)

    def live_words(self):
        return (self.live / "words.txt").read_text(encoding="utf-8").split()

    def test_a_ticket_is_carried_to_a_proof_on_the_live_system(self):
        self.ticket("T-1")
        lines = self.run_pass()
        self.assertEqual(lines["T-1"]["state"], "done")
        self.assertIn("T-1", self.live_words())
        closed = json.loads((self.tickets / "done" / "T-1.json").read_text(encoding="utf-8"))
        self.assertIn("proof", closed)
        receipt = self.receipt("T-1")
        self.assertEqual([event["step"] for event in receipt["events"]],
                         ["claim", "worktree", "build", "proof", "check", "open", "reader", "update", "check", "land",
                          "release", "proof", "close"])
        self.assertEqual(receipt["head"], self.git("rev-parse", "main").strip())
        self.assertFalse(Path(receipt["worktree"]).exists())

    def test_a_finished_ticket_is_not_carried_again(self):
        self.ticket("T-1")
        self.run_pass()
        (self.tickets / "done" / "T-1.json").rename(self.tickets / "ready" / "T-1.json")
        self.assertEqual(self.run_pass(), {})
        self.assertEqual(self.calls("build T-1"), 1)

    def test_a_proof_that_is_green_before_any_build_closes_the_ticket_when_the_reader_agrees(self):
        self.ticket("T-1", build="already", word="first")
        self.assertEqual(self.run_pass()["T-1"]["state"], "already-done")
        self.assertEqual(self.git("rev-list", "--count", "main").strip(), "1")
        self.assertTrue((self.tickets / "done" / "T-1.json").is_file())

    def test_already_done_is_blocked_when_the_reader_says_the_proof_cannot_fail(self):
        self.ticket("T-1", build="already", word="first", reader=["block"])
        self.assertEqual(self.run_pass()["T-1"]["state"], "blocked")
        self.assertIn("reader", json.loads((self.tickets / "blocked" / "T-1.json").read_text(encoding="utf-8"))["reason"])

    def test_a_proof_that_is_green_before_the_change_is_live_blocks_the_build(self):
        self.ticket("T-1", word="first")
        line = self.run_pass()["T-1"]
        self.assertEqual(line["state"], "blocked")
        self.assertIn("cannot fail", line["reason"])

    def test_a_red_check_gets_one_fix_in_the_same_session(self):
        self.ticket("T-1", build="bad-check")
        self.assertEqual(self.run_pass()["T-1"]["state"], "done")
        self.assertEqual(self.calls("fix T-1"), 1)
        self.assertEqual(self.receipt("T-1")["fixes"], ["check"])

    def test_a_check_still_red_after_one_fix_blocks_the_ticket(self):
        self.ticket("T-1", build="bad-check", fix="no")
        line = self.run_pass()["T-1"]
        self.assertEqual((line["state"], line["reason"]), ("blocked", "check is still red after one fix"))
        self.assertEqual(self.calls("fix T-1"), 1)
        self.assertNotIn("T-1", self.live_words())

    def test_a_reader_block_gets_one_fix_and_a_second_read(self):
        self.ticket("T-1", reader=["block", "pass"])
        self.assertEqual(self.run_pass()["T-1"]["state"], "done")
        self.assertEqual((self.calls("fix T-1"), self.calls("reader T-1")), (1, 2))

    def test_a_second_reader_block_ends_the_ticket(self):
        self.ticket("T-1", reader=["block", "block"])
        self.assertEqual(self.run_pass()["T-1"]["state"], "blocked")
        self.assertNotIn("T-1", self.live_words())

    def test_a_build_past_its_time_is_blocked_with_no_retry(self):
        self.ticket("T-1", build="sleep")
        self.config["limits"] = {"build_seconds": 1}
        line = self.run_pass()["T-1"]
        self.assertEqual((line["state"], line["reason"]), ("blocked", "the build passed 1 seconds"))
        self.assertEqual(self.run_pass(), {})
        self.assertEqual(self.calls("build T-1"), 1)

    def test_a_worker_with_no_report_or_no_commit_is_blocked(self):
        self.ticket("T-1", build="silent")
        self.ticket("T-2", build="no-commit")
        self.ticket("T-3", build="blocked")
        self.config["limits"] = {"blocked_in_a_row": 9}
        lines = self.run_pass()
        self.assertEqual(lines["T-1"]["reason"], "the worker ended build with no report line")
        self.assertEqual(lines["T-2"]["reason"], "the worker reported a build and git shows no commit")
        self.assertEqual(lines["T-3"]["reason"], "needs a key nobody gave me")

    def test_a_usage_limit_stops_the_pass_and_the_next_pass_resumes_the_ticket(self):
        self.ticket("T-1", build="limit")
        self.ticket("T-2")
        lines = self.run_pass()
        self.assertEqual((lines["T-1"]["state"], lines["T-2"]["state"]), ("waiting", "not-started"))
        self.assertTrue((self.tickets / "claimed" / "T-1.json").is_file())
        self.assertEqual(self.calls("build T-2"), 0)
        self.run_pass()
        self.assertEqual((self.calls("fix T-1"), self.calls("build T-1")), (1, 1))  # resumed, not started again

    def test_a_pass_that_stops_after_the_open_step_does_not_open_twice(self):
        self.ticket("T-1", reader=["limit", "pass"])
        self.assertEqual(self.run_pass()["T-1"]["state"], "waiting")
        self.assertEqual(self.run_pass()["T-1"]["state"], "done")
        self.assertEqual((self.calls("open T-1"), self.calls("build T-1")), (1, 1))

    def test_a_conflict_at_landing_goes_red_at_the_update_and_blocks_after_one_fix(self):
        (self.app / "check.sh").write_text("true\n", encoding="utf-8")
        self.git("commit", "-qam", "A check that passes")
        self.ticket("T-1", main_moves=True, fix="no")
        line = self.run_pass()["T-1"]
        self.assertEqual((line["state"], line["reason"]), ("blocked", "land is still red after one fix"))
        receipt = self.receipt("T-1")
        self.assertEqual([event["exit"] for event in receipt["events"] if event["step"] == "update"], [1, 1])
        self.assertNotIn("land", [event["step"] for event in receipt["events"]])

    def test_a_red_proof_after_landing_waits_and_is_proven_by_code_on_a_later_pass(self):
        self.ticket("T-1")
        self.config["repositories"]["app"]["release"] = ["true"]
        self.assertEqual(self.run_pass()["T-1"]["state"], "landed-unproven")
        self.config["repositories"]["app"]["release"] = ["sh", "{config_dir}/release.sh"]
        receipt = self.receipt("T-1")
        del receipt["released"]
        (self.root / "home" / "receipts" / "T-1.json").write_text(json.dumps(receipt), encoding="utf-8")
        self.assertEqual(self.run_pass()["T-1"]["state"], "done")
        self.assertEqual(self.calls("build T-1"), 1)

    def test_a_proof_red_past_the_limit_is_blocked_with_the_revert_command(self):
        self.ticket("T-1")
        self.config["repositories"]["app"]["release"] = ["true"]
        self.run_pass()
        self.config["limits"] = {"unproven_hours": 0}
        line = self.run_pass()["T-1"]
        self.assertEqual(line["state"], "blocked")
        self.assertIn(f"revert {self.receipt('T-1')['head']}", line["reason"])

    def test_three_blocked_in_a_row_stop_the_repository_and_notify_once(self):
        for number in range(1, 6):
            self.ticket(f"T-{number}", build="blocked")
        lines = self.run_pass()
        self.assertEqual([lines[f"T-{number}"]["state"] for number in range(1, 6)],
                         ["blocked", "blocked", "blocked", "not-started", "not-started"])
        self.assertEqual(self.calls("notify pass"), 1)

    def test_a_ticket_for_a_repository_with_no_row_is_not_started(self):
        self.ticket("T-1")
        ticket = dict(json.loads((self.tickets / "ready" / "T-1.json").read_text(encoding="utf-8")), repository="other")
        (self.tickets / "ready" / "T-1.json").write_text(json.dumps(ticket), encoding="utf-8")
        self.assertEqual(self.run_pass()["T-1"]["state"], "not-started")

    def test_a_config_the_pipeline_cannot_use_exits_2(self):
        del self.config["repositories"]["app"]["release"]
        self.run_pass(expect=2)


if __name__ == "__main__":
    unittest.main()
