#!/usr/bin/env bash
# Make the demo: a small git repository, a live folder that a release copies into,
# two ready tickets in a folder, and a config file that ties them together.
#
# Usage: examples/demo/setup.sh [FOLDER]     (default ~/boileroom-demo)
#
# It refuses to write into a folder that exists.
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
demo="${1:-$HOME/boileroom-demo}"
if [ -e "$demo" ]; then
  echo "REFUSED  $demo exists. Remove it, or name another folder." >&2
  exit 1
fi

mkdir -p "$demo/app" "$demo/tickets/ready"
cp "$here/tickets.py" "$here/release.sh" "$here/boileroom.json" "$demo/"

cat > "$demo/app/greet.py" <<'PY'
"""Print a greeting."""
import sys


def greeting(name):
    return f"Hello, {name}!"


if __name__ == "__main__":
    print(greeting(sys.argv[1] if len(sys.argv) > 1 else "world"))
PY
cat > "$demo/app/test_greet.py" <<'PY'
import unittest

from greet import greeting


class GreetingTest(unittest.TestCase):
    def test_greets_by_name(self):
        self.assertEqual(greeting("Ada"), "Hello, Ada!")


if __name__ == "__main__":
    unittest.main()
PY
printf '#!/bin/sh\n# The whole check for this repository.\nexec python3 -m unittest discover -s . -q\n' > "$demo/app/check.sh"
printf '__pycache__/\n' > "$demo/app/.gitignore"

cat > "$demo/tickets/ready/T-1.json" <<'JSON'
{
 "id": "T-1",
 "repository": "app",
 "title": "greet.py takes --shout and prints the greeting in capitals",
 "body": "`python3 greet.py --shout Ada` prints `HELLO, ADA!`. Without `--shout` the output stays as it is."
}
JSON
cat > "$demo/tickets/ready/T-2.json" <<'JSON'
{
 "id": "T-2",
 "repository": "app",
 "title": "greet.py with no name greets `there`",
 "body": "`python3 greet.py` with no argument prints `Hello, there!` where it prints `Hello, world!` today."
}
JSON

git -C "$demo/app" init -q -b main
git -C "$demo/app" config user.name "boileroom demo"
git -C "$demo/app" config user.email "demo@example.invalid"
git -C "$demo/app" add .
git -C "$demo/app" commit -q -m "A greeting"
sh "$demo/release.sh"

echo "made     $demo"
echo "config   $demo/boileroom.json"
echo "live     $demo/live (released from $demo/app, branch main)"
echo "tickets  $(ls "$demo/tickets/ready" | tr '\n' ' ')"
