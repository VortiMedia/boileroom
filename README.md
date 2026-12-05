<p align="center">
  <img src="docs/boileroom-mark.svg" alt="boileroom: every ticket ends at a proof" width="900">
</p>

<p align="center"><strong>Carry a ticket from a ready list to a proof on the live system with no person prompting, and close it only when the proof passes.</strong></p>

<p align="center">
  <a href="https://github.com/VortiMedia/boileroom/actions/workflows/ci.yml"><img alt="CI status" src="https://github.com/VortiMedia/boileroom/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-242321"></a>
  <a href="#status"><img alt="Status: two demo tickets proven on macOS, real tickets not run" src="https://img.shields.io/badge/status-two%20demo%20tickets%20proven%20on%20macOS%2C%20real%20tickets%20not%20run-D85A2A"></a>
</p>

boileroom is one Python script and two prompts. Code runs every step. A model is called at two places only: the worker that builds, and the reader that reviews.

A **ticket** is one unit of work from your ticket source: an id, a repository, a title and any text you want the worker to see. The **worker** is an agent CLI that builds the change in a fresh git worktree. The **reader** is a second model call, with no tools, that reads the ticket, the proof and the diff and says pass or block. The **proof** is a shell script the worker writes first and must see fail. After the release, code runs it on the live system, and the ticket closes only when it exits 0. A **receipt** is the JSON file saved for each ticket, with every step, its exit code, its time and the end of its output. A **pass** is one run of `boileroom.py run` over the ready list.

Every step that touches your own tools is a command in one JSON config file: the ticket source, the worker, the reader, and for each repository the check, the landing, the release and a sentence that says what the live system is.

## Why boileroom

A person who prompts an agent ticket by ticket is the slow part. A loop that runs by itself has the opposite problem: it reports "fixed" because the agent said so, or because a change merged. Neither is the same as the thing working where people use it.

boileroom ends somewhere else: at a proof that exits 0 on the live system, after the release. The worker writes that proof first and must see it fail. Code, not an agent, decides what runs next. A red gate gets one fix, in the same worker session, and a second red blocks the ticket. Code lands one change at a time for each repository, under a lock, on the exact commit that was checked. The only state is one JSON receipt for each ticket, and the ticket source.

The reasons for each choice, and what is not proven, are in [docs/design.md](docs/design.md).

## How it works

```mermaid
flowchart TD
    L["Ready list<br/>from your ticket source"] --> C1["1 Claim<br/>and cut a worktree"]
    C1 --> B["2 Build<br/>the worker writes the proof first,<br/>sees it fail, builds, commits"]
    B -->|"proof already green"| AD["Proof exits 0 and the reader<br/>says it could fail"]
    AD --> DA(["already-done"])
    B -->|"blocked, no report, no commit,<br/>too slow, proof green too early"| BL(["blocked"])
    B --> K["3 Check<br/>the whole check, in the worktree"]
    K --> O["4 Open<br/>optional"]
    O --> R["5 Read<br/>the reader sees ticket, proof, diff"]
    R --> LD["6 Land<br/>lock, update, check, land"]
    LD --> RL["7 Release"]
    RL --> P["8 Prove<br/>code runs the proof on the live system"]
    P -->|"exit 0"| CL["9 Close<br/>the ticket source closes the ticket"]
    CL --> D(["done"])
    P -->|"exit not 0"| U(["landed-unproven<br/>proven again next pass, no model"])
    K -.->|"red"| FX["One fix<br/>same worker session, real output"]
    R -.->|"block"| FX
    LD -.->|"red"| FX
    FX -.->|"a second red"| BL
```

**The proof.** Before it builds, the worker writes `proof.sh`: read-only commands against the live system that exit 0 only when the ticket's outcome is true there. It runs it and must see it fail. If it already exits 0, the worker reports `already-done`, and code checks the proof and asks the reader whether it could ever fail. After the build, code runs the proof once more, before anything is live. It must exit nonzero, or the ticket is blocked: a proof that cannot fail proves nothing. After the release, code runs it for real. A proof that needs a key or a sign-in the worker does not hold means no build: the worker reports `blocked`.

