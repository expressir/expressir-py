# Bindings parity — Python against the Ruby core

Reference: [expressir#1010](https://github.com/expressir/expressir/issues/1010)
("Bindings parity: audit and align Python/TypeScript exported surface with
the Ruby core").

Audited at the pins this package ships:

| Tier | Version | Engine |
|---|---|---|
| Ruby (core) | expressir 2.5.39 | ext `expressir_core` over expressir-rs v2.5.24 (`ext/expressir_core/src/lib.rs`) |
| Engine (Rust) | expressir-rs v2.5.37 + SHACL/JSON-LD (`b3a63c4`, PR #321) + OWL 2 parity (PR #326) + EXPRESS-G DIM 0.2 (PR #324) + SARIF/receipts (PR #325) | `src/ffi/c_express.rs`, `src/ffi/py_express.rs`, `src/wasm.rs` |
| Python (this package) | expressir 2.5.26 | `expressir._native` (full PyO3 surface + `Session`, `Set`, `BatchStream`) with `_ffi` ctypes over the same `expr_*` C ABI as the source-build fallback |
| TypeScript (`expressir-ts`) | @expressir/expressir 2.5.7 | vendored wasm built from the same v2.5.29 commit |

Legend for the export column: **Ruby** = `Expressir::Core` magnus
methods on the ext; **C** = `expr_*` C ABI (expressir-rs
`src/ffi/c_express.rs`); **wasm** = export in the vendored wasm build.
Features implemented in pure Ruby (model layer, not `Expressir::Core`)
are marked *pure Ruby*. `(new)` marks the functions added by the v2.5.24
parity PR; `(v2.5.32)` marks the engine surface the previous PR exposed;
`(v2.5.33)` marks the round-3 engine surface this PR exposes; `(v2.5.37+)`
marks the SHACL/JSON-LD surface of expressir#1093 (expressir-rs PR #321)
and the EXPRESS-G DIM 0.2 surface of expressir#1092 (expressir-rs PR
#324).

## Surface at a glance

| Tier | Exposed |
|---|---|
| Ruby `Expressir::Core` | 22 singleton methods + `Set`, `BatchStream`, `IncrementalSession`, `RemarkUnit`, `CheckNote` (plus the pure-Ruby model features) |
| C ABI (`expr_*`) | 73 functions: 52 string-in/string-out functions (including `expr_shacl`/`expr_jsonld`, the four EXPRESS-G entries `expr_expressg_entity`/`expr_expressg_schema`/`expr_expressg_pages`/`expr_expressg_render` and the seven `expr_check_sarif` / `expr_receipt_*` entries) + 17 handle functions — 4 incremental-session (`expr_session_new`, `expr_session_apply_edit`, `expr_session_wire`, `expr_session_free`), 9 compiled-set reader (`expr_set_open`, `expr_set_header`, `expr_set_digest`, `expr_set_count`, `expr_set_wire_paths`, `expr_set_next`, `expr_set_hydrate_one`, `expr_set_matches_sources`, `expr_set_free`) and 4 batch compile (`expr_batch_start`, `expr_batch_next`, `expr_batch_write_set`, `expr_batch_free`) — plus the infrastructure symbols `expr_version`, `expr_last_error`, `expr_string_free`, `expr_expressg_render_error_kind`. 69 engine functions excluding the 4 infrastructure symbols |
| wasm (`src/wasm.rs`) | 50 free exports (the 38 prior exports plus `shacl`/`jsonld`, the three EXPRESS-G entries `expressg_entity`/`expressg_schema`/`expressg_pages` and the seven SARIF/receipt exports: `check_sarif`, `receipt_canonical`, `receipt_digest`, `receipt_build`, `receipt_signature_bytes`, `receipt_attach_signature`, `receipt_verify`) and the `Session` class (`new`, `apply_edit`, `wire`). The compiled-set/batch handles, `set_write` and the EXPRESS-G renderer are native-only |
| PyO3 `_native` | 52 C ABI string functions (including `set_write`, `shacl`, `jsonld`, the four EXPRESS-G entries and the seven SARIF/receipt functions) + `version` + `expressg_render_error_kind` + the `Session`, `Set` and `BatchStream` classes (the 17 handle functions) — the complete C ABI |
| Python before the expressir#1010 PR | 40 of the 56 then-current C ABI functions: 36 string functions + `Session`, all through the PyO3 native module (the ctypes path bound the same 40) |
| **Python at this pin (expressir#1010 + #1093 + #1092 + #1102)** | **69 of 69 engine C ABI functions**: 52 string functions (including `shacl`, `jsonld`, `expressg_entity`, `expressg_schema`, `expressg_pages`, `expressg_render` and the seven SARIF/receipt functions) + `Session` (incremental session), `Set` (compiled-set reader) and `BatchStream` (batch compile), all through the PyO3 native module (the ctypes path binds the same 69 for the source build / pure wheel), plus the `expr_version`/`expr_last_error`/`expr_string_free`/`expr_expressg_render_error_kind` infrastructure |

## Audit table

| Feature | Ruby / C / wasm export | Python exposed | TypeScript exposed | Gap |
|---|---|---|---|---|
| Schema parse — model wire | Ruby `Core.parse_to_model_hash` · C `expr_parse_schema` · wasm `wire_schema` | `parse_schema` | `wireSchema` | None. Note the cross-tier naming: Python `parse_schema` (C ABI name) returns the model wire, while wasm/TS `parse_schema`/`parseSchema` returns the compact inventory |
| Schema parse — compact inventory | wasm `parse_schema` · C `expr_schema_inventory` · PyO3 `schema_inventory` | `schema_inventory` (v2.5.33) | `parseSchema` | None |
| Remark attach | Ruby `Core.parse_to_model_attached*` (parse pipeline) · C `expr_attach_remarks` · wasm `attach_remarks` | `attach_remarks` | `attachRemarks` | None |
| Remark scan (`RemarkUnit` rows) | Ruby `Core.scan_remarks(source, annotations)` · C `expr_scan_remarks` · wasm `scan_remarks` | `scan_remarks` (v2.5.32) | — | None (Python/engine); TS export rides the next wasm vendor |
| Format | Ruby `Core.format_model_hash(wire, no_remarks, keep_untagged_remarks)` · C `expr_format`, `expr_format_options` · wasm `format`, `format_with_options` | `format`, `format_options` (v2.5.33) | `format` | None — `format_options` carries the full `(no_remarks, keep_untagged_remarks)` flag pair; `format(wire, no_remarks)` equals `format_options(wire, no_remarks, False)` |
| Checker (findings: id/severity/schema/message) | Ruby `Core.check_model_hash` (`CheckNote`) · C `expr_check` · wasm `check` | `check` | `check` | None — the finding JSON carries the same id/severity/schema/message fields |
| Resolve references | Ruby `Core.resolve_model_hash` · C `expr_resolve` · wasm `resolve` | `resolve` (new) | `resolve` (new) | None |
| SARIF 2.1.0 report of checker findings | Ruby `Express::CheckSarif` (pure Ruby; `validate check --format sarif`) · C `expr_check_sarif` · wasm `check_sarif` | `check_sarif` (v1102) | — | None (Python/engine). Byte-identical to the Ruby goldens in `tests/fixtures/sarif/` (schema-fallback and `node_regions` lanes, clean, dialect 1994, construct-rich). `sources` maps each schema `file` path to its source text; `tool_version`, `cwd`, `pretty` and `node_regions` options match `CheckSarif` |
| Validation receipts — canonical JSON + digest | Ruby `Receipt.generate`, `ValidationReceipt.digest_for` · C `expr_receipt_canonical`, `expr_receipt_digest` · wasm `receipt_canonical`, `receipt_digest` | `receipt_canonical`, `receipt_digest` (v1102) | — | None (Python/engine). Recursively sorted keys, UTF-8, compact separators; SHA-256 of the canonical bytes |
| Validation receipts — build + verify | Ruby `ValidationReceipt.generate` / `verify_json` · C `expr_receipt_build`, `expr_receipt_verify` · wasm `receipt_build`, `receipt_verify` | `receipt_build`, `receipt_verify` (v1102) | — | None (Python/engine). Byte-identical receipts and verification reports against `tests/fixtures/receipt/` (single/multi-file, clean, dialect 1994, construct-rich; tamper/missing/changed-source paths) |
| Validation receipts — Ed25519 signing boundary | C `expr_receipt_signature_bytes`, `expr_receipt_attach_signature` · wasm equivalents | `receipt_signature_bytes`, `receipt_attach_signature`, `receipt_verify(..., signature_valid=...)` (v1102) | — | None: the core adds no crypto dependency. The host signs or verifies the exact canonical bytes from `receipt_signature_bytes` (e.g. Python `cryptography`) and passes the verdict via `signature_valid`; absent keeps Ruby's no-key `missing_key` status. Signature structure/alg/base64 checks are in the core |
| Workspace-manifest receipt (`expressir receipt MANIFEST`), doctor, LER packages, manifests | Ruby `Receipt`, `Package`, `SchemaManifest`, `Commands::Doctor` (CLI/Ruby orchestration) | — | — | By design (orchestration): YAML manifests, dataset/mapping validators and filesystem/archive flows; the core primitives they compose (`check`, `receipt_digest`, P21 validation) are exposed |
| SMRL XML index, changes import/validate | Ruby `Express::SmrlXml`, `Changes` (CLI/Ruby orchestration) | — | — | By design (orchestration): corpus indexing and eengine changes import stay in the CLI |
| GitHub Action (SARIF upload/summary) | `action.yml` wrapping `validate check --format sarif` | — | — | By design: composite CI wrapper over the CLI, not an engine surface |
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
| Incremental session | Ruby `Core::IncrementalSession` (`new`, `wire`, `apply_edit`) · C `expr_session_new` / `expr_session_apply_edit` / `expr_session_wire` / `expr_session_free` · PyO3 `Session` class · wasm `Session` class | `Session(source)` with `.wire()`, `.apply_edit(start_byte, end_byte, replacement)`, `.close()` (v2.5.32) | — | None for Python/engine; the wasm `Session` class rides the next TS wasm vendor |
| Interop JSON Schema | Ruby `Interop::JsonSchema` (pure Ruby) · C `expr_json_schema` · wasm `json_schema` | `json_schema` (v2.5.32) | — | None (Python/engine) |
| Interop OWL / RDF Turtle | Ruby `Interop::Owl` (pure Ruby) · C `expr_owl` · wasm `owl` | `owl` (v2.5.32) | — | None (Python/engine) |
| Interop SHACL 1.0 shapes graph | Ruby `Interop::Shacl` (pure Ruby) · C `expr_shacl` · wasm `shacl` | `shacl` (v2.5.37+) | — | None (Python/engine). `format` selects `turtle` (default), `jsonld` (the shapes graph as JSON-LD) or `context` (the JSON-LD `@context`); `base_iri` None selects `https://expressir.org/owl/{id}#`; `pretty=False` emits compact JSON. A schema node or an ExpFile wire is accepted (the ExpFile form resolves `USE`/`REFERENCE FROM` interfaces against the sibling schemas, matching the Ruby exporter). Output is byte-identical to the Ruby canonical bytes (`tests/fixtures/shacl/`) |
| JSON-LD `@context` | Ruby `Interop::JsonLd` (pure Ruby) · C `expr_jsonld`, `expr_shacl(..., format="context")` · wasm `jsonld`, `shacl(..., format="context")` | `jsonld` (v2.5.37+) | — | None (Python/engine). Same `base_iri`/`pretty` options; `jsonld(schema)` equals `shacl(schema, format="context")` |
| Vertical profiles (`dpp-espr`, `ap242`, `ifc`) | Ruby `Profiles::Manifest`/`Runner`/`Report` + `profiles/*.yaml` (CLI orchestration) · core primitives C `expr_check` (dialect), `expr_parse_population`/`expr_validate_population`/`expr_validate_population_semantic`/`expr_type_population`, `expr_xsd_xml`/`expr_uos_xml`/`expr_uos_parse`, `expr_json_schema`/`expr_owl`/`expr_shacl`/`expr_jsonld` · wasm equivalents | `shacl`, `jsonld`, `owl`, `json_schema`, `xsd_xml`, `uos_xml`, `uos_parse`, `check`, and the P21 functions (all profile check primitives) | same as Python | By design: profile manifests (YAML), the runner/report, artifact files and the clause-cited validation receipt stay Ruby/CLI orchestration; every primitive the profile checks run is exposed on all tiers (boundary documented in expressir-rs `docs/distribution.md`) |
| Evaluator — expression | Ruby `Eval::Expression.evaluate` (pure Ruby) · C `expr_eval_expression` · wasm `eval_expression` | `eval_expression` (v2.5.32) | — | None (Python/engine) |
| Evaluator — schema function call | Ruby `Eval::Interpreter#call` (pure Ruby) · C `expr_eval_call` · wasm `eval_call` | `eval_call` (v2.5.32) | — | None (Python/engine) |
| Evaluator — WHERE rules | Ruby `Eval::Rules.check` (pure Ruby) · C `expr_eval_rules_check` · wasm `eval_rules_check` | `eval_rules_check` (v2.5.32) | — | None (Python/engine) |
| Evaluator — population check | Ruby `Eval::Population.check` (pure Ruby) · C `expr_eval_population_check` · wasm `eval_population_check` | `eval_population_check` (v2.5.32) | — | None (Python/engine) |
| Evaluator — builtin table | Ruby builtin table (pure Ruby) · C `expr_eval_builtin` · wasm `eval_builtin` | `eval_builtin` (v2.5.32) | — | None (Python/engine) |
| Schema compare / patch | Ruby `Express::SchemaCompare` (pure Ruby) · C `expr_schema_compare`, `expr_schema_patch` · wasm `schema_compare`, `schema_patch` | `schema_compare`, `schema_patch` (v2.5.32) | — | None (Python/engine) |
| EXPRESS-G DIM 0.2 (entity, schema, pages) | Ruby `Interop::Expressg` (pure Ruby) · C `expr_expressg_entity`, `expr_expressg_schema`, `expr_expressg_pages` · wasm `expressg_entity`, `expressg_schema`, `expressg_pages` | `expressg_entity`, `expressg_schema`, `expressg_pages` (v2.5.37+, expressir#1092) | — | None (Python/engine). Byte-identical to the Ruby canonical fixtures (`tests/fixtures/expressg/`). Entity/schema/pages options match the Ruby keywords (`title`/`description`/`graph_id`; `max_nodes`, `include_schema_level`, `plan`); explicit page plans read the schema's attached `__expressg` remarks; an ExpFile wire or a lone schema node is accepted |
| EXPRESS-G SVG rendering (etassia bridge) | Ruby `Interop::Expressg::Renderer` (external etassia executable) · C `expr_expressg_render` + `expr_expressg_render_error_kind` | `expressg_render` (v2.5.37+, expressir#1092) with `ExpressgRenderError` / `ExpressgInvalidDocumentError` / `ExpressgUnavailableError` / `ExpressgUnsupportedError` | — | Native only; the wasm surface exposes DIM emission only. Discovers an etassia executable from `EXPRESSIR_ETASSIA_BIN` then `PATH` and runs `etassia render FILE --output OUT`; the Ruby tier's in-process gem/`EXPRESSIR_ETASSIA_LIB` discovery does not apply |
| Compiled sets + batch compile | Ruby `Core.write_set`, `Core::Set` (`open`, `digest`, `count`, `next`, `wire_paths`, `hydrate_one`, `matches_sources`), `Core::BatchStream` (`start`, `next`, `write_set`) · C `expr_set_write` / `expr_set_*` / `expr_batch_*` · PyO3 `set_write`, `Set`, `BatchStream` | `set_write`, `Set`, `BatchStream` (v2.5.33) | — | None for Python/engine; filesystem-backed, so native-only (not wasm/TS) |
| SMRL XML index / listing | Ruby `Express::SmrlXml`, `Express::Listing` (pure Ruby) | — | — | Ruby-only: no Rust implementation exists |

## What the expressir#1093 PR exposes (Python)

Engines: expressir-rs PR #321 (merged as `b3a63c4`) adds the SHACL 1.0 and
JSON-LD emitters to the core and exports them as `expr_shacl` /
`expr_jsonld` (C ABI), `shacl` / `jsonld` (PyO3 and wasm) and
`shacl` / `jsonld` (CLI). This package projects `shacl` and `jsonld`
through both engine paths, with `base_iri`, `format` (`turtle`,
`jsonld`, `context`) and `pretty` options, the `ExpressirError`/
`ParseFailed` error contract, and byte parity against the Ruby canonical
fixtures committed under `tests/fixtures/shacl/`.

## What the expressir#1092 PR exposes (Python)

Engine: expressir-rs PR #324 (branch commit `000cd12`, rebased onto
`270673d` with the PR #326 OWL 2 parity fix) adds the
EXPRESS-G (ISO 10303-11 Annex D) DIM 0.2 emitters and the etassia
renderer bridge to the core and exports them as `expr_expressg_entity`,
`expr_expressg_schema`, `expr_expressg_pages`, `expr_expressg_render`
and `expr_expressg_render_error_kind` (C ABI), `expressg_entity`,
`expressg_schema`, `expressg_pages`, `expressg_render` and
`expressg_render_error_kind` (PyO3), `expressg_entity`,
`expressg_schema` and `expressg_pages` (wasm — DIM documents only) and
`expressg` / `expressg-render` (CLI). This package projects
`expressg_entity`, `expressg_schema`, `expressg_pages` and
`expressg_render` through both engine paths:

- `expressg_entity(wire, schema=None, options=None)` — the entity-level
  DIM 0.2 document (`Expressir::Interop::Expressg.entity_json`);
  `options` carries `title` / `description` (string, `False` to omit,
  `None` for the default).
- `expressg_schema(wire, schema=None, options=None)` — the schema-level
  diagram over the CLI entry set (selected schema or every schema,
  followed by unloaded `USE`/`REFERENCE` targets); `options` carries
  `title`, `description` and `graph_id`.
- `expressg_pages(wire, schema=None, options=None)` — the page documents
  array; `options` carries `max_nodes`, `include_schema_level` and
  `plan` (`"auto"` / `"remarks"`). Explicit plans read attached
  `__expressg` remarks (`attach_remarks(parse_schema(source), source)`).
- `expressg_render(document, options=None)` — renders a DIM 0.2
  document (dict or JSON text) to SVG through an external etassia
  executable (`options={"env": {...}}` mirrors Ruby's
  `Renderer.new(env:)`). Invalid documents, a missing engine, an engine
  predating DIM 0.2 and render failures raise
  `ExpressgInvalidDocumentError`, `ExpressgUnavailableError`,
  `ExpressgUnsupportedError` and `ExpressgRenderError` (all
  `ExpressirError` subclasses).
- Output parity is checked against the Ruby canonical bytes committed
  under `tests/fixtures/expressg/` (Annex J `annex_j1`-`annex_j4`,
  `j_example1` entity/schema, `j_example2` schema, `set_theory_schema`
  entity and page plan, construct-rich schemas, options, lone-schema
  documents); the renderer bridge is tested with fake executors on both
  engine paths.

## What the expressir#1102 PR exposes (Python)

Engines: expressir-rs PR #1102 adds the SARIF 2.1.0 renderer
(`src/sarif.rs`, a port of `Express::CheckSarif`), the validation
receipt engine (`src/receipt.rs`, a port of `ValidationReceipt`) and the
seven C ABI / PyO3 / wasm exports `expr_check_sarif`,
`expr_receipt_canonical`, `expr_receipt_digest`, `expr_receipt_build`,
`expr_receipt_signature_bytes`, `expr_receipt_attach_signature` and
`expr_receipt_verify`, plus the CLI `check-sarif` and `receipt`
subcommands. The core checker now records the offending node pointer
per finding internally (the `expr_check` finding JSON shape is
unchanged) so receipts carry the same line/byte-column locations as the
Ruby walk, and `node_regions=True` reproduces the Ruby-walk SARIF
regions.

This package projects all seven entries through both engine paths
(`_native` and the ctypes `_ffi` fallback):

- `check_sarif(wire, findings=None, dialect=None, *, tool_version=None,
  cwd=None, sources=None, pretty=True, node_regions=False)` — SARIF
  2.1.0 JSON text. `findings=None` runs the core checker; `sources`
  supplies region text keyed by schema `file` (note the C ABI
  `parse_schema` stamps `source.exp`, so pass a wire with a matching
  `file` field or findings for path-aware callers); `pretty=False` is
  compact; `node_regions=True` marks offending nodes.
- `receipt_canonical(value)`, `receipt_digest(value)` — canonical JSON
  (sorted keys, compact) and its SHA-256 hex.
- `receipt_build(files, *, dialect=None, tool_version=None,
  grammar_digest=None, generated_at=None)` — `files` is
  `[{"path", "source"}]` (the recorded display path + source text) or
  `{path: source}`; returns the parsed canonical receipt.
- `receipt_signature_bytes(receipt)`, `receipt_attach_signature(receipt,
  signature, alg="ed25519")` — the exact Ed25519 signing message (the
  canonical receipt without `signature`) and the attachment step.
- `receipt_verify(receipt, files=None, *, verify_signature=False,
  signature_valid=None, cwd=None)` — digest, file digests (basename /
  order overrides), re-run findings and summary equality, and signature
  structure. `signature_valid` is the host's verdict over
  `receipt_signature_bytes`; `None` keeps the Ruby no-key
  `missing_key` behaviour.

Orchestration stays in the Ruby CLI: `doctor`, LER packages, manifests,
the workspace-manifest receipt (`expressir receipt MANIFEST`), the SMRL
XML index, changes import and the GitHub Action. The capability matrix
above marks every tier as core API vs orchestration; the engine-side
boundary is documented in expressir-rs `docs/distribution.md`.

Tests: `tests/test_binding.py` asserts byte-identical SARIF (both
lanes, dialect 1994, options/errors) and receipt / verification-report
goldens from `tests/fixtures/sarif/` and `tests/fixtures/receipt/`, the
canonical/digest helpers, signing-boundary statuses and the
tamper/missing/changed-source paths. Re-run both paths with:

```sh
(cd expressir-rs && cargo build --lib)   # debug cdylib with the #1102 exports
EXPRESSIR_CDYLIB=$PWD/expressir-rs/target/debug/libexpressir.dylib \
  PYTHONPATH=src python -m pytest tests -q       # ctypes
```

The `expressir-rs` submodule pin rides the merged expressir-rs `main`
commit of PR #1102 once it lands (re-pointed from the PR branch head).

## What the expressir#1010 PR exposes (Python)

`src/expressir/api.py` projects every one of the then-current C ABI
entry points:

- **The v2.5.33 round-3 surface** (engine expressir-rs#301, riding
  expressir-rs v2.5.34 #302): `schema_inventory` (the compact
  declaration view), `format_options` (the full `(no_remarks,
  keep_untagged_remarks)` flag pair), `set_write` and the `Set` class
  (compiled-set artifact reader: `header`, `digest`, `count`,
  `wire_paths`, `next`, `hydrate_one`, `matches_sources`, `close`,
  context manager), and the `BatchStream` class (batch compile: `next`,
  `write_set`, `close`, context manager).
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

`_engine.py` dispatches every operation straight through the PyO3
`_native` module (no per-call ctypes fallback); a native extension that
does not match the package raises a clear `ExpressirError` naming the
missing export. The ctypes path remains the source-build / pure-wheel
fallback and binds the same engine C ABI entry points (41 string
functions in `_ABI_FUNCTIONS`, plus the 17 handle functions behind
`_ffi.CtypesSession`, `_ffi.CtypesSet` and `_ffi.CtypesBatchStream`).

Input-shape notes recorded in the wrapper docstrings:

- `xsd_xml`, `json_schema`, `owl` and `uos_parse` take a **single
  schema wire** (`parse_schema(...)["schemas"][0]`), matching the Ruby
  `schema.to_hash` contract.
- `shacl` and `jsonld` take a **schema node or an ExpFile wire**
  (`parse_schema(...)`): with the ExpFile form the first schema is
  rendered and its siblings resolve `USE`/`REFERENCE FROM` interface
  items, matching the Ruby exporter. `format` is `turtle` (default),
  `jsonld` or `context`; `pretty` applies to the JSON formats.
- `schema_inventory` returns the compact declaration list
  (`[{"name", "entities": [{"name", "attributes": [names]}]}]`) — the
  wasm `parse_schema` shape — not the full model wire.
- `format_options(wire, no_remarks, keep_untagged_remarks)`:
  `keep_untagged_remarks` only takes an observable effect when
  `no_remarks` is set; `format(wire, no_remarks)` equals
  `format_options(wire, no_remarks, False)`.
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
- `set_write(files, out_path, expressir_version=None, grammar_digest=None)`
  takes `{"wire_path", "source_sha", "wire_json"}` entries (`wire_json`
  is the wire JSON **text**) or their JSON array text, and returns the
  artifact header dict (`magic`, `format_version`,
  `expressir_version`, `grammar_digest`, `set_digest`, `count`); None or
  empty identity arguments select the engine's own values. `Set(path)`
  reads the artifact back: `next()` returns `{"wire_path", "wire"}` in
  artifact order or `None` once drained; `hydrate_one(wire_path)` reads
  one file without moving the cursor; `matches_sources(read_paths)` maps
  wire path -> physical source path and returns `True` / `False`, or
  `None` when a wire path is absent (or mapped to a non-string).
- `BatchStream(jobs, workers=0)` takes `[read_path, wire_path]` pairs or
  their JSON array text; `next()` yields `{"wire_path", "ok": True,
  "wire"}` or `{"wire_path", "ok": False, "error"}` in completion order
  and `None` once drained. `write_set(out_path, read_paths,
  expressir_version=None, grammar_digest=None)` lays the retained
  successful wires out in **job order** (every retained wire path must
  appear in the mapping) and returns the artifact header.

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
- **expressir-rs v2.5.33 (#301)**: the round-3 entries — the compact
  schema inventory (`expr_schema_inventory`), the formatter's full flag
  pair (`expr_format_options`), the compiled-set reader handle
  (`expr_set_open` / `expr_set_header` / `expr_set_digest` /
  `expr_set_count` / `expr_set_wire_paths` / `expr_set_next` /
  `expr_set_hydrate_one` / `expr_set_matches_sources` / `expr_set_free`)
  and the batch compile handle (`expr_batch_start` / `expr_batch_next` /
  `expr_batch_write_set` / `expr_batch_free`), with the PyO3
  `schema_inventory` / `format_options` / `set_write` functions and
  `Set` / `BatchStream` classes, and the wasm `format_with_options` +
  `Session` class.
- **expressir-rs v2.5.34 (#302)**: a Rust-side perf fix (linear
  span-scope map for the tagged remark fallback); no FFI API change.

`docs/rust-followup.patch` (the v2.5.29 diff) is superseded by those
engine releases and is kept only as the historical record of the
v2.5.24 audit.

## Reproducing the tests

```sh
# Venv with the published wheel (ships _native.abi3.so built from v2.5.34)
python3 -m venv /tmp/expressir-venv
/tmp/expressir-venv/bin/pip install expressir==2.5.26 pytest
cp /tmp/expressir-venv/lib/python*/site-packages/expressir/_native.abi3.so src/expressir/
PYTHONPATH=src /tmp/expressir-venv/bin/python -m pytest tests -q          # pyo3 backend

mv src/expressir/_native.abi3.so /tmp/native.abi3.so
EXPRESSIR_CDYLIB=/tmp/expressir-venv/lib/python*/site-packages/expressir/_native.abi3.so \
  PYTHONPATH=src /tmp/expressir-venv/bin/python -m pytest tests -q        # ctypes backend
```
