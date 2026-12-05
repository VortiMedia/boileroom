# Contributing

## Run the tests

```sh
python3 -m unittest discover -s tests
```

The tests use the standard library only and call no model. The worker, the reader and the `open` step are a stand-in program named in a real config file, so the pipeline runs it as it runs a model CLI. Git, the ticket folder and the landing are real. The tests use a temporary home through `BOILEROOM_HOME` and never touch `~/.boileroom`. [CI](.github/workflows/ci.yml) runs them on macOS with Python 3.9 and 3.13, and on Ubuntu with Python 3.13.

## Report a bug

Use the [bug report template](.github/ISSUE_TEMPLATE/bug_report.md). A good report has:

- The command you ran, with the options.
- The JSON lines it printed, or the error and the exit code.
- The `events` of the step that went wrong, from the receipt: the step, its exit code and the end of its output.
- The config, with private text removed.
- What you expected instead, and why.

Remove private text first: names, paths, hosts, emails, tokens and client details. A receipt holds the ticket and the end of each step's output in plain text, so read it before you paste it.

## Propose a change

1. Say which run showed the problem: the command, what boileroom did, and what it should have done.
2. Change the fewest lines that fix it.
3. If a report field, a placeholder, a limit, a state or an exit code changes, change `boileroom.py`, the prompts and the README together, and add a test.
4. Run the tests.

A change to the order of the steps, to the one fix for each gate, or to the landing needs a reason from a real run. See [docs/design.md](docs/design.md). The demo in `examples/demo` is the example the README shows, so keep it working.

To change an example command for another agent CLI, run the demo with it and say which CLI and version you used.

## Status words

Use these words, and only for what ran:

- **proven**: it ran for real.
- **tested**: automated tests only.
- **not run**: neither.

Say in the pull request which one your change has.