**The gates and the one fix.** The gates are the check, the reader and the landing. A red gate gets one fix: code resumes the same worker session with the real output of the failed step, then runs the gate again. A second red blocks the ticket. After a fix at landing the reader does not read the diff again. Only the check runs again.

**The landing.** Code lands one change at a time for each repository, under a lock that holds across threads and across passes. It updates the branch (`git rebase {base}` unless you name another `update`), runs the whole check on that exact commit, then runs your `land` command. A conflict shows up as a failed update, and the fix is the worker resolving it.

**The states.** A receipt ends `done`, `already-done` or `blocked`. A ticket that has landed with a red proof is `landed-unproven`: each pass releases and proves it again with no model, and after 24 hours it is blocked with the `git revert` command that takes it back. Boileroom never reverts. `waiting` means the pass stopped early: a refused claim, a usage limit or an unknown error. A result line can also say `not-claimed`, `not-started` or `error`.

**Resuming.** Everything a pass needs is in the receipt, the branch `boileroom/<id>` and the ticket source. After a stop (a usage limit, a crash, a kill) the next pass resumes the worker session with `worker.fix`, skips steps that already ran, and does not claim or open twice. A blocked ticket is not carried again.

## Quick start

You need Python 3.9 or later (standard library only, nothing to install), git, and one agent CLI that is signed in. The example config uses `claude` (Claude Code).

```sh
git clone https://github.com/VortiMedia/boileroom ~/boileroom
python3 -m unittest discover -s ~/boileroom/tests
~/boileroom/examples/demo/setup.sh
python3 ~/boileroom/boileroom.py check --config ~/boileroom-demo/boileroom.json
python3 ~/boileroom/boileroom.py run --config ~/boileroom-demo/boileroom.json --ticket T-1
python3 ~/boileroom/boileroom.py status
cat ~/boileroom-demo/tickets/done/T-1.json
```

The example worker runs `claude` with `--dangerously-skip-permissions`, so it can run any command as you. Read [SECURITY.md](SECURITY.md) before the `run` line.

**`setup.sh`** makes a scratch folder, `~/boileroom-demo` (or the folder you name as its one argument), and refuses to write into one that exists. In it: `app/`, a small git repository on `main` with `greet.py`, a test and `check.sh` (the whole check); `live/`, the released copy, which is what `python3 ~/boileroom-demo/live/greet.py` runs; `tickets/ready/` with `T-1` (`--shout`) and `T-2` (no name greets `there`); and `boileroom.json`, `tickets.py` (a ticket source made of folders) and `release.sh`, which stand where your own tracker and deploy go. It prints four lines: `made`, `config`, `live` and `tickets`.

**`check`** tries what the config names without building anything. It prints one JSON line for each thing tried, with the keys `check`, `ok` and `detail`: the checkout has the base branch, each command's program is on your path, and how many tickets the ticket source printed. It exits 3 when one is not `ok`. It calls no model.

**`run --ticket T-1`** carries one ticket. It prints nothing until the pass ends, then one JSON line: the ticket, the repository, the state, the reason and the receipt path. `done` means the proof exited 0 on `live/`. Drop `--ticket` for the second ticket. Tickets run at the same time, up to `limits.workers` (6).

**`status`** prints one line for each receipt: the ticket, state, reason, the gates that got a fix, and the seconds the steps took. It needs no config. **`cat .../done/T-1.json`** shows the closed ticket with a `proof` field: the output of the proof on the live system, empty when the proof prints nothing.

State is in `~/.boileroom`: `receipts/<id>.json`, `tickets/<id>/proof.sh` (and `proof-output.txt`), `worktrees/<repository>/<id>` and `locks/`. A ticket's worktree and branch are removed when it closes and kept when it blocks. To run the demo again, remove `~/boileroom-demo` and `~/.boileroom`, or a receipt will tell the pass that `T-1` is done.

