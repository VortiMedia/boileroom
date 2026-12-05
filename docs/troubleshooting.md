# Things that will look like bugs

**A pass prints nothing for minutes.** Result lines print when every ticket in the pass has finished. Watch `status`.

**The proof exits 1 and the receipt says that is right.** The proof run before the check must exit nonzero. That is the red half of red then green. A ticket is blocked when it exits 0 there.

**A ticket is on the ready list and nothing happened.** Its receipt is `done`, `already-done`, `blocked` or `landed-unproven`, and a pass does not carry it again. No command retries a blocked ticket: read the receipt, then decide what to remove. A blocked ticket keeps its worktree and branch on purpose. A closed one loses them.

**`waiting`, with exit code 0.** The claim was refused, or a model reported a usage limit. The next pass takes the ticket again. A usage limit also stops that pass from starting new workers. Exit code 1 with a `waiting` receipt that says `error:` is a fault the pipeline does not know. Other tickets went on.

**`landed-unproven`.** The change is on `{base}` and the proof is red on the live system. Past `unproven_hours` the ticket is blocked, and the reason holds the `git revert` command. Nothing reverts for you.

**`not-started`, "is stopped for this pass".** `blocked_in_a_row` tickets in a row blocked in that repository, and `notify` was called once.

**A check that takes over 600 seconds is red.** `step_seconds` stops it with exit 124. Raise the limit.

**The example `land` changed my checkout.** It is `git merge --ff-only` in `{checkout}`, which moves the branch that checkout has open. Point `checkout` at a folder you do not work in.
