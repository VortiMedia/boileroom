# Design

Why boileroom is built the way it is. The steps are in [`boileroom.py`](../boileroom.py) (`Job.carry` is their order), and the commands and the real run are in the [README](../README.md). Terms (ticket, worker, reader, proof, receipt, pass) are defined there.

## The problem

A person who prompts agents one ticket at a time is the slow part of the work. Taking the person out has a cost: nobody is left to ask whether the thing works. An agent says "fixed", a change merges, and a count of merged changes stands for a count of things that work. That is a different number.

boileroom keeps the person out and puts something else in their place: a command that reads the live system and exits 0 only when the ticket's outcome is true there. Code runs that command. The ticket closes on its exit code, and on nothing else.

## Where it starts

It starts from a written blueprint for an "overnight ticket factory": a fixed pipeline, one small agent with a shell for each ticket, workers that never talk to each other, a fresh worktree for each ticket, one headless call behind one function, and no agent graph inside the worker. We checked it against our own failed agent runs.

**Kept, all of it.** A fixed pipeline, because a model that chooses its next step can choose wrongly, and code cannot. One agent with a shell for each ticket, because it is the smallest thing that can build. Workers that never talk, because what one says should not decide what another does. A fresh worktree, because tickets must not trip over each other's files. One call behind one function, because a model CLI is the part that changes. No graph inside the worker, because the pipeline is the graph.

**Changed, with the reason.** One thing is new: a fix after a red gate resumes the same worker session with the real output, because that session already holds the context. There is one fix for each gate (check, reader, land).

| The blueprint | boileroom | Why |
|---|---|---|
| Ends at merge | Ends at a proof on the live system, after the release | A count of merged fixes overstated what worked. Fixes were merged that were never proven, and one broke production |
| Rejects a ticket with no acceptance command | The worker writes the proof command first and must see it fail | Real tickets state acceptance in prose, so that rule runs zero tickets |
| A hosted merge queue is the only path to the main branch | Code lands one change at a time for each repository: update the branch, run the whole check on that exact commit, run `land`, under a lock | Many private repositories cannot have a merge queue: plan limits, and checks that run on your own machines |
| SQLite state | One JSON receipt for each ticket, and the ticket source | The branch `boileroom/<id>` and the receipt are enough to resume |
| A token budget for each ticket | Wall-clock limits (`LIMITS` in the code) | boileroom cannot read a token count from a CLI it knows nothing about. A clock needs nothing from the CLI |
| A dependency graph from declared paths | Take the list in the order the ticket source gives it. Conflicts are caught at landing | Ordering and dependencies are the ticket source's job. A conflict at the update is a gate like any other, and the run in the README fixed a real one |
| Fault-injection tests | The same cases run through the real pipeline with a stand-in model, and a real run | The tests then cover the code that runs, not a copy of it |

## Why a proof, and why the worker writes it first

A ticket is usually written as a sentence: "greet.py takes --shout". A sentence cannot be run. The proof turns it into a command, and writing it first forces two things. The worker must say what "done" looks like before it has a change to defend. And it must see the command fail, which shows that the command can fail.

Code then checks the same two things without trusting the worker. After the build, the proof runs once before the release, and it must exit nonzero. After the release it runs again, and it must exit 0. The reader is told to block a proof that would pass with the outcome missing, that reads the worktree where it should read the live system, or that changes anything.

