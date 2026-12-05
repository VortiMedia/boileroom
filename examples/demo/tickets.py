#!/usr/bin/env python3
"""A ticket source made of folders: ready/, claimed/, done/ and blocked/, one JSON file a ticket.

    tickets.py ready DIR                      print the ready tickets as one JSON list, by file name
    tickets.py claim DIR ID                   move a ticket from ready/ to claimed/
    tickets.py close DIR ID PROOF_OUTPUT_FILE move it to done/ with the proof output in it
    tickets.py block DIR ID REASON            move it to blocked/ with the reason in it

It stands where your own tracker goes. Boileroom only needs these four commands.
"""
import json
import sys
from pathlib import Path


def move(root, ticket_id, origins, target, **added):
    for origin in origins:
        path = root / origin / f"{ticket_id}.json"
        if path.is_file():
            ticket = dict(json.loads(path.read_text(encoding="utf-8")), **added)
            (root / target).mkdir(exist_ok=True)
            (root / target / path.name).write_text(json.dumps(ticket, indent=1) + "\n", encoding="utf-8")
            path.unlink()
            return 0
    print(f"no ticket {ticket_id} in {' or '.join(origins)}", file=sys.stderr)
    return 1


def main(action, folder, *rest):
    root = Path(folder)
    if action == "ready":
        print(json.dumps([json.loads(path.read_text(encoding="utf-8")) for path in sorted((root / "ready").glob("*.json"))]))
        return 0
    if action == "claim":
        return move(root, rest[0], ["ready"], "claimed")
    if action == "close":
        return move(root, rest[0], ["claimed"], "done", proof=Path(rest[1]).read_text(encoding="utf-8"))
    if action == "block":
        return move(root, rest[0], ["claimed", "ready"], "blocked", reason=rest[1])
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]) if len(sys.argv) > 2 else main("help", "."))
