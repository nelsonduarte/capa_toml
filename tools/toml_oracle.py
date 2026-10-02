#!/usr/bin/env python3
"""Oracle for the capa_toml test suite.

This is a DEBUG ANCHOR, not Capa code: the toolchain never loads it,
and `.gitattributes` marks `tools/` `export-ignore` so it stays out
of the release tarball. It exists only to GENERATE the expected
parse results the Capa tests assert against, using Python's standard
library `tomllib` (the reference the library is written against).

Run it to see, for a given TOML document, exactly what `tomllib`
produces so the Capa assertions can be transcribed field by field:

    python tools/toml_oracle.py            # dumps the fixture below
    python tools/toml_oracle.py FILE.toml  # dumps a file instead

`tomllib` decodes datetimes into `datetime` objects; capa_toml
instead surfaces the RAW token string, so the datetime lines in the
dump are annotated with the raw token for cross-checking.
"""

from __future__ import annotations

import datetime
import sys

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11
    print("tomllib requires Python 3.11+", file=sys.stderr)
    raise SystemExit(2)


# The realistic fixture the Capa suite parses. Kept byte-identical to
# the string embedded in tests/test_toml.capa (a capa.toml-style
# document exercising tables, dotted keys, arrays, inline tables,
# array-of-tables, every string form, ints, floats, and bools).
FIXTURE = """\
# a realistic capa.toml-style document
title = "capa_toml demo"
enabled = true
ratio = 0.75
threshold = -12
big = 1_000_000
hexmask = 0xdead_beef
octperm = 0o755
binflags = 0b1010
temperature = 6.626e-34
neg = -0.0
literal = 'C:\\Users\\noone'
emoji = "party \\U0001F389 \\u00e9"
multiline = \"\"\"
first
second\\
  joined\"\"\"
when = 1979-05-27T07:32:00Z
localdt = 1979-05-27 07:32:00
localdate = 1979-05-27
localtime = 07:32:00
mixed = [1, "two", true, [3, 4]]
ports = [8000, 8001, 8002]

[owner]
name = "Nelson"
member.since = 2026

[servers.alpha]
ip = "10.0.0.1"
roles = ["web", "db"]

[servers.beta]
ip = "10.0.0.2"

[database]
conn = { host = "localhost", port = 5432, opts.ssl = true }

[[products]]
name = "Hammer"
sku = 738594937

[[products]]
name = "Nail"
sku = 284758393
color = "gray"
"""


def render(value, indent=0):
    pad = "  " * indent
    if isinstance(value, dict):
        for k, v in value.items():
            if isinstance(v, (dict, list)):
                print(f"{pad}{k}:")
                render(v, indent + 1)
            else:
                print(f"{pad}{k} = {fmt(v)}")
    elif isinstance(value, list):
        for i, v in enumerate(value):
            if isinstance(v, (dict, list)):
                print(f"{pad}[{i}]:")
                render(v, indent + 1)
            else:
                print(f"{pad}[{i}] = {fmt(v)}")


def fmt(v):
    if isinstance(v, bool):
        return f"bool {str(v).lower()}"
    if isinstance(v, int):
        return f"int {v}"
    if isinstance(v, float):
        return f"float {v!r}"
    if isinstance(v, str):
        return f"str {v!r} (bytes={len(v.encode('utf-8'))})"
    if isinstance(v, (datetime.datetime, datetime.date, datetime.time)):
        return f"datetime {v!r} (capa surfaces the RAW token)"
    return repr(v)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    if len(sys.argv) > 1:
        with open(sys.argv[1], "rb") as fh:
            data = tomllib.load(fh)
    else:
        data = tomllib.loads(FIXTURE)
    render(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
