#!/usr/bin/env python3
"""Boileroom: carry a ticket from a ready list to a proof on the live system.

Code runs every step. A model is called at two places only: the worker that builds
and the reader that reviews. Every step that touches your own tools (the ticket
source, the worker, the reader, the check, the landing, the release) is a command
named in one JSON config file.

    boileroom.py run [--ticket ID] [--max N] [--workers N]   one pass over the ready list
    boileroom.py check                                       read the config and try what it names
    boileroom.py status                                      one line for each receipt

Exit codes: 0 the pass ran, 1 a ticket hit an error the pipeline does not know,
2 a config the pipeline cannot use, 3 `check` found a fault.
"""
import argparse
import concurrent.futures
import datetime
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

SOURCE = Path(__file__).resolve().parent
END_STATES = ("done", "already-done", "blocked")
LIMITS = {"build_seconds": 1800, "fix_seconds": 600, "reader_seconds": 600, "step_seconds": 600,
          "unproven_hours": 24, "blocked_in_a_row": 3, "workers": 6}
REPOSITORY_COMMANDS = ("check", "land", "release")
TICKET_ID = re.compile(r"[A-Za-z0-9_.-]{1,60}")
PLACEHOLDER = re.compile(r"\{([a-z_]+)\}")


class ConfigError(Exception):
    """The config file cannot be used."""


class Blocked(Exception):
    """The ticket ends here, with one reason."""


class LimitHit(Exception):
    """A model command reported a usage limit. The pass starts no more workers."""


class ClaimRefused(Exception):
    """The ticket source refused the claim, so the ticket is left alone."""


# ---------------------------------------------------------------- config

def home():
    return Path(os.environ.get("BOILEROOM_HOME", "~/.boileroom")).expanduser()


def fill(text, values):
    """Replace each known {name} in text, then expand a leading ~."""
    filled = PLACEHOLDER.sub(lambda found: str(values.get(found.group(1), found.group(0))), text)
    return os.path.expanduser(filled) if filled.startswith("~") else filled


def require_command(value, name):
    if not (isinstance(value, list) and value and all(isinstance(part, str) for part in value)):
        raise ConfigError(f"{name} must be a list of strings: the program, then its arguments")


def load_config(path):
    path = Path(path).expanduser()
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"no config file at {path}")
    except json.JSONDecodeError as fault:
        raise ConfigError(f"{path} is not JSON: {fault}")
    if not isinstance(config, dict):
        raise ConfigError(f"{path} must hold one JSON object")
    config["config_dir"] = str(path.resolve().parent)
    for name in ("tickets", "claim", "close"):
        require_command(config.get(name), name)
    for name in ("block", "notify"):
        if name in config:
            require_command(config[name], name)
    worker, reader = config.get("worker"), config.get("reader")
    if not isinstance(worker, dict) or not isinstance(reader, dict):
        raise ConfigError("worker and reader must each be an object")
    require_command(worker.get("build"), "worker.build")
    require_command(worker.get("fix"), "worker.fix")
    require_command(reader.get("command"), "reader.command")
    repositories = config.get("repositories")
    if not isinstance(repositories, dict) or not repositories:
        raise ConfigError("repositories must name at least one repository")
    for name, repository in repositories.items():
        if not isinstance(repository, dict):
            raise ConfigError(f"repository {name} must be an object")
        for field in ("checkout", "base", "live"):
            if not isinstance(repository.get(field), str) or not repository[field]:
                raise ConfigError(f"repository {name} needs the text field {field}")
            repository[field] = fill(repository[field], config)
        for field in REPOSITORY_COMMANDS:
            require_command(repository.get(field), f"repository {name}: {field}")
        for field in ("update", "open"):
            if field in repository:
                require_command(repository[field], f"repository {name}: {field}")
    unknown = set(config.get("limits", {})) - set(LIMITS)
    if unknown:
        raise ConfigError(f"unknown limits: {', '.join(sorted(unknown))}")
    config["limits"] = dict(LIMITS, **config.get("limits", {}))
    if "limit_pattern" in config:
        try:
            re.compile(config["limit_pattern"])
        except re.error as fault:
            raise ConfigError(f"limit_pattern is not a regular expression: {fault}")
    return config


# ---------------------------------------------------------------- commands

