# expressir-python

Python runtime for [Expressir](https://github.com/expressir/expressir):
EXPRESS schema parse (the model wire and the compact declaration
inventory), remark attach and scan, format (with options), check and
resolve; the ISO 10303-21 population (parse, validate, recovery, round
trip, diff, tagged-value wire, typing, clause 12 semantic validation);
SHTOLO flatten and concat; coverage; the XSD, ISO 10303-28 uos and JSON
Schema writers plus OWL Turtle, SHACL 1.0 / JSON-LD and interface
GraphViz DOT; the ISO
10303-28 uos and document readers; the evaluator (expressions, schema
function calls, WHERE rules, population check, builtins); schema
compare/patch; the incremental parse session; compiled sets and batch
compile; the cross-reference report; ASCII scan; and the LSP
navigation/symbols/rename rows — through the
[expressir-rs](https://github.com/expressir/expressir-rs) C ABI, the same
engine the ruby, rust, wasm, and TypeScript runtimes use.

```python
import expressir

wire = expressir.parse_schema("SCHEMA demo; ENTITY e; a : STRING; END_ENTITY; END_SCHEMA;")
attached = expressir.attach_remarks(wire, source)
print(expressir.format(attached))
print(expressir.check(attached))
print(expressir.scan_remarks(source))

inventory = expressir.parse_population("ISO-10303-21; ...;")
verdict = expressir.validate_population(["E"], population_source)

# compact declaration inventory and the formatter's full flag pair
compact = expressir.schema_inventory(source)
plain = expressir.format_options(attached, no_remarks=True, keep_untagged_remarks=True)

# SHTOLO longform, coverage, XSD, uos, LSP navigation inventory
longform = expressir.flatten_schema(repo_wire, "mim", "mim_long")
report = expressir.coverage(attached, skip_types=["ATTRIBUTE"])
xsd = expressir.xsd_xml(wire["schemas"][0])
uos = expressir.uos_xml(
    expressir.population_wire_json(population_source),
    wire["schemas"][0],
    {"id": "uos1", "schema_ref": "DEMO", "target_namespace": "urn:example", "prefix": "u"},
)
nav = expressir.lsp_inventory(source)
symbols = expressir.lsp_symbols(source)
edits = expressir.lsp_rename_edits(source, "document.exp.demo.e")

# interop, evaluator, schema compare/patch
jsonschema = expressir.json_schema(wire["schemas"][0])
turtle = expressir.owl(wire["schemas"][0])
shacl = expressir.shacl(wire["schemas"][0])
shapes_jsonld = expressir.shacl(wire["schemas"][0], format="jsonld")
context = expressir.jsonld(wire["schemas"][0])
dot = expressir.interface_dot(expressir.resolve(wire), 0)
value = expressir.eval_builtin("ABS", [-5])
deltas = expressir.schema_compare(base_schema, revised_schema)
patched = expressir.schema_patch(base_schema, deltas)

# incremental session: byte-range edits, re-parsed incrementally
with expressir.Session(source) as session:
    print(session.wire())
    print(session.apply_edit(start_byte, end_byte, "  b : INTEGER;\n"))

# compiled sets: write, read back, hydrate one file, check sources
header = expressir.set_write(files, "set.exscs")
with expressir.Set("set.exscs") as compiled:
    print(compiled.wire_paths(), compiled.digest())
    print(compiled.hydrate_one("demo.exp"))

# batch compile: concurrent jobs, then write the set in job order
with expressir.BatchStream([["demo.exp", "demo.exp"]], workers=4) as stream:
    while (outcome := stream.next()) is not None:
        print(outcome)
    print(stream.write_set("batch.exscs", {"demo.exp": "demo.exp"}))
```

## Exported surface

| Area | Functions |
|---|---|
| Schema | `parse_schema`, `schema_inventory`, `attach_remarks`, `format`, `format_options`, `check`, `resolve`, `flatten_schema`, `concat_schema`, `coverage`, `scan_ascii`, `scan_remarks`, `xsd_xml`, `json_schema`, `owl`, `shacl`, `jsonld`, `interface_dot` |
| Population | `parse_population`, `validate_population`, `parse_population_recovering`, `round_trip_population`, `population_wire_json`, `diff_population`, `type_population`, `validate_population_semantic`, `uos_xml`, `uos_parse`, `document_parse`, `xref` |
| Evaluator | `eval_expression`, `eval_call`, `eval_rules_check`, `eval_population_check`, `eval_builtin` |
| Schema diff | `schema_compare`, `schema_patch` |
| LSP | `lsp_inventory`, `lsp_symbols`, `lsp_rename_edits` |
| Session | `Session` (`wire`, `apply_edit`, `close`; context manager) |
| Compiled sets | `set_write`, `Set` (`header`, `digest`, `count`, `wire_paths`, `next`, `hydrate_one`, `matches_sources`, `close`; context manager), `BatchStream` (`next`, `write_set`, `close`; context manager) |
| Engine | `engine_version`, `BACKEND`, `load`, `ExpressirError`, `ParseFailed` |

All 58 engine `expr_*` entry points of the expressir-rs C ABI (v2.5.37 +
the expressir#1093 SHACL/JSON-LD exports merged in expressir-rs PR #321,
`b3a63c4`) are projected: the
41 string-in/string-out functions (including `set_write` and the new
`expr_shacl`/`expr_jsonld`) plus the incremental session (`Session`,
over the 4 `expr_session_*` functions), the compiled-set reader (`Set`,
over the 9 `expr_set_*` functions) and batch compile (`BatchStream`,
over the 4 `expr_batch_*` functions).
Input-shape notes: `xsd_xml`, `json_schema`, `owl` and `uos_parse` take
a single schema wire (`parse_schema(...)["schemas"][0]`); `shacl` and
`jsonld` take a single schema wire or an ExpFile wire (the first schema
is rendered and its siblings resolve `USE`/`REFERENCE FROM` interface
items); `coverage`
takes an attached wire (`attach_remarks` first); `uos_xml` takes the
wire from `population_wire_json`; `interface_dot` takes a resolved
repository wire (`resolve(parse_schema(...))`); `set_write` takes
`{"wire_path", "source_sha", "wire_json"}` entries (`wire_json` is the
wire JSON text) and `Set.matches_sources` maps wire path -> physical
source path.

The audit against the Ruby core (`Expressir::Core`) and the remaining
gaps that need new Rust exports are recorded in
[docs/bindings-parity.md](docs/bindings-parity.md) (expressir#1010).

## Development

```sh
git clone --recurse-submodules https://github.com/expressir/expressir-py
cd expressir-python
# --features pyo3 also builds expressir._native, the PyO3 module over the
# same expr_* entry points (the wheel ships it as _native.abi3.so).
(cd expressir-rs && cargo build --release --features pyo3)
cp expressir-rs/target/release/libexpressir.dylib src/expressir/_native.abi3.so
python3 -m pip install -e . pytest && python3 -m pytest tests -q   # pyo3
rm src/expressir/_native.abi3.so
EXPRESSIR_CDYLIB=$PWD/expressir-rs/target/release/libexpressir.dylib \
  python3 -m pytest tests -q                                       # ctypes
```

## Architecture

One core (`expressir-rs`), many tiers: rust (this ABI's home), C
(`expr_*` family), wasm (`expressir-ts`), ruby (`expressir`), and
python (here). Every tier exposes the same operations over the
model-hash wire JSON and the Part 21 exchange structure. The PyO3
native module wraps the complete C ABI (`py_express.rs`, plus the
`Session`, `Set` and `BatchStream` classes for the handle functions);
the engine dispatches each operation through `_native`. The ctypes path
through `_ffi` binds the same C ABI entry points and remains the
source-build / pure-wheel fallback (`EXPRESSIR_CDYLIB` or a local cargo
build), so both paths share one library and one error contract.
See [expressir.org](https://expressir.org).