## A real run

On 2026-12-04, on macOS, from the demo that `setup.sh` makes, both tickets in one pass with `--workers 2`. The worker and the reader were both `claude-sonnet-5-5`. In every real run on this page the program was a local wrapper that supplies the sign-in token to `claude`, with the same arguments as the example config. The demo folder was a scratch folder, shown here at the default path. The whole pass took 29.2 seconds and printed:

```
{"ticket": "T-1", "repository": "app", "state": "done", "reason": "", "receipt": "~/.boileroom/receipts/T-1.json"}
{"ticket": "T-2", "repository": "app", "state": "done", "reason": "", "receipt": "~/.boileroom/receipts/T-2.json"}
```

`status` printed:

```
{"ticket": "T-1", "state": "done", "reason": "", "fixes": ["land"], "seconds": 28.8}
{"ticket": "T-2", "state": "done", "reason": "", "fixes": [], "seconds": 15.7}
```

The steps of `T-2`, from its receipt, as step, seconds, exit: claim 0.0 0; worktree 0.0 0; build 13.7 0; proof 0.0 1 (red before the change is live, as required); check 0.0 0; reader 2.0 0; update 0.0 0; check 0.0 0; land 0.0 0 (a fast-forward); release 0.0 0; proof 0.0 0; close 0.0 0.

`T-1` took the same steps, and its `update` exited 1. `T-2` had landed first, and both tickets edit the same line of `greet.py`, so `git rebase main` hit a conflict. This was not staged, it happened. Code resumed the worker session (`--session-id`, then `--resume`) with the real output as `fix:land`, which took 10.2 seconds and exited 0. The worker's report: "Rebased onto main, kept main's 'there' default plus --shout; check.sh exits 0". Then the check, the update, the check, the land, the release, the proof and the close all exited 0.

The proof the worker wrote for `T-1`, with the path shortened to the default demo folder:

```sh
#!/bin/sh
L=~/boileroom-demo/live/greet.py
[ "$(python3 $L --shout Ada)" = "HELLO, ADA!" ] || exit 1
[ "$(python3 $L Ada)" = "Hello, Ada!" ] || exit 1
```

The reader's verdict on `T-1`, word for word:

```json
{"verdict": "pass", "reason": "Diff adds --shout as the ticket describes, leaves default output unchanged, adds a test without weakening any; proof is read-only, runs against the live greet.py, and fails if shouting is missing or default output changes."}
```

The worker's report line for `T-2`, word for word:

```json
{"state": "built", "files": ["greet.py"], "reason": "Default name changed from world to there; proof.sh failed on live before the change and needs a release to pass."}
```

After the fix at landing the reader did not read `T-1` again: its receipt has one reader step. Only the check ran again.

## The config file

One JSON object. Every command is a list of strings: the program, then its arguments. Nothing goes through a shell, so write `["sh", "-c", "..."]` when you want one. A leading `~` in an argument is expanded.

| Field | Meaning |
|---|---|
| `tickets` | Prints the ready tickets as one JSON list, best first. Each has an `id` (letters, digits, `_`, `.`, `-`, up to 60 characters) and a `repository` (a key under `repositories`), and usually a `title`. A `model` replaces `worker.model`. The whole ticket goes to the worker |
| `claim` | Takes the ticket. Exit 0 means it is yours. Anything else leaves it alone |
| `close` | Closes the ticket. The proof's output is in the file `{proof_output_file}` |
| `block` | Optional. Told a ticket ended blocked, with `{reason}` |
| `notify` | Optional. Told with `{message}` that a repository is stopped for the pass |
| `worker.build`, `worker.fix` | The agent CLI, headless: prompt on standard input, runs in the worktree. `fix` resumes the session. It is the one fix for a gate and how a pass resumes a stopped worker |
| `worker.model`, `reader.model` | Optional. The value of `{model}` in that command |
| `worker.brief`, `reader.brief` | Optional. A prompt file in place of `brief.md` or `reader.md` |
| `reader.command` | A model call, prompt on standard input. Give it no tools |
| `limit_pattern` | Optional. A regular expression, matched without case against the output of a worker or reader call that exited nonzero. A match leaves the ticket `waiting` and starts no more workers in the pass |
| `limits` | Optional. Any of the seven below |
| `repositories` | One object for each repository a ticket can name |