The cost is that a worker must be able to write a runnable proof. A ticket whose outcome cannot be read from outside, or that needs a key the worker does not hold, ends `blocked` with the one missing thing. See [Not proven](#not-proven).

## Why the rules in `brief.md` exist

Each rule in the worker's prompt is a lesson from a failed agent run, without the run:

- **A fix reported with no commit on any branch.** The worker said it had fixed something, and nothing existed. So: report only what `git log` and the proof output show, and code refuses a build report that git does not back.
- **A proof that was already green before the fix.** It proved nothing, and the ticket was closed on it. So: proof first, and green before the build means `already-done`, which the reader must agree with.
- **Tests against a fake provider that passed while the live run found defects.** So: the proof reads the live system, never the worktree, a test double or a made-up response.
- **A command chain that merged after a failed test run.** The chain went on past the failure. So: run the check alone and read its exit code.
- **A worker that ran part of the suite.** The part was green and the whole was not. So: run all of the check, never a piece of it.
- **A worker that built a new thing where the ticket named an existing one.** So: build what the ticket's words name, and put anything else in `reason` as one line. The reader blocks a diff that does something other than the ticket's words.
- **A change that deleted files that could not be restored.** So: a delete of data, or of files outside the worktree, is reported `blocked` with the exact command, and never run.
- **Replies that ended by asking permission when nobody was there to answer.** The run stopped. So: nobody answers. Decide from the ticket and the files, or report `blocked`.
- **A proof that needed a key the worker did not hold, merged anyway.** So: no runnable proof, no build.

These are lessons, not measurements. Nothing here says how often each one would happen again.

## Why code lands, and why one fix

The landing is the step with the most to lose: it changes the branch everyone else builds from. It runs under a lock for each repository, so two tickets never land at once, and the check runs on the exact commit that lands, after the update, so a change that was green alone is checked against what landed before it.

A red gate gets one fix and no more. A worker that cannot fix a gate with the real output in front of it, in the session that wrote the change, is unlikely to fix it on a third try, and each try costs time and a subscription's limit. A second red blocks the ticket, and a person reads the receipt.

After a fix at landing the reader does not read the diff again. Only the check runs again. This is a gap, and the README says so. A fix at landing can change the diff, and the check is the only thing that looks at it again. We have not measured whether that matters.

## Why a step is a command

The ticket source, the worker, the reader, the check, the landing and the release are each a program with arguments, as a seat is in [council](https://github.com/VortiMedia/council). Three reasons:

- It uses the sign-ins you already have. No key in a file this repository reads.
- Nothing to install. There is no SDK, and the script stays on the Python standard library.
- Anything fits. A tracker is four small commands over its CLI. A deploy is any script. Landing through pull requests is a `land` that calls `gh`, not a feature of the pipeline.

The cost is that the example commands follow one CLI's flags as they were on 2026-12-04, and a CLI can rename a flag. `check` exists to find a program that is not on your path. It cannot find a flag that has changed.

A command is started with no shell. A placeholder such as `{title}` becomes one argument and is never parsed, unless your own command is `sh -c`.

## Why JSON for the config

The script runs on Python 3.9 with the standard library only. The standard library has `json` on every version. It has a TOML reader (`tomllib`) only from 3.11, and no YAML reader. JSON has no comments, which is the price.

## Why wall-clock limits

The blueprint's token budget needs a CLI that reports tokens. A clock needs nothing. The defaults are in `LIMITS`: a build may run 1800 seconds, a fix, a reader call and every other step 600, and a landed ticket whose proof stays red is blocked after 24 hours. They have not been tuned on real tickets. Change them when a real ticket tells you to.

## Design, not built

None of this exists in the code. It is what we would build next, and it is here so nobody reads the README and assumes it runs.

- **A pass on a schedule.** Use your own scheduler. A pass is one command, and two passes never carry the same ticket: each ticket takes a lock, and a pass that finds it held skips the ticket.
- **Closing a ticket in code with no worker when a monitored job has recovered.** Some tickets are "this job failed". When the job runs green again, code could read that and close the ticket with the green run as its proof.
- **A small decision model for narrow questions.** A fast, cheap model that answers yes or no, or picks one of a few, from gathered facts: the class of a blocked reason, whether a blocked ticket is still blocked. In our measurement it was fast and cheap, and it agreed with a careful reader on only a third of tickets when it was handed raw ticket text and vague classes. So it should get narrow questions with the evidence in the state, and it should act only after it matches a reader on a first sample.
- **Pinning each worker to one subscription for the life of its ticket.** A resume would then go to the account that began the session.
- **A memory-based admission gate before each worker starts.** Several workers on one machine can run it out of memory. A worker should wait for free memory before it starts.
- **The reader at the same time as hosted pull-request checks.** Today the reader runs, then the landing runs. With pull requests, the hosted checks could run while the reader reads.
- **A morning notice.** One message that says what closed, what blocked and why, from the receipts.

## Not proven

- **Nobody has measured that this is faster than a person prompting agents ticket by ticket.** That is the goal. Two demo tickets in 29.2 seconds say that the machinery works. They say nothing about the time on a real codebase.
- **That a worker can write a runnable proof for most real tickets.** The demo tickets are two lines of a small program. A ticket about a screen, a payment or a slow query may have no proof that a shell script can run, and the worker will report `blocked`. How many tickets that is, is not known.
- **Real tickets on a real codebase.** Only the two-ticket demo has run.
- **That a wrong proof is caught.** The reader reads the proof as text. A proof that passes for the wrong reason, on a live system the reader cannot see, can get through, and the ticket closes on it.
- **Any worker CLI other than Claude Code.** The session flags are one CLI's.
- **A usage limit with a real model.** `limit_pattern` has been tested with a stand-in. No real limit text has been matched, and the example config sets none.
- **More than two workers at the same time.**
- **Landing through pull requests.** The example row is not run.
- **Minutes per ticket, and tickets per subscription, on real work.**

Until someone measures these, read a closed ticket as "the worker's proof passed on the live system", and read the proof before you rely on it.
