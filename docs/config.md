# The config file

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
