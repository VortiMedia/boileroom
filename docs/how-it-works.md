# How it works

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
