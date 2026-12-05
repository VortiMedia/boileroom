# A real run

On 2026-12-04, on macOS, from the demo that `setup.sh` makes, both tickets in one pass with `--workers 2`. The worker and the reader were both `claude-sonnet-5-5`. In every real run in these docs the program was a local wrapper that supplies the sign-in token to `claude`, with the same arguments as the example config. The demo folder was a scratch folder, shown here at the default path. The whole pass took 29.2 seconds and printed:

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
