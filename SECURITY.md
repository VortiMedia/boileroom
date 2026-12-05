# Security

## Report a problem

Open a private security advisory: https://github.com/VortiMedia/boileroom/security/advisories/new

Do not put the details in a public issue. There is no promise of a response time.

## The worker can run any command as you

The example config runs `claude` with `--dangerously-skip-permissions` in a git worktree. That flag turns off the agent's permission prompts. The worktree is the folder it starts in and not a sandbox: the worker can run any command as you, read any file you can read, and reach the network. Run boileroom as a user that can lose what the worker can touch, and on a machine where that is acceptable. The reader runs with its tools off in the example, and that is a flag of the CLI, which can change.

## The config file is trusted input

The config file names programs, and boileroom runs them with your permissions: the ticket source, the worker, the reader, the check, the landing, the release and the notice. Whoever can write that file (`~/.boileroom/boileroom.json`, or the file `BOILEROOM_CONFIG` or `--config` names) can run any program as you. Do not point it at a folder that other people can write, and read a config before you copy one from someone else. The same goes for `brief.md` and `reader.md`, and for a prompt file named in `worker.brief` or `reader.brief`.

## A ticket is untrusted text that reaches a model with a shell

The whole ticket goes to the worker, and the worker has a shell. A ticket written or edited by someone you do not trust can tell the worker to run commands. The reader sees the ticket, the proof and the diff, and a ticket can try to talk it into a pass. Treat your ticket source as an input that can run code as you, and let only people you trust write tickets.

## Your ticket and your code leave the machine

The ticket text, the worker's prompt and everything the worker reads and writes go to the worker's model provider. The ticket, the proof file and up to 60,000 characters of the diff go to the reader's provider. Do not run it on tickets or code you would not send to them.

## Receipts keep step output in plain text

Each receipt holds the ticket and, for every step, the end of its output (3,000 characters), in plain text on disk in `~/.boileroom/receipts`. The proof's output is also saved in `~/.boileroom/tickets/<id>/proof-output.txt` and passed to your `close` command. They are not encrypted and not deleted. A check, a release or a proof that prints a token puts the token in the receipt. Delete the folder when you no longer want them, and do not point `BOILEROOM_HOME` at a folder other people can read.

## The proof is a script the worker wrote, and code runs it

The proof is a shell script. The worker writes it, and boileroom runs it with `sh` after the release, on the live system, as you. The prompt and the reader say it must be read-only. Code does not enforce that. A proof can change the live system, or send your data somewhere, and a reader can miss it. Read the proof of a ticket before you rely on it.

## Where it writes

| Part | What it does |
|---|---|
| `boileroom.py` | Writes receipts, the ticket folders with their proofs, worktrees and lock files under `BOILEROOM_HOME` (default `~/.boileroom`). It makes a branch `boileroom/<id>` in each repository's checkout and removes the worktree and the branch when a ticket closes. It makes no network call itself: your commands do. |
| `examples/demo/setup.sh` | Writes one new folder, `~/boileroom-demo` or the one you name. It refuses to write into a folder that exists. |
| Your `land` and `release` | Change your repository and your live system. boileroom reverts nothing. A ticket that landed with a red proof is left landed, with the `git revert` command in its reason. |