class Result:
    def __init__(self, code, output, seconds):
        self.code, self.output, self.seconds = code, output, seconds


def run_command(command, values, cwd=None, stdin=None, timeout=600):
    """Run one configured command with no shell. A timeout kills its whole process group and returns 124."""
    argv = [fill(part, values) for part in command]
    started = time.monotonic()
    try:
        process = subprocess.Popen(argv, cwd=cwd, text=True, start_new_session=True,
                                   stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    except OSError as fault:
        return Result(127, f"cannot start {argv[0]}: {fault}", 0.0)
    try:
        output, _ = process.communicate(stdin, timeout=timeout)
        code = process.returncode
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        output, _ = process.communicate()
        output, code = f"{output}\n[stopped after {timeout} seconds]", 124
    return Result(code, output, round(time.monotonic() - started, 1))


def last_json(text, key):
    """The last JSON object in text that has this key, or None."""
    decoder, found, at = json.JSONDecoder(), None, text.find("{")
    while at != -1:
        try:
            value, _ = decoder.raw_decode(text[at:])
        except json.JSONDecodeError:
            value = None
        if isinstance(value, dict) and key in value:
            found = value
        at = text.find("{", at + 1)
    return found


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------- receipts

def receipt_path(ticket_id):
    return home() / "receipts" / f"{ticket_id}.json"


def load_receipt(ticket_id):
    try:
        return json.loads(receipt_path(ticket_id).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None


def save_receipt(receipt):
    path = receipt_path(receipt["ticket"]["id"])
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = path.with_suffix(".tmp")
    scratch.write_text(json.dumps(receipt, indent=1) + "\n", encoding="utf-8")
    os.replace(scratch, path)


class repository_lock:
    """One landing at a time for each repository, across threads and across passes."""

    def __init__(self, name):
        self.path = home() / "locks" / f"{name}.lock"

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = open(self.path, "w")
        fcntl.flock(self.handle, fcntl.LOCK_EX)

    def __exit__(self, *_):
        self.handle.close()


def ticket_lock(ticket_id):
    """Hold a ticket for this pass. Returns None when another pass holds it."""
    path = home() / "locks" / f"ticket-{ticket_id}.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(path, "w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle


# ---------------------------------------------------------------- one ticket

class Job:
    """One ticket on its way through the steps. All state lives in the receipt."""

    def __init__(self, config, ticket, receipt=None):
        self.config, self.ticket = config, ticket
        self.repository = config["repositories"][ticket["repository"]]
        self.limits = config["limits"]
        folder = home() / "tickets" / ticket["id"]
        folder.mkdir(parents=True, exist_ok=True)
        self.folder = folder
        self.receipt = receipt or {
            "ticket": ticket, "state": "running", "started": now(), "session": str(uuid.uuid4()),
            "branch": f"boileroom/{ticket['id']}", "fixes": [], "events": [],
            "worktree": str(home() / "worktrees" / ticket["repository"] / ticket["id"]),
        }
        self.worktree = self.receipt["worktree"]
        self.proof_file = folder / "proof.sh"
        self.values = dict(
            config_dir=config["config_dir"], ticket=ticket["id"], title=ticket.get("title", ""),
            repository=ticket["repository"], checkout=self.repository["checkout"], base=self.repository["base"],
            live=self.repository["live"], worktree=self.worktree, branch=self.receipt["branch"],
            session=self.receipt["session"], proof_file=str(self.proof_file),
            proof_output_file=str(folder / "proof-output.txt"), check=" ".join(self.repository["check"]),
            model=ticket.get("model") or config["worker"].get("model", ""), head=self.receipt.get("head", ""), reason="",
        )
        save_receipt(self.receipt)

    def step(self, name, command, cwd=None, stdin=None, timeout=None, **extra):
        result = run_command(command, dict(self.values, **extra), cwd, stdin, timeout or self.limits["step_seconds"])
        self.receipt["events"].append({"step": name, "at": now(), "seconds": result.seconds, "exit": result.code,
                                       "output": result.output[-3000:]})
        save_receipt(self.receipt)
        return result

    def model_step(self, name, command, stdin, timeout, **extra):
        """A step that calls a model: a usage limit stops the pass and leaves the ticket where it is."""
        result = self.step(name, command, self.worktree, stdin, timeout, **extra)
        pattern = self.config.get("limit_pattern")
        if result.code != 0 and pattern and re.search(pattern, result.output, re.IGNORECASE):
            raise LimitHit(f"{name}: {result.output.strip()[-200:]}")
        return result

    def git(self, *arguments, cwd=None):
        return run_command(["git", *arguments], {}, cwd or self.worktree, timeout=120)

    # step 1
    def claim(self):
        if self.receipt.get("claimed"):
            return
        result = self.step("claim", self.config["claim"])
        if result.code != 0:
            raise ClaimRefused(f"claim exited {result.code}")
        self.receipt["claimed"] = True

    def make_worktree(self):
        if Path(self.worktree).is_dir():
            return
        checkout, branch = self.repository["checkout"], self.receipt["branch"]
        known = self.git("rev-parse", "--verify", "--quiet", f"refs/heads/{branch}", cwd=checkout).code == 0
        arguments = [self.worktree, branch] if known else ["-b", branch, self.worktree, self.repository["base"]]
        result = self.step("worktree", ["git", "worktree", "add", *arguments], cwd=checkout)
        if result.code != 0:
            raise Blocked(f"git could not make the worktree (exit {result.code})")

    # step 2
    def build(self):
        if "report" in self.receipt:
            return self.receipt["report"]
        worker = self.config["worker"]
        brief = Path(fill(worker.get("brief", str(SOURCE / "brief.md")), self.values)).read_text(encoding="utf-8")
        prompt = f"{fill(brief, self.values)}\n\nThe ticket:\n{json.dumps(self.ticket, indent=1)}\n"
        resumed = self.receipt.get("worker_started")
        self.receipt["worker_started"] = True
        result = self.model_step("build", worker["fix"] if resumed else worker["build"], prompt,
                                 self.limits["build_seconds"])
        if result.code == 124:
            raise Blocked(f"the build passed {self.limits['build_seconds']} seconds")
        self.receipt["report"] = self.read_report(result, "build")
        save_receipt(self.receipt)
        return self.receipt["report"]

    def read_report(self, result, name):
        if result.code != 0:
            raise Blocked(f"the worker exited {result.code} at {name}")
        report = last_json(result.output, "state")
        if not report or report["state"] not in ("built", "already-done", "blocked"):
            raise Blocked(f"the worker ended {name} with no report line")
        if report["state"] == "blocked":
            raise Blocked(str(report.get("reason") or "the worker gave no reason"))
        return report

    def fix(self, gate, output):
        """Resume the same worker session once for this gate, with the real output."""
        if gate in self.receipt["fixes"]:
            raise Blocked(f"{gate} is still red after one fix")
        self.receipt["fixes"].append(gate)
        prompt = (f"The step `{gate}` failed after your report. Its real output is below. Fix it in the same worktree, "
                  f"run the whole check command (`{self.values['check']}`), commit, and end with the same one JSON "
                  f"line as before.\n\n{output[-6000:]}\n")
        result = self.model_step(f"fix:{gate}", self.config["worker"]["fix"], prompt, self.limits["fix_seconds"])
        if result.code == 124:
            raise Blocked(f"the fix for {gate} passed {self.limits['fix_seconds']} seconds")
        self.read_report(result, f"the fix for {gate}")
        self.need_commit()

    def gate(self, name, attempt):
        """Run attempt, which returns (passed, output). Red gets one fix and one more attempt."""
        passed, output = attempt()
        if passed:
            return
        self.fix(name, output)
        if name != "check":
            self.need_green_check()
        passed, _ = attempt()
        if not passed:
            raise Blocked(f"{name} is still red after one fix")

    def proof(self):
        if not self.proof_file.is_file():
            raise Blocked("the worker left no proof file")
        return self.step("proof", ["sh", str(self.proof_file)], cwd=str(self.folder))

    def need_commit(self):
        ahead = self.git("rev-list", "--count", f"{self.repository['base']}..HEAD")
        if ahead.code != 0 or ahead.output.strip() == "0":
            raise Blocked("the worker reported a build and git shows no commit")
        if self.git("status", "--porcelain", "--untracked-files=no").output.strip():
            raise Blocked("the worker left changes that are not committed")

    # step 3
    def check(self):
        result = self.step("check", self.repository["check"], cwd=self.worktree)
        return result.code == 0, result.output

    def need_green_check(self):
        passed, _ = self.check()
        if not passed:
            raise Blocked("the check is red after a fix")

    # step 5
    def read(self, question):
        reader = self.config["reader"]
        diff = self.git("diff", f"{self.repository['base']}...HEAD").output
        text = Path(fill(reader.get("brief", str(SOURCE / "reader.md")), self.values)).read_text(encoding="utf-8")
        prompt = (f"{fill(text, self.values)}\n\nQuestion: {question}\n\nThe ticket:\n{json.dumps(self.ticket, indent=1)}\n\n"
                  f"The proof file:\n{self.proof_file.read_text(encoding='utf-8')}\n\nThe diff:\n{diff[:60000]}\n")
        result = self.model_step("reader", reader["command"], prompt, self.limits["reader_seconds"],
                                 model=reader.get("model", ""))
        verdict = last_json(result.output, "verdict") if result.code == 0 else None
        if not verdict or verdict["verdict"] not in ("pass", "block"):
            raise Blocked(f"the reader gave no verdict (exit {result.code})")
        return verdict["verdict"] == "pass", f"The reader blocked the change: {verdict.get('reason', '')}"

    def already_done(self):
        if self.proof().code != 0:
            raise Blocked("the worker reported already-done and the proof does not exit 0")
        agreed, reason = self.read("The worker reports that the outcome is already true and built nothing. "
                                   "Would this proof exit nonzero if the outcome were missing?")
        if not agreed:
            raise Blocked(reason)
        return self.close("already-done")

    # steps 4 and 6
    def land(self):
        update = self.repository.get("update", ["git", "rebase", "{base}"])

        def attempt():
            result = self.step("update", update, cwd=self.worktree)
            if result.code != 0:
                self.git("rebase", "--abort")
                return False, f"`{' '.join(update)}` failed. Bring the branch up to date with {self.values['base']} " \
                              f"and resolve the conflict.\n{result.output}"
            passed, output = self.check()
            if not passed:
                return False, output
            self.values["head"] = self.receipt["head"] = self.git("rev-parse", "HEAD").output.strip()
            result = self.step("land", self.repository["land"], cwd=self.worktree)
            return result.code == 0, result.output

        with repository_lock(self.ticket["repository"]):
            self.gate("land", attempt)
        self.receipt["landed"] = now()
        save_receipt(self.receipt)

    # steps 7, 8 and 9
    def prove(self):
        if not self.receipt.get("released"):
            result = self.step("release", self.repository["release"], cwd=self.repository["checkout"])
            if result.code != 0:
                return self.unproven(f"the release exited {result.code}")
            self.receipt["released"] = now()
        if self.proof().code != 0:
            return self.unproven("the proof is red on the live system")
        return self.close("done")

    def unproven(self, reason):
        self.receipt.update(state="landed-unproven", reason=reason)
        save_receipt(self.receipt)
        return "landed-unproven"

    def close(self, state):
        proof = self.receipt["events"][-1]
        Path(self.values["proof_output_file"]).write_text(proof["output"], encoding="utf-8")
        if self.step("close", self.config["close"]).code != 0:
            return self.unproven("the proof passed and the ticket source refused the close")
        self.receipt.update(state=state, reason="", ended=now(), proof_output=proof["output"])
        save_receipt(self.receipt)
        self.git("worktree", "remove", "--force", self.worktree, cwd=self.repository["checkout"])
        self.git("branch", "-D", self.receipt["branch"], cwd=self.repository["checkout"])
        return state

    def block(self, reason):
        self.receipt.update(state="blocked", reason=reason, ended=now())
        save_receipt(self.receipt)
        if "block" in self.config:
            self.step("block", self.config["block"], reason=reason)
        return "blocked"

    def carry(self):
        """Steps 1 to 9. Returns the state the ticket is left in."""
        self.claim()
        self.make_worktree()
        report = self.build()
        if report["state"] == "already-done":
            return self.already_done()
        if not self.receipt.get("landed"):
            self.need_commit()
            if self.proof().code == 0:
                raise Blocked("the proof exits 0 before the change is live, so it cannot fail")
            self.gate("check", self.check)
            if "open" in self.repository and not self.receipt.get("opened"):
                if self.step("open", self.repository["open"], cwd=self.worktree).code != 0:
                    raise Blocked("the open step failed")
                self.receipt["opened"] = now()
            self.gate("reader", lambda: self.read("Should this change land?"))
            self.land()
        return self.prove()


# ---------------------------------------------------------------- one pass

class Pass:
    """What one pass shares between its workers."""

    def __init__(self, config):
        self.config, self.lock = config, threading.Lock()
        self.limit_hit, self.blocked_in_a_row, self.stopped, self.errors = None, {}, set(), 0

    def count(self, repository, state):
        with self.lock:
            if state == "blocked":
                self.blocked_in_a_row[repository] = self.blocked_in_a_row.get(repository, 0) + 1
            elif state in ("done", "already-done"):
                self.blocked_in_a_row[repository] = 0
            limit = self.config["limits"]["blocked_in_a_row"]
            if self.blocked_in_a_row.get(repository, 0) < limit or repository in self.stopped:
                return
            self.stopped.add(repository)
        message = f"boileroom stopped {repository} for this pass: {limit} tickets blocked in a row"
        if "notify" in self.config:
            run_command(self.config["notify"], {"message": message, "config_dir": self.config["config_dir"]})

    def run(self, ticket):
        repository = ticket["repository"]
        if self.limit_hit:
            return result_line(ticket, "not-started", "a model reported a usage limit earlier in this pass")
        if repository in self.stopped:
            return result_line(ticket, "not-started", f"{repository} is stopped for this pass")
        held = ticket_lock(ticket["id"])
        if not held:
            return result_line(ticket, "not-started", "another pass is carrying this ticket")
        job = Job(self.config, ticket, load_receipt(ticket["id"]))
        try:
            state = job.carry()
        except Blocked as fault:
            state = job.block(str(fault))
        except ClaimRefused as fault:
            job.receipt.update(state="waiting", reason=str(fault))
            state = "not-claimed"
        except LimitHit as fault:
            self.limit_hit = str(fault)
            job.receipt.update(state="waiting", reason=f"usage limit: {fault}")
            state = "waiting"
        except Exception as fault:  # an unknown fault must not stop the other workers, and must not pass in silence
            self.errors += 1
            job.receipt.update(state="waiting", reason=f"error: {fault!r}")
            state = "error"
        save_receipt(job.receipt)
        held.close()
        self.count(repository, state)
        return result_line(ticket, state, job.receipt.get("reason", ""))


def result_line(ticket, state, reason=""):
    return {"ticket": ticket["id"], "repository": ticket.get("repository"), "state": state, "reason": reason,
            "receipt": str(receipt_path(ticket["id"]))}


def ready_tickets(config):
    """The ticket source prints a JSON list, best first. Each ticket has id, title and repository."""
    result = run_command(config["tickets"], config, timeout=config["limits"]["step_seconds"])
    if result.code != 0:
        raise ConfigError(f"the tickets command exited {result.code}: {result.output.strip()[-300:]}")
    try:
        tickets = json.loads(result.output)
    except json.JSONDecodeError:
        raise ConfigError("the tickets command did not print one JSON list")
    if not isinstance(tickets, list):
        raise ConfigError("the tickets command did not print one JSON list")
    for ticket in tickets:
        if not isinstance(ticket, dict) or not TICKET_ID.fullmatch(str(ticket.get("id", ""))):
            raise ConfigError(f"a ticket needs an id of letters, digits, _ . or -: {ticket!r}"[:300])
    return tickets


def retry_unproven(config):
    """Landed tickets whose proof was red: release and prove again, with no model. Past the limit they are blocked."""
    lines = []
    for path in sorted((home() / "receipts").glob("*.json")):
        receipt = json.loads(path.read_text(encoding="utf-8"))
        ticket = receipt["ticket"]
        if receipt.get("state") != "landed-unproven" or ticket.get("repository") not in config["repositories"]:
            continue
        job = Job(config, ticket, receipt)
        age = datetime.datetime.now(datetime.timezone.utc) - datetime.datetime.fromisoformat(receipt["landed"])
        if age > datetime.timedelta(hours=config["limits"]["unproven_hours"]):
            state = job.block(f"unproven: landed {receipt['landed']} and the proof is still red. To take it back: "
                              f"git -C {job.repository['checkout']} revert {receipt['head']}")
        else:
            state = job.prove()
        lines.append(result_line(ticket, state, job.receipt.get("reason", "")))
    return lines


def unfinished_tickets(config):
    """Tickets a pass claimed and left midway (a usage limit, a stopped pass). They are no longer on the ready list."""
    tickets = []
    for path in sorted((home() / "receipts").glob("*.json")):
        receipt = json.loads(path.read_text(encoding="utf-8"))
        if receipt.get("state") in ("waiting", "running") and receipt.get("claimed"):
            tickets.append(receipt["ticket"])
    return tickets


def run_pass(config, only=None, most=None, workers=None):
    lines = retry_unproven(config)
    chosen = unfinished_tickets(config)
    held = {ticket["id"] for ticket in chosen}
    for ticket in ready_tickets(config):
        receipt = load_receipt(ticket["id"])
        if ticket["id"] in held or (receipt and receipt.get("state") in END_STATES + ("landed-unproven",)):
            continue
        chosen.append(ticket)
    chosen = [ticket for ticket in chosen if not only or ticket["id"] == only]
    for ticket in [ticket for ticket in chosen if ticket.get("repository") not in config["repositories"]]:
        chosen.remove(ticket)
        lines.append(result_line(ticket, "not-started", "the config has no row for this ticket's repository"))
    this_pass = Pass(config)
    chosen = chosen[:most] if most else chosen
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers or config["limits"]["workers"]) as pool:
        lines += list(pool.map(this_pass.run, chosen))
    for line in lines:
        print(json.dumps(line), flush=True)
    return 1 if this_pass.errors else 0


def check_config(config):
    """Try what the config names without building anything. Prints one JSON line for each thing tried."""
    faults = 0

    def report(what, ok, detail=""):
        nonlocal faults
        faults += 0 if ok else 1
        print(json.dumps({"check": what, "ok": ok, "detail": detail}))

    commands = {name: config[name] for name in ("tickets", "claim", "close", "block", "notify") if name in config}
    commands.update({"worker.build": config["worker"]["build"], "worker.fix": config["worker"]["fix"],
                     "reader.command": config["reader"]["command"]})
    for name, repository in config["repositories"].items():
        commands.update({f"{name}.{field}": repository[field] for field in REPOSITORY_COMMANDS + ("update", "open")
                         if field in repository})
        probe = run_command(["git", "rev-parse", "--verify", "--quiet", repository["base"]], {}, repository["checkout"])
        report(f"{name}: checkout has {repository['base']}", probe.code == 0, repository["checkout"])
    for name, command in commands.items():
        program = fill(command[0], config)
        report(f"{name}: program", shutil.which(program) is not None, program)
    try:
        report("tickets: ready list", True, f"{len(ready_tickets(config))} tickets")
    except ConfigError as fault:
        report("tickets: ready list", False, str(fault))
    return 3 if faults else 0


def print_status():
    for path in sorted((home() / "receipts").glob("*.json")):
        receipt = json.loads(path.read_text(encoding="utf-8"))
        print(json.dumps({"ticket": receipt["ticket"]["id"], "state": receipt.get("state"),
                          "reason": receipt.get("reason", ""), "fixes": receipt.get("fixes", []),
                          "seconds": round(sum(event["seconds"] for event in receipt.get("events", [])), 1)}))
    return 0


def main(arguments=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("action", choices=("run", "check", "status"))
    parser.add_argument("--config", default=os.environ.get("BOILEROOM_CONFIG", "~/.boileroom/boileroom.json"))
    parser.add_argument("--ticket", help="carry only the ready ticket with this id")
    parser.add_argument("--max", type=int, dest="most", help="start at most this many tickets in the pass")
    parser.add_argument("--workers", type=int, help="tickets carried at the same time (default: limits.workers, 6)")
    options = parser.parse_args(arguments)
    if options.action == "status":
        return print_status()
    try:
        config = load_config(options.config)
        if options.action == "check":
            return check_config(config)
        return run_pass(config, options.ticket, options.most, options.workers)
    except ConfigError as fault:
        print(f"boileroom: {fault}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