The worker ends its reply with one JSON line, `{"state": "built" | "already-done" | "blocked", "files": [...], "reason": "..."}`. The reader ends with `{"verdict": "pass" | "block", "reason": "..."}`.

| Repository field | Meaning |
|---|---|
| `checkout` | The path of the repository. Worktrees are cut from it |
| `base` | The branch or ref worktrees are cut from and diffs are taken against |
| `live` | One sentence for the worker and the reader: what the live system is and how to read it |
| `check` | The whole check, run in the worktree. Exit 0 is green |
| `update` | Optional. Brings the branch up to date with `{base}`, in the worktree. Default `["git", "rebase", "{base}"]` |
| `open` | Optional. Runs once in the worktree, before the reader, for example to open a pull request. A failure blocks the ticket |
| `land` | Puts the branch on `{base}`, run in the worktree. It exits 0 only when the change has landed |
| `release` | Makes the landed change live, run in `{checkout}` |

`limits` and their defaults: `build_seconds` 1800, `fix_seconds` 600, `reader_seconds` 600 (a model call past its time is stopped and the ticket is blocked, with no retry), `step_seconds` 600 (every other command), `unproven_hours` 24, `blocked_in_a_row` 3, `workers` 6.

Placeholders are written `{name}` in any argument. Unknown names are left as they are. `{config_dir}` (the folder of the config file) works everywhere, including in `checkout`, `base` and `live`. In `tickets` it is the only one. `notify` also gets `{message}`. In the other commands: `{ticket}`, `{title}`, `{repository}`, `{checkout}`, `{base}`, `{live}`, `{worktree}`, `{branch}` (`boileroom/<id>`), `{session}` (a UUID for the ticket's worker session), `{model}`, `{proof_file}` (`~/.boileroom/tickets/<id>/proof.sh`), `{proof_output_file}`, `{check}` (the check as one line), `{head}` (the commit that was checked and landed, empty before the landing) and `{reason}` (empty except in `block`).

**Your own tracker.** Write four small commands over its CLI or API: print the ready tickets as JSON, claim one, close one with the proof output, and optionally mark one blocked. `examples/demo/tickets.py` is the whole of one, over folders. Order and dependencies are the ticket source's job: boileroom takes the list in the order it gives it.

**Your own agent CLI.** `worker.build` and `worker.fix` need a headless mode that reads a prompt on standard input, runs without asking for permission in its working folder, names a session when it starts and resumes that session by name. The example uses `--session-id {session}` and `--resume {session}`. The reader needs the same headless mode with tools off. Only Claude Code has run.

**Your own deploy.** `release` is any program that makes the landed change live and exits nonzero when it could not. `live` must say how to look at the result, because the worker writes its proof from that sentence.

**Landing through GitHub pull requests.** Not run. This row sets `base` to the remote branch, opens a pull request before the reader, and merges it at landing. The release first brings the checkout up to date. `deploy.sh` is yours.

```json
"app": {
  "checkout": "~/work/app",
  "base": "origin/main",
  "live": "the app at https://app.example.com. Read it with curl. The checkout is the source, not the live system.",
  "check": ["sh", "check.sh"],
  "update": ["sh", "-c", "git fetch origin && git rebase {base}"],
  "open": ["sh", "-c", "git push -u origin {branch} && gh pr create --fill --base main --head {branch}"],
  "land": ["sh", "-c", "git push --force-with-lease origin {branch} && gh pr merge {branch} --squash"],
  "release": ["sh", "-c", "git pull --ff-only && sh deploy.sh"]
}
```

Run `boileroom.py check` after every change to the file. It is how you find a program that is not on your path.

## Status

**Proven** means it ran for real. **Tested** means automated tests only. **Not run** means neither.

| Part | Status | What ran |
|---|---|---|
| Two tickets in parallel to a live proof | proven | The run above: 29.2 seconds, `--workers 2`, both tickets `done`. The program was a local wrapper that supplies the sign-in token to `claude`, with the same arguments as the example config. This holds for every real run on this page |
| A landing conflict, fixed once | proven | `T-1`: the update step hit a real rebase conflict, and one resumed worker session (`--session-id`, then `--resume`) fixed it in 10.2 seconds |
| The proof, red before and green after | proven | Both tickets: the proof exited 1 before the release and 0 after it |
| The reader | proven | Both tickets passed it, each in about 2 seconds. After the fix at landing the reader did not read `T-1` again |
| Quick start from a fresh clone in a clean home | proven | 2026-12-04, macOS, in a clean home folder that held only the agent CLI's sign-in. The 19 tests passed, `setup.sh` made the demo and `check` printed 12 lines, all `"ok": true`. The first `run --ticket T-1` ended `blocked` in half a second with `the worker exited 1 at build`: the plain `claude` binary was not signed in there, and the receipt holds its `Not logged in` line. With both folders removed, the demo made again and the worker and reader pointed at the wrapper, `run --ticket T-1` ended `done` in 12.9 seconds: build 10.3 seconds, proof exit 1 before the landing, reader 2.1 seconds with a `pass`, a fast-forward landing, the release, proof exit 0, close. `python3 ~/boileroom-demo/live/greet.py --shout Ada` then printed `HELLO, ADA!` |
| `boileroom.py` with the demo's ticket source and release | tested | 19 tests pass on macOS with Python 3.9.6 and 3.14.5. The worker, reader and open step are a stand-in program named in a real config file. Git, the ticket folder and the landing are real |
| Each step and gate: a ticket carried to a proof and not carried again once finished, `already-done` and its reader check, a proof green too early, one fix for the check and for the reader, a second red blocks, a build past its time, a worker with no report or no commit | tested | The first eleven of the 19 tests, by name in [`tests/test_pipeline.py`](tests/test_pipeline.py) |
| A usage limit stops the pass and the next pass resumes the ticket; a pass that stops after `open` does not open twice; a conflict at landing blocks after one fix | tested | `test_a_usage_limit_stops_the_pass_and_the_next_pass_resumes_the_ticket`, `test_a_pass_that_stops_after_the_open_step_does_not_open_twice`, `test_a_conflict_at_landing_goes_red_at_the_update_and_blocks_after_one_fix` |
| A red proof after landing is proven by code on a later pass, and blocked with the revert command past the limit; three blocked in a row stop a repository and notify once; a ticket for an unknown repository is not started; a bad config exits 2 | tested | The last five of the 19 tests, by name in the same file |
| `already-done`, `blocked`, `landed-unproven`, a timeout and `limit_pattern` with a real model | not run | No real limit text has been matched. The example config sets no `limit_pattern` |
| Real tickets on a real codebase; minutes per ticket and tickets per subscription on real work | not run | Only the two-ticket demo |
| `already-done`, `blocked`, `landed-unproven`, a timeout and `limit_pattern` with a real model | not run | No real limit text has been matched. The example config sets no `limit_pattern` |
| Landing through GitHub pull requests; the `open` and `notify` steps with real tools | not run | The example row above is not run |
| More than two workers; any worker CLI other than Claude Code; the plain `claude` binary without the wrapper | not run | |
| Linux with real models; running it on a schedule | not run | CI runs the tests on Ubuntu |

[CI](.github/workflows/ci.yml) runs the same tests on macOS with Python 3.9 and 3.13, and on Ubuntu with Python 3.13. It cannot run a worker, which needs a signed-in agent CLI.

## Things that will look like bugs

**A pass prints nothing for minutes.** Result lines print when every ticket in the pass has finished. Watch `status`.

**The proof exits 1 and the receipt says that is right.** The proof run before the check must exit nonzero. That is the red half of red then green. A ticket is blocked when it exits 0 there.

**A ticket is on the ready list and nothing happened.** Its receipt is `done`, `already-done`, `blocked` or `landed-unproven`, and a pass does not carry it again. No command retries a blocked ticket: read the receipt, then decide what to remove. A blocked ticket keeps its worktree and branch on purpose. A closed one loses them.

**`waiting`, with exit code 0.** The claim was refused, or a model reported a usage limit. The next pass takes the ticket again. A usage limit also stops that pass from starting new workers. Exit code 1 with a `waiting` receipt that says `error:` is a fault the pipeline does not know. Other tickets went on.

**`landed-unproven`.** The change is on `{base}` and the proof is red on the live system. Past `unproven_hours` the ticket is blocked, and the reason holds the `git revert` command. Nothing reverts for you.

**`not-started`, "is stopped for this pass".** `blocked_in_a_row` tickets in a row blocked in that repository, and `notify` was called once.

**A check that takes over 600 seconds is red.** `step_seconds` stops it with exit 124. Raise the limit.

**The example `land` changed my checkout.** It is `git merge --ff-only` in `{checkout}`, which moves the branch that checkout has open. Point `checkout` at a folder you do not work in.

## Repository map

| Path | What it is |
|---|---|
| [`boileroom.py`](boileroom.py) | The pipeline: config, commands, receipts, locks, the steps of `Job.carry`, one pass, and the command line |
| [`brief.md`](brief.md) | The worker's prompt |
| [`reader.md`](reader.md) | The reader's prompt |
| [`examples/demo/`](examples/demo) | `setup.sh`, a ticket source made of folders, a release, and the example config |
| [`tests/`](tests) | The 19 tests, and the stand-in program that plays the worker and the reader |
| [`docs/design.md`](docs/design.md) | Why it is built this way, what is design and not built, and what is not proven |
| [`AGENTS.md`](AGENTS.md) | Steps for an agent asked to install, change or run this repository |
| [`CONTRIBUTING.md`](CONTRIBUTING.md), [`SECURITY.md`](SECURITY.md) | Contributing and security |

## Environment

| Variable | Default | What it does |
|---|---|---|
| `BOILEROOM_HOME` | `~/.boileroom` | Receipts, ticket folders with the proofs, worktrees and locks |
| `BOILEROOM_CONFIG` | `~/.boileroom/boileroom.json` | The config file. `--config PATH` overrides it |

Command line, from `boileroom.py --help`: `run`, `check` or `status`, then `--config PATH`, `--ticket ID` (carry only the ready ticket with this id), `--max N` (start at most N tickets in the pass) and `--workers N` (tickets carried at the same time). Exit codes: 0 the pass ran, 1 a ticket hit an error the pipeline does not know, 2 a config the pipeline cannot use, 3 `check` found a fault.

## Current limitations

- Nobody has measured whether it is faster than a person prompting agents ticket by ticket. See [docs/design.md](docs/design.md#not-proven).
- Only a two-ticket demo has run, with Claude Code, on macOS.
- A ticket whose outcome the worker cannot read from outside, or that needs a key the worker does not hold, ends `blocked`.
- The proof is read-only because the prompt and the reader say so. Code does not stop a proof that writes.
- The reader sees the first 60,000 characters of the diff.
- One fix for each gate, and no retry of a blocked ticket.
- The fix at landing runs while the repository's lock is held, so other tickets for that repository wait to land.
- It uses `fcntl` locks: macOS and Linux, not Windows.
- A ticket's text goes to your model provider. See [SECURITY.md](SECURITY.md).
- It starts no pass. Run it from your own scheduler.

## License

[MIT](LICENSE).
