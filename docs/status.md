# Status

**Proven** means it ran for real. **Tested** means automated tests only. **Not run** means neither.

| Part | Status | What ran |
|---|---|---|
| Two tickets in parallel to a live proof | proven | The run in [real-run.md](real-run.md): 29.2 seconds, `--workers 2`, both tickets `done`. The program was a local wrapper that supplies the sign-in token to `claude`, with the same arguments as the example config. This holds for every real run in these docs |
| A landing conflict, fixed once | proven | `T-1`: the update step hit a real rebase conflict, and one resumed worker session (`--session-id`, then `--resume`) fixed it in 10.2 seconds |
| The proof, red before and green after | proven | Both tickets: the proof exited 1 before the release and 0 after it |
| The reader | proven | Both tickets passed it, each in about 2 seconds. After the fix at landing the reader did not read `T-1` again |
| Quick start from a fresh clone in a clean home | proven | 2026-12-04, macOS, in a clean home folder that held only the agent CLI's sign-in. The 19 tests passed, `setup.sh` made the demo and `check` printed 12 lines, all `"ok": true`. The first `run --ticket T-1` ended `blocked` in half a second with `the worker exited 1 at build`: the plain `claude` binary was not signed in there, and the receipt holds its `Not logged in` line. With both folders removed, the demo made again and the worker and reader pointed at the wrapper, `run --ticket T-1` ended `done` in 12.9 seconds: build 10.3 seconds, proof exit 1 before the landing, reader 2.1 seconds with a `pass`, a fast-forward landing, the release, proof exit 0, close. `python3 ~/boileroom-demo/live/greet.py --shout Ada` then printed `HELLO, ADA!` |
| `boileroom.py` with the demo's ticket source and release | tested | 19 tests pass on macOS with Python 3.9.6 and 3.14.5. The worker, reader and open step are a stand-in program named in a real config file. Git, the ticket folder and the landing are real |
| Each step and gate: a ticket carried to a proof and not carried again once finished, `already-done` and its reader check, a proof green too early, one fix for the check and for the reader, a second red blocks, a build past its time, a worker with no report or no commit | tested | The first eleven of the 19 tests, by name in [`tests/test_pipeline.py`](../tests/test_pipeline.py) |
| A usage limit stops the pass and the next pass resumes the ticket; a pass that stops after `open` does not open twice; a conflict at landing blocks after one fix | tested | `test_a_usage_limit_stops_the_pass_and_the_next_pass_resumes_the_ticket`, `test_a_pass_that_stops_after_the_open_step_does_not_open_twice`, `test_a_conflict_at_landing_goes_red_at_the_update_and_blocks_after_one_fix` |
| A red proof after landing is proven by code on a later pass, and blocked with the revert command past the limit; three blocked in a row stop a repository and notify once; a ticket for an unknown repository is not started; a bad config exits 2 | tested | The last five of the 19 tests, by name in the same file |
| `already-done`, `blocked`, `landed-unproven`, a timeout and `limit_pattern` with a real model | not run | No real limit text has been matched. The example config sets no `limit_pattern` |
| Real tickets on a real codebase; minutes per ticket and tickets per subscription on real work | not run | Only the two-ticket demo |
| Landing through GitHub pull requests; the `open` and `notify` steps with real tools | not run | The example row in [config.md](config.md) is not run |
| More than two workers; any worker CLI other than Claude Code; the plain `claude` binary without the wrapper | not run | |
| Linux with real models; running it on a schedule | not run | CI runs the tests on Ubuntu |

[CI](../.github/workflows/ci.yml) runs the same tests on macOS with Python 3.9 and 3.13, and on Ubuntu with Python 3.13. It cannot run a worker, which needs a signed-in agent CLI.
