<p align="center">
  <img src="docs/boileroom-mark.svg" alt="boileroom: every ticket ends at a proof" width="900">
</p>

<p align="center"><strong>Carry a ticket from a ready list to a proof on the live system with no person prompting, and close it only when the proof passes.</strong></p>

<p align="center">
  <a href="https://github.com/VortiMedia/boileroom/actions/workflows/ci.yml"><img alt="CI status" src="https://github.com/VortiMedia/boileroom/actions/workflows/ci.yml/badge.svg"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-242321"></a>
  <a href="docs/status.md"><img alt="Status: two demo tickets proven on macOS, real tickets not run" src="https://img.shields.io/badge/status-two%20demo%20tickets%20proven%20on%20macOS%2C%20real%20tickets%20not%20run-D85A2A"></a>
</p>

boileroom is one Python script and two prompts. Code runs every step. A model is called at two places only: the worker that builds, and the reader that reviews.

A **ticket** is one unit of work from your ticket source: an id, a repository, a title and any text you want the worker to see. The **worker** is an agent CLI that builds the change in a fresh git worktree. The **reader** is a second model call, with no tools, that reads the ticket, the proof and the diff and says pass or block. The **proof** is a shell script the worker writes first and must see fail. After the release, code runs it on the live system, and the ticket closes only when it exits 0. A **receipt** is the JSON file saved for each ticket, with every step, its exit code, its time and the end of its output. A **pass** is one run of `boileroom.py run` over the ready list.

Every step that touches your own tools is a command in one JSON config file: the ticket source, the worker, the reader, and for each repository the check, the landing, the release and a sentence that says what the live system is.

## Why boileroom

A person who prompts an agent ticket by ticket is the slow part. A loop that runs by itself has the opposite problem: it reports "fixed" because the agent said so, or because a change merged. Neither is the same as the thing working where people use it.

boileroom ends somewhere else: at a proof that exits 0 on the live system, after the release. The worker writes that proof first and must see it fail. Code, not an agent, decides what runs next. A red gate gets one fix, in the same worker session, and a second red blocks the ticket. Code lands one change at a time for each repository, under a lock, on the exact commit that was checked. The only state is one JSON receipt for each ticket, and the ticket source.

The reasons for each choice, and what is not proven, are in [docs/design.md](docs/design.md).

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

## Repository map

| Path | What it is |
|---|---|
| [`boileroom.py`](boileroom.py) | The pipeline: config, commands, receipts, locks, the steps of `Job.carry`, one pass, and the command line |
| [`brief.md`](brief.md) | The worker's prompt |
| [`reader.md`](reader.md) | The reader's prompt |
| [`examples/demo/`](examples/demo) | `setup.sh`, a ticket source made of folders, a release, and the example config |
| [`tests/`](tests) | The 19 tests, and the stand-in program that plays the worker and the reader |
| [`docs/how-it-works.md`](docs/how-it-works.md) | The steps, the proof, the gates, the landing and the states |
| [`docs/real-run.md`](docs/real-run.md) | One real pass over the two demo tickets, with its output |
| [`docs/config.md`](docs/config.md) | Every field, limit and placeholder of the config file |
| [`docs/status.md`](docs/status.md) | What is proven, tested and not run |
| [`docs/troubleshooting.md`](docs/troubleshooting.md) | Results that look like bugs and are not |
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
