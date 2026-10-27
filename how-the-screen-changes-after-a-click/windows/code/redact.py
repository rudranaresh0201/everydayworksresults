"""Privacy step before data leaves the machine (Windows runs were in the main account).

    python -I redact.py SALTFILE DIR [DIR ...]

File Explorer's tree holds the user's pinned/recent folder names, Settings' tree
the account's name and e-mail. For every poll.jsonl.gz and events.jsonl under
each DIR, every name, value and fingerprint string is replaced by
"h:" + the first 12 hex digits of sha256(salt + text). The salt is random, kept
in SALTFILE on this machine only, so the hashes cannot be reversed by guessing;
equal strings still hash equal, so the diff analysis gives the same numbers.
Roles, states, actions, bounds, counts and timestamps are kept.
"""
import gzip
import hashlib
import json
import os
import secrets
import sys

saltfile = sys.argv[1]
if not os.path.exists(saltfile):
    with open(saltfile, "w") as f:
        f.write(secrets.token_hex(32))
SALT = open(saltfile).read().strip()


def h(s):
    if s is None or s == "":
        return s
    return "h:" + hashlib.sha256((SALT + str(s)).encode()).hexdigest()[:12]


for d in sys.argv[2:]:
    for root, _, files in os.walk(d):
        for fn in files:
            p = os.path.join(root, fn)
            if fn == "poll.jsonl.gz":
                out = []
                for line in gzip.open(p, "rt", encoding="utf-8"):
                    j = json.loads(line)
                    for n in j["nodes"]:  # [fp, name, value, states, actions, bounds, role, handle]
                        n[0], n[1], n[2] = h(n[0]), h(n[1]), h(n[2])
                    out.append(json.dumps(j))
                with gzip.open(p, "wt", encoding="utf-8") as f:
                    f.write("\n".join(out) + "\n")
            elif fn == "events.jsonl":
                out = []
                for line in open(p, encoding="utf-8"):
                    j = json.loads(line)
                    for k in ("name", "new"):
                        if k in j:
                            j[k] = h(j[k])
                    out.append(json.dumps(j))
                with open(p, "w", encoding="utf-8") as f:
                    f.write("\n".join(out) + "\n")
            else:
                continue
            print("redacted", p)
