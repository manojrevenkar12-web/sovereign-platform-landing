"""Fail unless the preflight's blocker codes are exactly the expected ones.

    python scripts/ci/assert_findings.py findings.json code1,code2,...
"""
import json
import sys

found = {f["code"] for f in json.load(open(sys.argv[1]))["findings"] if f["severity"] == "blocker"}
want = {c for c in sys.argv[2].split(",") if c}
print("found:", sorted(found))
if found != want:
    print("expected:", sorted(want), "missing:", sorted(want - found), "unexpected:", sorted(found - want))
    sys.exit(1)
print("preflight found exactly the expected blockers")
