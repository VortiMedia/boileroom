# AGENTS.md

boileroom is one Python script, `boileroom.py`, and two prompts, `brief.md` and `reader.md`. It carries a ticket from a ready list to a proof on the live system. The two-ticket demo ran for real with Claude Code on macOS. Real tickets have not run.

Pick one branch:

- **The user wants this installed or tried:** go to [Install](#install).
- **The user wants this repo changed:** go to [Change the repo](#change-the-repo).
- **The user wants it pointed at their own tickets:** read [The config file](README.md#the-config-file), write the config with the user, and run `check` before anything else.

## Install

Run [Quick start](README.md#quick-start) in order, with these gates:

| Step | Gate |
|---|---|
| Clone | Put the repo at `~/boileroom`. The commands in the README use that path. |
| `setup.sh` prints `REFUSED` | The demo folder exists. Show the user. Do not delete it. Ask for another folder or a yes to remove it. |
| Agent CLI | Do not sign in for the user. The example config needs `claude` signed in. |
| `check` | Run it before `run`. Exit 3 means a program is not on the path, the base branch is missing, or the ticket source printed no list. Fix the config. |
| `run` | The example worker runs `claude` with `--dangerously-skip-permissions`, so it can run any command as the user, and the ticket text goes to the model provider. Read [SECURITY.md](SECURITY.md) to the user and ask for a yes first. |
| Your own tickets | Do not point a config at a real ticket source or a real repository on your own. Ask the user, and start with one ticket and `--max 1`. |
| Starting over | Remove the demo folder and `~/.boileroom`. A receipt that says `done` makes a pass skip the ticket. |

Install is done when all of these hold:

- `python3 -m unittest discover -s ~/boileroom/tests` passes.
- `setup.sh` printed `made`, `config`, `live` and `tickets`.
- `check` exited 0.
- The user knows that state is in `~/.boileroom`, and that a blocked ticket keeps its worktree and branch.

Report what ran and what did not. A run with the demo is the only run that has been proven.

## Change the repo

- Run `python3 -m unittest discover -s tests` before each push. A change that breaks a test is not done.
- The report line (`state`, `files`, `reason`), the verdict line (`verdict`, `reason`), the placeholders, the limits, the states and the exit codes are named in `boileroom.py`, `brief.md`, `reader.md` and the README. Change them together, and add a test.
- The order of the steps is `Job.carry`. The flowchart in the README follows it. Change both.
- Standard library only. Python 3.9 must keep working.
- The tests call no model. The worker, the reader and `open` are the stand-in program `tests/standin.py`, named in a real config file. Do not call a model CLI from a test.
- No private names, home paths, hostnames or emails in any file. Write `~` for a home folder.
- Commit with a GitHub noreply email.
- Status words are *proven* (it ran for real), *tested* (automated tests only) and *not run*. Use the word that matches what ran. A test that fakes the model proves only the test.
- A change to the README's commands or output needs a run of those commands. Copy real output.
