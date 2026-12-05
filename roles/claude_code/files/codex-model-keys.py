#!/usr/bin/env python3
"""Set the top-level model keys of a Codex config.toml and keep everything else.

Usage: codex-model-keys.py PATH MODEL EFFORT [--check]

Prints "changed" or "ok". Exits non-zero, writing nothing, if the file is not valid
TOML or if the result would differ from it in anything but the three managed keys.
"""
import os
import re
import sys
import tempfile
import tomllib

MANAGED = ("model", "model_reasoning_effort", "review_model")
HEADER = "# Set by Ansible (roles/claude_code)"
KEY = re.compile(r"""^\s*(?:"([\w-]+)"|'([\w-]+)'|([\w-]+))\s*=""")
TABLE = re.compile(r"^\s*\[")


def strip_managed(text):
    """Drop the header and managed keys above the first table; keep every other line."""
    out, in_root, in_multi = [], True, None
    for line in text.splitlines():
        if in_multi:
            out.append(line)
            if line.count(in_multi) % 2:
                in_multi = None
            continue
        if in_root and TABLE.match(line):
            in_root = False
        if in_root:
            m = KEY.match(line)
            if line.strip() == HEADER or (m and next(g for g in m.groups() if g) in MANAGED):
                continue
        for q in ('"""', "'''"):
            if line.count(q) % 2:
                in_multi = q
                break
        out.append(line)
    return "\n".join(out).strip("\n")


def main():
    path, model, effort = sys.argv[1:4]
    check = "--check" in sys.argv[4:]
    try:
        with open(path, encoding="utf-8") as f:
            old = f.read()
    except FileNotFoundError:
        old = ""
    try:
        before = tomllib.loads(old)
    except tomllib.TOMLDecodeError as e:
        sys.exit(f"{path}: not valid TOML ({e}); fix it by hand")
    want = {"model": model, "model_reasoning_effort": effort, "review_model": model}

    body = strip_managed(old)
    new = HEADER + "\n" + "".join(f'{k} = "{v}"\n' for k, v in want.items())
    if body:
        new += ("\n" if TABLE.match(body) else "") + body + "\n"

    try:
        after = tomllib.loads(new)
    except tomllib.TOMLDecodeError:
        after = None
    if after != {**before, **want}:
        sys.exit(f"{path}: rewriting the model keys would change other settings; edit it by hand")
    if new == old:
        print("ok")
        return
    print("changed")
    if check:
        return
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(new)
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


if __name__ == "__main__":
    main()
