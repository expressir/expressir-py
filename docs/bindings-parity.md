# Bindings parity — Python against the Ruby core

Reference: [expressir#1010](https://github.com/expressir/expressir/issues/1010)
("Bindings parity: audit and align Python/TypeScript exported surface with
the Ruby core").

Audited at the pins this package ships:

| Tier | Version | Engine |
|---|---|---|
| Ruby (core) | expressir 2.5.39 | ext `expressir_core` over expressir-rs v2.5.24 (`ext/expressir_core/src/lib.rs`) |
| Engine (Rust) | expressir-rs v2.5.32 (`f4ccc03`) | `src/ffi/c_express.rs`, `src/ffi/py_express.rs`, `src/wasm.rs` |
| Python (this package) | expressir 2.5.25 | `expressir._native` (full PyO3 surface + `Session`) with `_ffi` ctypes over the same `expr_*` C ABI as the source-build fallback |
| TypeScript (`expressir-ts`) | @expressir/expressir 2.5.7 | vendored wasm built from the same v2.5.29 commit |

Legend for the export column: **Ruby** = `Expressir::Core` magnus
methods on the ext; **C** = `expr_*` C ABI (expressir-rs
`src/ffi/c_express.rs`); **wasm** = export in the vendored wasm build.
Features implemented in pure Ruby (model layer, not `Expressir::Core`)
are marked *pure Ruby*. `(new)` marks the functions added by the v2.5.24
parity PR; `(v2.5.32)` marks the engine surface this PR exposes.

## Surface at a glance

| Tier | Exposed |
|---|---|
| Ruby `Expressir::Core` | 22 singleton methods + `Set`, `BatchStream`, `IncrementalSession`, `RemarkUnit`, `CheckNote` (plus the pure-Ruby model features) |
| C ABI (`expr_*`) | 40 engine functions: 36 string-in/string-out functions + 4 incremental-session handle functions (`expr_session_new`, `expr_session_apply_edit`, `expr_session_wire`, `expr_session_free`), plus the infrastructure symbols `expr_version`, `expr_last_error`, `expr_string_free` |
| wasm (v2.5.32 `src/wasm.rs`) | 37 exports: the 36 string-in/string-out C ABI functions, with `wire_schema` split out of `parse_schema` (the stateful session is not exported to wasm) |
| PyO3 `_native` (v2.5.32) | 36 C ABI functions + `version` + the `Session` class (the 4 session handle functions) — the complete C ABI |
| Python before this PR | 21 of the 36 string-in/string-out C ABI functions (13 PyO3 + 8 through `_ffi` ctypes); no session |
| **Python after this PR** | **40 of 40 C ABI functions**: 36 functions + `Session` (incremental session), all through the PyO3 native module (the ctypes path binds the same 40 for the source build / pure wheel) |

## Audit table

| Feature | Ruby / C / wasm export | Python exposed | TypeScript exposed | Gap |
|---|---|---|---|---|
| Schema parse — model wire | Ruby `Core.parse_to_model_hash` · C `expr_parse_schema` · wasm `wire_schema` | `parse_schema` | `wireSchema` | None. Note the cross-tier naming: Python `parse_schema` (C ABI name) returns the model wire, while wasm/TS `parse_schema`/`parseSchema` returns the compact inventory |
| Schema parse — compact inventory | wasm `parse_schema` only | — | `parseSchema` | Python lacks the compact view; C ABI has no equivalent export (wasm-only view) → optional Rust export `expr_schema_inventory` |
| Remark attach | Ruby `Core.parse_to_model_attached*` (parse pipeline) · C `expr_attach_remarks` · wasm `attach_remarks` | `attach_remarks` | `attachRemarks` | None |
| Remark scan (`RemarkUnit` rows) | Ruby `Core.scan_remarks(source, annotations)` · C `expr_scan_remarks` · wasm `scan_remarks` | `scan_remarks` (v2.5.32) | — | None (Python/engine); TS export rides the next wasm vendor |
| Format | Ruby `Core.format_model_hash(wire, no_remarks, keep_untagged_remarks)` · C `expr_format(wire, no_remarks)` · wasm `format` | `format` | `format` | `keep_untagged_remarks` flag is Ruby-ext only (absent from the C ABI/wasm) |
| Checker (findings: id/severity/schema/message) | Ruby `Core.check_model_hash` (`CheckNote`) · C `expr_check` · wasm `check` | `check` | `check` | None — the finding JSON carries the same id/severity/schema/message fields |
| Resolve references | Ruby `Core.resolve_model_hash` · C `expr_resolve` · wasm `resolve` | `resolve` (new) | `resolve` (new) | None |
| Typed model objects | Ruby `Core.parse_to_model`, `parse_to_model_attached`, `Set#hydrate_one` | — | — | By design: bindings consume the wire JSON (no node objects) |
| Population structural parse | Ruby `P21::Parser` (pure Ruby) · C `expr_parse_population` · wasm `parse_population` | `parse_population` | `parsePopulation` | None |
| Population validate (entity inventory) | Ruby `P21::Validator` (pure Ruby) · C `expr_validate_population` · wasm `validate_population` | `validate_population` | `validatePopulation` | None |
| Population recovery envelope | Ruby `Core.parse_population_recovering` · C `expr_parse_population_recovering` · wasm `parse_population_recovering` | `parse_population_recovering` | `parsePopulationRecovering` | None |
| Population round trip | Ruby `P21::Writer` (pure Ruby) · C `expr_round_trip_population` · wasm `round_trip_population` | `round_trip_population` (new) | `roundTripPopulation` (new) | None |
| Population tagged-value wire | Ruby `P21::Json` (pure Ruby) · C `expr_population_json` · wasm `population_wire_json` | `population_wire_json` (new) | `populationWireJson` (new) | None |
| Population diff | Ruby `P21::Diff` (pure Ruby) · C `expr_diff_population` · wasm `diff_population` | `diff_population` (new) | `diffPopulation` (new) | None |
| Population typing (ISO 10303-11 9.2.5) | Ruby `P21::Typing` (pure Ruby) · C `expr_type_population` · wasm `type_population` | `type_population` (new) | `typePopulation` (new) | None |
| Population semantic validation (clause 12) | Ruby `P21::Validator` (pure Ruby) · C `expr_validate_population_semantic` · wasm `validate_population_semantic` | `validate_population_semantic` (new) | `validatePopulationSemantic` (new) | None |
| Xref report | Ruby `Core.xref` · C `expr_xref` · wasm `xref` | `xref` | `xref` | None |
| ASCII scan | Ruby `Core.scan_ascii` · C `expr_scan_ascii` · wasm `scan_ascii` | `scan_ascii` (new) | `scanAscii` (new) | None |
| Documentation coverage | Ruby `Core.coverage_model_hash` · C `expr_coverage` · wasm `coverage` | `coverage` (new) | `coverage` (new) | None |
| XSD writer | Ruby `Core.xsd_xml` · C `expr_xsd_xml` · wasm `xsd_xml` | `xsd_xml` (new) | `xsdXml` (new) | None (input is a single schema wire, e.g. `parse_schema(...)["schemas"][0]`) |
| P28 uos writer | Ruby `Core.uos_xml` · C `expr_uos_xml` · wasm `uos_xml` | `uos_xml` (new) | `uosXml` (new) | None (input is a population wire + a single schema wire) |
| P28 uos parser | Ruby `P28::Uos.parse` (pure Ruby) · C `expr_uos_parse` · wasm `uos_parse` | `uos_parse` (v2.5.32) | — | None (Python/engine); TS export rides the next wasm vendor |
| P28 iso_10303_28 document parser | Ruby `P28::Document.parse` (pure Ruby) · C `expr_document_parse` · wasm `document_parse` | `document_parse` (v2.5.32) | — | None (Python/engine) |
| SHTOLO longform (flatten) | Ruby `Core.flatten_schema` · C `expr_flatten_schema` · wasm `flatten_schema` | `flatten_schema` | `flattenSchema` | None |
| Concat / interface closure | Ruby `Core.concat_schema` · C `expr_concat_schema` · wasm `concat_schema` | `concat_schema` (new) | `concatSchema` (new) | Native tiers read the schema files from the host filesystem; the wasm export falls back to the wire's inline `source` (landed in v2.5.31) |
| Interface GraphViz DOT | Ruby `Express::InterfaceDot` (pure Ruby) · C `expr_interface_dot` · wasm `interface_dot` | `interface_dot` (v2.5.32) | — | None (Python/engine); the options object is a dict/JSON string (`iface`, `uf_color`, `rf_color`, `depth`, `prune`, `version`) |
| LSP document symbols | Ruby `Core.lsp_symbols` · C `expr_lsp_symbols` · wasm `lsp_symbols` | `lsp_symbols` (v2.5.32) | `lspSymbols` (new) | None |
| LSP navigation inventory | Ruby `Core.lsp_inventory` · C `expr_lsp_inventory` · wasm `lsp_inventory` | `lsp_inventory` (new) | `lspInventory` (new) | None |
| LSP rename edits | Ruby `Core.lsp_rename_edits` · C `expr_lsp_rename_edits` · wasm `lsp_rename_edits` | `lsp_rename_edits` (v2.5.32) | `lspRenameEdits` (new) | None |
| Incremental session | Ruby `Core::IncrementalSession` (`new`, `wire`, `apply_edit`) · C `expr_session_new` / `expr_session_apply_edit` / `expr_session_wire` / `expr_session_free` · PyO3 `Session` class | `Session(source)` with `.wire()`, `.apply_edit(start_byte, end_byte, replacement)`, `.close()` (v2.5.32) | — | None for Python/engine. The stateful handle is not exported to wasm |
| Interop JSON Schema | Ruby `Interop::JsonSchema` (pure Ruby) · C `expr_json_schema` · wasm `json_schema` | `json_schema` (v2.5.32) | — | None (Python/engine) |
| Interop OWL / RDF Turtle | Ruby `Interop::Owl` (pure Ruby) · C `expr_owl` · wasm `owl` | `owl` (v2.5.32) | — | None (Python/engine) |
| Evaluator — expression | Ruby `Eval::Expression.evaluate` (pure Ruby) · C `expr_eval_expression` · wasm `eval_expression` | `eval_expression` (v2.5.32) | — | None (Python/engine) |
| Evaluator — schema function call | Ruby `Eval::Interpreter#call` (pure Ruby) · C `expr_eval_call` · wasm `eval_call` | `eval_call` (v2.5.32) | — | None (Python/engine) |
| Evaluator — WHERE rules | Ruby `Eval::Rules.check` (pure Ruby) · C `expr_eval_rules_check` · wasm `eval_rules_check` | `eval_rules_check` (v2.5.32) | — | None (Python/engine) |
| Evaluator — population check | Ruby `Eval::Population.check` (pure Ruby) · C `expr_eval_population_check` · wasm `eval_population_check` | `eval_population_check` (v2.5.32) | — | None (Python/engine) |
| Evaluator — builtin table | Ruby builtin table (pure Ruby) · C `expr_eval_builtin` · wasm `eval_builtin` | `eval_builtin` (v2.5.32) | — | None (Python/engine) |
| Schema compare / patch | Ruby `Express::SchemaCompare` (pure Ruby) · C `expr_schema_compare`, `expr_schema_patch` · wasm `schema_compare`, `schema_patch` | `schema_compare`, `schema_patch` (v2.5.32) | — | None (Python/engine) |
| EXPRESS-G / DIM export | Ruby `Express::ExpressgExporter` (pure Ruby) | — | — | Ruby-only: no Rust implementation exists → needs a Rust port + exports |
| Compiled sets + batch compile | Ruby `Core.write_set`, `Core::Set` (`open`, `digest`, `count`, `next`, `wire_paths`, `hydrate_one`, `matches_sources`), `Core::BatchStream` (`start`, `next`, `write_set`) | — | — | Rust `compiled_set` + `batch` exist; need C ABI exports (handle-based; larger design) |
| SMRL XML index / listing | Ruby `Express::SmrlXml`, `Express::Listing` (pure Ruby) | — | — | Ruby-only: no Rust implementation exists |

## What this PR exposes (Python)

`src/expressir/api.py` projects every one of the 40 C ABI entry points:

- **The v2.5.32 expansion surface** (engine expressir-rs#294):
  `scan_remarks`, `uos_parse`, `document_parse`, `json_schema`, `owl`,
  `interface_dot`, `eval_expression`, `eval_call`, `eval_rules_check`,
  `eval_population_check`, `eval_builtin`, `schema_compare`,
  `schema_patch`, and the `Session` class (incremental session:
  `wire`, `apply_edit`, `close`, context manager).
- **The v2.5.31 surface** (engine expressir-rs#293): `lsp_symbols`,
  `lsp_rename_edits`, and PyO3 wrappers for the 8 functions that
  previously fell back to ctypes (`round_trip_population`,
  `diff_population`, `population_wire_json`, `type_population`,
  `validate_population_semantic`, `coverage`, `uos_xml`, `xsd_xml`).

`_engine.py` now dispatches every operation straight through the PyO3
`_native` module (no per-call ctypes fallback); a native extension that
does not match the package raises a clear `ExpressirError` naming the
missing export. The ctypes path remains the source-build / pure-wheel
fallback and binds the same 40 C ABI entry points (36 string functions
in `_ABI_FUNCTIONS`, plus `expr_session_new` / `expr_session_apply_edit`
/ `expr_session_wire` / `expr_session_free` behind `_ffi.CtypesSession`).

Input-shape notes recorded in the wrapper docstrings:

- `xsd_xml`, `json_schema`, `owl` and `uos_parse` take a **single
  schema wire** (`parse_schema(...)["schemas"][0]`), matching the Ruby
  `schema.to_hash` contract.
- `coverage` takes an **attached** model wire (`attach_remarks` first)
  and an optional list of skip expressions (`"ATTRIBUTE"`,
  `"TYPE:STRING"`, `"FUNCTION:INNER"`, …).
- `uos_xml` takes the population wire from `population_wire_json`;
  `uos_parse` and `document_parse` return the engine's population gate
  encoding (`{"instances": [...]}`).
- `interface_dot` takes a **resolved** repository wire
  (`resolve(parse_schema(...))`); `root_schema` is the root schema's
  index in `schemas`.
- `eval_rules_check` and `eval_population_check` take the schema wire
  plus the population gate encoding; `schema_patch` takes the
  `schema_compare` output envelope (`{"deltas": [...]}`).
- `Session.apply_edit` offsets are **byte** offsets into the current
  source; a failed edit returns `{"ok": False, "error": "..."}` and
  leaves the session without a tree until a later edit repairs it.

## Rust build follow-up (expressir-rs)

The follow-up requested by the v2.5.24 parity audit has landed in the
engine:

- **expressir-rs v2.5.31 (#293)**: `expr_lsp_symbols`,
  `expr_lsp_rename_edits`, full PyO3 wrappers for the C ABI, and the
  wasm `concat_schema` inline-`source` fallback.
- **expressir-rs v2.5.32 (#294)**: the expansion entries — remark scan,
  P28 readers, interop writers + interface DOT, evaluator, schema
  compare/patch, and the incremental session handle
  (`expr_session_new` / `expr_session_apply_edit` / `expr_session_wire`
  / `expr_session_free`) with the PyO3 `Session` class.

`docs/rust-followup.patch` (the v2.5.29 diff) is superseded by those
engine releases and is kept only as the historical record of the
v2.5.24 audit.

## Reproducing the tests

```sh
# Venv with the published wheel (ships _native.abi3.so built from v2.5.32)
python3 -m venv /tmp/expressir-venv
/tmp/expressir-venv/bin/pip install expressir==2.5.25 pytest
cp /tmp/expressir-venv/lib/python*/site-packages/expressir/_native.abi3.so src/expressir/
PYTHONPATH=src /tmp/expressir-venv/bin/python -m pytest tests -q          # pyo3 backend

mv src/expressir/_native.abi3.so /tmp/native.abi3.so
EXPRESSIR_CDYLIB=/tmp/expressir-venv/lib/python*/site-packages/expressir/_native.abi3.so \
  PYTHONPATH=src /tmp/expressir-venv/bin/python -m pytest tests -q        # ctypes backend
```
