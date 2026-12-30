# Bindings parity — Python against the Ruby core

Reference: [expressir#1010](https://github.com/expressir/expressir/issues/1010)
("Bindings parity: audit and align Python/TypeScript exported surface with
the Ruby core").

Audited at the pins this package ships:

| Tier | Version | Engine |
|---|---|---|
| Ruby (core) | expressir 2.5.39 | ext `expressir_core` over expressir-rs v2.5.24 (`ext/expressir_core/src/lib.rs`) |
| Engine (Rust) | expressir-rs v2.5.29 (`8afefc15`) | `src/ffi/c_express.rs`, `src/ffi/py_express.rs`, `src/wasm.rs` |
| Python (this package) | expressir 2.5.23 | `expressir._native` (PyO3 subset) + `_ffi` ctypes over the same `expr_*` C ABI |
| TypeScript (`expressir-ts`) | @expressir/expressir 2.5.7 | vendored wasm built from the same v2.5.29 commit |

Legend for the export column: **Ruby** = `Expressir::Core` magnus
methods on the ext; **C** = `expr_*` C ABI (expressir-rs
`src/ffi/c_express.rs`); **wasm** = export in the vendored wasm build.
Features implemented in pure Ruby (model layer, not `Expressir::Core`)
are marked *pure Ruby*. `(new)` marks the functions this PR added.

## Surface at a glance

| Tier | Exposed |
|---|---|
| Ruby `Expressir::Core` | 22 singleton methods + `Set`, `BatchStream`, `IncrementalSession`, `RemarkUnit`, `CheckNote` (plus the pure-Ruby model features) |
| C ABI (`expr_*`) | 21 engine functions |
| wasm | 24 exports (the 21 C ABI functions, with `wire_schema` split out of `parse_schema`, plus `lsp_symbols` and `lsp_rename_edits`) |
| PyO3 `_native` | 13 engine functions + `version` (a subset of the C ABI) |
| Python before this PR | 9 of 21 C ABI functions |
| **Python after this PR** | **21 of 21 C ABI functions** (the 13 PyO3 functions through the native module, the remaining 8 and every ctypes-path call through the same shared object's `expr_*` C ABI) |
| TypeScript before this PR | 10 of 24 wasm exports |
| **TypeScript after this PR** | **24 of 24 wasm exports** (see the expressir-ts PR) |

## Audit table

| Feature | Ruby / C / wasm export | Python exposed | TypeScript exposed | Gap |
|---|---|---|---|---|
| Schema parse — model wire | Ruby `Core.parse_to_model_hash` · C `expr_parse_schema` · wasm `wire_schema` | `parse_schema` | `wireSchema` | None. Note the cross-tier naming: Python `parse_schema` (C ABI name) returns the model wire, while wasm/TS `parse_schema`/`parseSchema` returns the compact inventory |
| Schema parse — compact inventory | wasm `parse_schema` only | — | `parseSchema` | Python lacks the compact view; C ABI has no equivalent export (wasm-only view) → optional Rust export `expr_schema_inventory` |
| Remark attach | Ruby `Core.parse_to_model_attached*` (parse pipeline) · C `expr_attach_remarks` · wasm `attach_remarks` | `attach_remarks` | `attachRemarks` | None |
| Remark scan (`RemarkUnit` rows) | Ruby `Core.scan_remarks(source, annotations)` | — | — | Needs Rust export: `expr_scan_remarks` + PyO3 + wasm `scan_remarks` (`remark::scan_with` exists in the crate) |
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
| P28 uos / document parser | Ruby `P28::Uos.parse`, `P28::Document.parse` (pure Ruby) | — | — | Rust `p28::uos_parse_json` / `p28::document_parse_json` exist but are not exported → `expr_uos_parse`, `expr_document_parse` + PyO3 + wasm |
| SHTOLO longform (flatten) | Ruby `Core.flatten_schema` · C `expr_flatten_schema` · wasm `flatten_schema` | `flatten_schema` | `flattenSchema` | None |
| Concat / interface closure | Ruby `Core.concat_schema` · C `expr_concat_schema` · wasm `concat_schema` | `concat_schema` (new) | `concatSchema` (new) | Native tiers read the schema files from the host filesystem. The wasm export is non-functional for file-backed closures (wasm32 `std::fs` is unsupported) → Rust follow-up (inline `source` fallback; patch in `docs/rust-followup.patch`) |
| LSP document symbols | Ruby `Core.lsp_symbols` · wasm `lsp_symbols` | — | `lspSymbols` (new) | C ABI and PyO3 do not export it (`lsp::symbols_json` exists) → `expr_lsp_symbols` (patch in `docs/rust-followup.patch`) |
| LSP navigation inventory | Ruby `Core.lsp_inventory` · C `expr_lsp_inventory` · wasm `lsp_inventory` | `lsp_inventory` (new) | `lspInventory` (new) | None |
| LSP rename edits | Ruby `Core.lsp_rename_edits` · wasm `lsp_rename_edits` | — | `lspRenameEdits` (new) | C ABI and PyO3 do not export it (`lsp::rename_edits_json` exists) → `expr_lsp_rename_edits` (patch in `docs/rust-followup.patch`) |
| Incremental session | Ruby `Core::IncrementalSession` (`new`, `wire`, `apply_edit`) | — | — | Rust `IncrementalSession` exists; needs a stateful C ABI handle design (new exports) |
| Compiled sets + batch compile | Ruby `Core.write_set`, `Core::Set` (`open`, `digest`, `count`, `next`, `wire_paths`, `hydrate_one`, `matches_sources`), `Core::BatchStream` (`start`, `next`, `write_set`) | — | — | Rust `compiled_set` + `batch` exist; need C ABI exports (handle-based; larger design) |
| Interop JSON Schema | Ruby `Interop::JsonSchema` (pure Ruby) | — | — | Rust `interop::json_schema_json` exists but is not exported → `expr_json_schema` + PyO3 + wasm `json_schema` |
| Interop OWL / RDF Turtle | Ruby `Interop::Owl` (pure Ruby) | — | — | Rust `interop::owl_json` exists but is not exported → `expr_owl` + PyO3 + wasm `owl` |
| Interface GraphViz DOT | Ruby `Express::InterfaceDot` (pure Ruby) | — | — | Rust `interop::interface_dot` exists but is not exported → `expr_interface_dot` (JSON options) + PyO3 + wasm `interface_dot` |
| EXPRESS-G / DIM export | Ruby `Express::ExpressgExporter` (pure Ruby) | — | — | Ruby-only: no Rust implementation exists → needs a Rust port + exports |
| Evaluator (expressions, calls, WHERE rules, population check) | Ruby `Eval::{Expression,Interpreter,Rules,Population}` (pure Ruby) | — | — | Rust `eval::evaluate_json`, `eval_interpreter::call_json`, `eval_rules::{check_json,population_check_json}`, `eval_builtins::call_builtin_json` exist but are not exported → `expr_eval_expression`, `expr_eval_call`, `expr_eval_rules_check`, … + PyO3 + wasm |
| Schema compare / patch | Ruby `Express::SchemaCompare` (pure Ruby) | — | — | Rust `schema_compare::{compare_json,patch_json}` exist but are not exported → `expr_schema_compare`, `expr_schema_patch` + PyO3 + wasm |
| SMRL XML index / listing | Ruby `Express::SmrlXml`, `Express::Listing` (pure Ruby) | — | — | Ruby-only: no Rust implementation exists |

## What this PR exposes (Python)

`src/expressir/api.py` now projects every one of the 21 C ABI entry
points:

- **Through the PyO3 native module** (already in `_native` at 2.5.29,
  now wrapped): `resolve`, `concat_schema`, `scan_ascii`,
  `lsp_inventory`.
- **Through the C ABI on the same shared object** (the 8 functions
  `py_express.rs` does not wrap yet; called via `_ffi` ctypes on the
  wheel's `_native.abi3.so`, and via `_ffi` on the source-build
  ctypes path): `round_trip_population`, `diff_population`,
  `population_wire_json`, `type_population`,
  `validate_population_semantic`, `coverage`, `uos_xml`, `xsd_xml`.

`_engine.py` dispatches each operation through `_native` when the PyO3
module exposes it and falls back to the same shared object's `expr_*`
C ABI otherwise, so a future wheel that wraps the remaining functions
in `py_express.rs` is picked up automatically. `_ffi.py` binds the full
`expr_*` family with per-symbol ctypes argtypes.

Input-shape notes recorded in the wrapper docstrings:

- `xsd_xml` and `uos_xml` take a **single schema wire**
  (`parse_schema(...)["schemas"][0]`), matching the Ruby
  `schema.to_hash` contract.
- `coverage` takes an **attached** model wire (`attach_remarks` first)
  and an optional list of skip expressions (`"ATTRIBUTE"`,
  `"TYPE:STRING"`, `"FUNCTION:INNER"`, …).
- `uos_xml` takes the population wire from `population_wire_json`.

## Rust build follow-up (expressir-rs)

None of these are built in this PR (no Rust/wasm builds run here).
`docs/rust-followup.patch` is a ready-to-apply diff against
expressir-rs v2.5.29 (`8afefc15`) for the two Python blockers:

- `expr_lsp_symbols(source)` in `src/ffi/c_express.rs` — wraps the
  existing `crate::lsp::symbols_json`.
- `expr_lsp_rename_edits(source, path)` in `src/ffi/c_express.rs` —
  wraps the existing `crate::lsp::rename_edits_json`.
- `py_express.rs`: wrap the remaining 8 C ABI functions
  (`round_trip_population`, `population_json`, `diff_population`,
  `type_population`, `validate_population_semantic`, `coverage`,
  `uos_xml`, `xsd_xml`) plus the two new LSP functions, so the PyO3
  module covers the whole C ABI without the ctypes fallback.
- `src/expand.rs`: inline-source fallback in `write` for the wasm
  concat export (shared with the expressir-ts follow-up).

After that build, Python can expose `lsp_symbols(source)` and
`lsp_rename_edits(source, path)` through the same dispatch with no
wrapper redesign.

## Reproducing the tests

```sh
# Venv with the published wheel (ships _native.abi3.so built from v2.5.29)
python3 -m venv /tmp/expressir-venv
/tmp/expressir-venv/bin/pip install expressir==2.5.23 pytest
cp /tmp/expressir-venv/lib/python*/site-packages/expressir/_native.abi3.so src/expressir/
PYTHONPATH=src /tmp/expressir-venv/bin/python -m pytest tests -q          # pyo3 backend

mv src/expressir/_native.abi3.so /tmp/native.abi3.so
EXPRESSIR_CDYLIB=/tmp/expressir-venv/lib/python*/site-packages/expressir/_native.abi3.so \
  PYTHONPATH=src /tmp/expressir-venv/bin/python -m pytest tests -q        # ctypes backend
```
