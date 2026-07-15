# capa_toml

A pure-Capa **TOML v1.0.0 configuration parser** (read-only). `parse`
is a single pure function from a `String` to a `TomlValue` tree, with
zero capabilities: nothing here can touch the filesystem, the network,
the clock, the environment, or randomness, and there is no `unsafe`.
`capa --manifest` proves it (see [Audit claim](#audit-claim)). Parsing
is byte-identical on the Python and Wasm backends.

The library is written **oracle-first against Python's standard-library
`tomllib`**: every expected value in the test suite is what `tomllib`
produces for the identical document, asserted field by field on both
backends.

## Status

v0.1.0 (seed library). Read-only: this release parses TOML; it does
not serialize.

## Quick start

```capa
import capa_toml.toml
import capa_toml.value

fun main(stdio: Stdio)
    match parse("port = 8080\n[db]\nhost = \"localhost\"")
        Err(e) -> stdio.eprintln("bad config: ${error_string(e)}")
        Ok(root) ->
            match root.get("port")
                Some(v) -> match v.as_int()
                    Some(n) -> stdio.println("port = ${n}")
                    None -> stdio.println("port is not an integer")
                None -> stdio.println("(no port)")
            // Dotted-path lookup through nested tables.
            match root.get_path("db.host")
                Some(v) -> stdio.println("host = ${v.as_str().unwrap_or("?")}")
                None -> stdio.println("(no db.host)")
```

The full runnable tour is [`example.capa`](./example.capa):

```bash
capa --run example.capa
capa --wasm --run example.capa   # byte-identical output
```

## Install via capa.toml

```toml
[dependencies.capa_toml]
git = "https://github.com/nelsonduarte/capa_toml"
tag = "v0.1.0"
verify_key = "6C1D222D491FB88031E041A536CFB426101AA24B"
```

`capa install` runs `git verify-tag` against your GPG keyring; import
the publisher's key first (see [`SECURITY.md`](SECURITY.md) for the
fingerprint provenance and `gpg --import` instructions).

## API surface

```capa
// from capa_toml.toml
pub fun parse(text: String) -> Result<TomlValue, TomlError>

// from capa_toml.value
pub type TomlValue =
    TTable(Map<String, TomlValue>)
    TArray(List<TomlValue>)
    TStr(String)
    TInt(Int)
    TFloat(Float)
    TBool(Bool)
    TDatetime(String)     // the RAW source token, never a typed date

pub type TomlError { message: String, line: Int, col: Int }
pub fun error_string(e: TomlError) -> String    // "line:col: message"
```

The variant names carry a `T` prefix for the same reason the built-in
JSON model uses a `J` prefix: a bare `Int` / `Float` / `Bool` variant
would collide with the primitive type names. The **accessors** give
the ergonomic, unprefixed surface, and every one fails cleanly
(returns `Option`, never panics), so you can walk an untrusted
document without an `unwrap` of your own:

```capa
impl TomlValue
    pub fun as_table(self)    -> Option<Map<String, TomlValue>>
    pub fun as_array(self)    -> Option<List<TomlValue>>
    pub fun as_str(self)      -> Option<String>
    pub fun as_int(self)      -> Option<Int>
    pub fun as_float(self)    -> Option<Float>
    pub fun as_bool(self)     -> Option<Bool>
    pub fun as_datetime(self) -> Option<String>   // the raw token
    pub fun get(self, key: String)   -> Option<TomlValue>   // one table key
    pub fun get_path(self, path: String) -> Option<TomlValue>  // dotted path
```

`get_path("servers.alpha.ip")` descends through tables one bare
segment at a time. It splits on `.`, so it cannot address a key that
itself contains a literal dot; step through with `get` for those.

## Scope

TOML is a large specification. This release implements the **core**
of TOML v1.0.0 honestly and defers a few corners with a documented
reason rather than half-implementing them.

### Supported

- **Keys**: bare (`a`), quoted basic (`"a.b"`), quoted literal
  (`'c d'`), and **dotted** (`a.b.c = 1`).
- **Tables** `[a.b]`, **array of tables** `[[a]]` (including nested,
  e.g. `[fruit.physical]` under `[[fruit]]`), and **inline tables**
  `{ x = 1, opts.ssl = true }` (single line, dotted keys allowed, no
  trailing comma, per the spec).
- **Arrays** `[1, 2, 3]`, including nested and **mixed-type** arrays,
  multi-line arrays, and a trailing comma.
- **Strings**: basic `"..."` with the escapes `\b \t \n \f \r \" \\
  \uXXXX \UXXXXXXXX`, literal `'...'`, multi-line basic `"""..."""`
  (with the newline-after-open trim and the line-ending backslash
  trim), and multi-line literal `'''...'''`.
- **Integers**: decimal with `_` separators, plus `0x` / `0o` / `0b`
  bases, and a leading sign on decimals.
- **Floats**: fractional, exponent, signed zero, and `inf` / `nan`
  (with optional sign), with `_` separators.
- **Booleans** and `#` comments.
- **Semantic rules** the `tomllib` oracle enforces: a key defined
  twice is an error, a `[table]` redefined is an error, mixing `[a]`
  and `[[a]]` on the same name is an error, and an inline table or
  inline array is closed (a later header or dotted key cannot reach
  inside it).

### Deferred, on purpose

- **Datetime semantics: shape-only, surfaced raw.** A TOML offset
  date-time, local date-time, local date, or local time is recognised
  by **shape only** and surfaced as the `TDatetime` variant carrying
  its **raw source token** as a `String` (for example
  `"1979-05-27T07:32:00Z"`). It is **not** parsed into a calendar value
  and **not** validated as a real date or time. This keeps the parser a
  pure function with no dependency on a date library; a caller that
  needs typed dates can parse the raw token itself. Because the check
  is shape-only, a **calendar-invalid** token such as `2026-13-45` or
  `25:99:99` is **accepted and returned verbatim** (where `tomllib`
  rejects it), so `as_datetime` can hand back a token that is not a real
  date or time. **Validate the calendar value yourself if it matters.**
  `parse` never fails on a datetime it can shape-match, and
  `as_datetime` is disjoint from `as_str`, so a datetime can never be
  mistaken for a string.
- **Integers outside the signed 64-bit range.** Capa's `Int` is a
  signed 64-bit integer, and the Wasm backend **traps** on i64
  overflow while Python uses arbitrary-precision integers. To keep the
  two backends identical, a TOML integer literal outside `[-2^63,
  2^63)` is **rejected as a `TomlError`** (out of range), fail-closed,
  rather than parsed into a value that would trap. `tomllib` accepts
  such a literal as a Python bignum; `capa_toml` deliberately does
  not. The same overflow guard covers every base: a decimal, `0x`,
  `0o`, or `0b` literal that would exceed the range is caught before it
  can trap. `9223372036854775807` (the i64 maximum) parses; `...808`
  and `0xffffffffffffffff` are rejected, identically on both backends.
- **A few exotic table/dotted-key nesting corners are over-accepted.**
  The four semantic rules above are enforced and match `tomllib` on
  every tested document, including the standard array-of-tables and
  inline cases. A handful of the specification's more exotic
  header-versus-dotted-key reopening interactions are not reproduced
  exactly, and where they differ the difference is always in **one
  direction only**: `capa_toml` **over-accepts**, that is, it accepts a
  small class of documents that strict TOML / `tomllib` reject. It
  never emits a different valid value, never a wrong value, and never
  diverges between the Python and Wasm backends. The concrete known
  case: a table first created **implicitly by a dotted key** and then
  reopened by a later header (for example `[a]`, then `b.c = 1`, then
  `[a.b]`) is **accepted**, whereas strict TOML rejects it as declaring
  the table `a.b` twice. The parsed values are still correct; this is a
  known v0.1.0 conformance limitation (a candidate for a future
  version), not a data-integrity issue.

## Implementation notes

The input is exploded once into a `List<String>` of one-code-point
strings, so all indexing is by code point and identical on both
backends. A hand-written recursive-descent parser walks it: a
`Cursor` for the lexical layer (strings, numbers, datetimes,
booleans) and a `Builder` that assembles the table tree while tracking
just enough state (headers defined, arrays of tables, frozen inline
values) to enforce the semantic rules.

Two details are worth calling out:

- **Unicode escapes without a `chr`.** Capa exposes no code-point-to-
  character builtin in its public surface, so `\uXXXX` and
  `\UXXXXXXXX` are decoded by building a one-character JSON string and
  running it through the built-in `parse_json`, which maps `\u`
  escapes (and surrogate pairs, for astral code points) to the real
  character identically on both backends. `parse_json` needs no
  capability, so the library stays pure.
- **`inf` / `nan` without a parse.** `parse_float` does not accept
  `inf` / `nan`, so the special floats are built by arithmetic
  (`1e308 * 10` for infinity, `inf - inf` for NaN); float overflow
  yields infinity rather than trapping, and both backends agree.

## Verification

The suite was written **oracle-first**: `tools/toml_oracle.py` parses
each fixture with Python's `tomllib` and dumps the exact structure, so
the Capa assertions are transcribed from `tomllib`'s own output. That
script is a **debug anchor, not Capa code**: the toolchain only ever
loads `.capa` modules, and `.gitattributes` marks `tools/`
`export-ignore` so it stays out of the SLSA-attested release tarball.

The Capa suite ([`tests/test_toml.capa`](./tests/test_toml.capa)) then
asserts, on both backends, byte-identically:

- A **realistic capa.toml-style document** (tables, dotted keys,
  mixed and nested arrays, an inline table with a dotted key, an array
  of tables, all four string forms, integers in all four bases,
  floats, booleans) field by field against `tomllib`.
- **Datetimes** surfaced as their raw token in every shape (offset
  date-time, local date-time, local date, local time, and a fractional
  second with offset).
- **Rejections** that `tomllib` also rejects: a duplicate key, a
  duplicate dotted key, a table defined twice, a table-versus-array-of-
  tables conflict (both orders), a bad escape, an unterminated basic
  and literal string, a leading-zero integer, a duplicate inline-table
  key, an inline-table trailing comma, and an inline-table newline.
- The **out-of-i64** proof: `9223372036854775808` and
  `0xffffffffffffffff` both return a clean `TomlError` on Python and
  on Wasm (never a trap), while the i64 maximum parses.

```bash
capa test          # Python backend
capa test --both   # Python + Wasm, byte-identical stdout required
```

Current output of `capa test --both`:

```
capa test: 1 file(s) under .../capa_toml/tests [backend: python+wasm]
test_toml.capa ... ok
1 test(s): 1 passed, 0 failed
```

`capa_test` is declared under `[dev-dependencies]` with the same git +
tag + verify_key shape as any published dependency, pinned to its
`v0.1.0` tag and verified against the publisher key, so `capa install`
runs the full three-layer check (lockfile SHA + GPG tag signature +
SLSA L2 provenance) on it. Dev-dependencies are resolved only when
this repository is the install root, so a consumer of `capa_toml`
never fetches the test library.

## Audit claim

A configuration parser reads untrusted input, so this one proves the
empty claim about itself. `capa --manifest toml.capa` reports, across
every function in `toml`, `scan`, and `value`:

```
declared_capabilities:                []
transitively_reachable_capabilities:  []
has_unsafe:                           false
user_defined_capabilities:            []
```

0 functions with capabilities, 0 crossing `unsafe`, in every module.
The only capability anywhere in this repository is the `Stdio` the
example and the tests use to print. A program that uses `capa_toml`
declares only the authority its own code needs; the parser adds none.

## Honest posture

- **Read-only.** This release parses TOML into a `TomlValue`; it does
  not serialize a `TomlValue` back to TOML. A writer is a separate,
  later piece of work.
- **Core, not the whole spec.** See [Scope](#scope): datetimes are
  surfaced raw and shape-only (not semantically parsed, so a
  calendar-invalid token is returned verbatim), out-of-i64 integers are
  rejected fail-closed, and a few exotic table-nesting corners are
  over-accepted (they let through a small class of documents `tomllib`
  rejects, never a wrong value and never a backend divergence).
  Everything in scope is checked against `tomllib` on both backends.
- **Oracle-tested, not fuzzed.** Correctness is pinned to `tomllib`
  over a realistic document and a rejection suite. It has not been run
  through a differential fuzzer against the full TOML compliance test
  set; that is a reasonable next step.

## License

MIT. See [`LICENSE`](./LICENSE). Release tags are GPG-signed; see
[`SECURITY.md`](./SECURITY.md) for the fingerprint and verification
instructions.
