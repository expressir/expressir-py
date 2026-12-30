# expressir-python

Python runtime for [Expressir](https://github.com/expressir/expressir):
EXPRESS schema parse, remark attach, format, check and resolve; the
ISO 10303-21 population (parse, validate, recovery, round trip, diff,
tagged-value wire, typing, clause 12 semantic validation); SHTOLO
flatten and concat; coverage; the XSD and ISO 10303-28 uos writers;
the cross-reference report; ASCII scan; and the LSP navigation
inventory — through the [expressir-rs](https://github.com/expressir/expressir-rs)
C ABI, the same engine the ruby, rust, wasm, and TypeScript runtimes
use.

```python
import expressir

wire = expressir.parse_schema("SCHEMA demo; ENTITY e; a : STRING; END_ENTITY; END_SCHEMA;")
attached = expressir.attach_remarks(wire, source)
print(expressir.format(attached))
print(expressir.check(attached))

inventory = expressir.parse_population("ISO-10303-21; ...;")
verdict = expressir.validate_population(["E"], population_source)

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
```

## Exported surface

| Area | Functions |
|---|---|
| Schema | `parse_schema`, `attach_remarks`, `format`, `check`, `resolve`, `flatten_schema`, `concat_schema`, `coverage`, `scan_ascii`, `lsp_inventory`, `xsd_xml` |
| Population | `parse_population`, `validate_population`, `parse_population_recovering`, `round_trip_population`, `population_wire_json`, `diff_population`, `type_population`, `validate_population_semantic`, `uos_xml`, `xref` |
| Engine | `engine_version`, `BACKEND`, `load`, `ExpressirError`, `ParseFailed` |

All 21 `expr_*` entry points of the expressir-rs C ABI (v2.5.29) are
projected. Input-shape notes: `xsd_xml` and `uos_xml` take a single
schema wire (`parse_schema(...)["schemas"][0]`); `coverage` takes an
attached wire (`attach_remarks` first); `uos_xml` takes the wire from
`population_wire_json`.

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
native module wraps a subset of the C ABI (`py_express.rs`); the
engine dispatches each operation through `_native` when present and
through `ctypes` on the same shared object's `expr_*` entry points
otherwise, so both paths share one library and one error contract.
See [expressir.org](https://expressir.org).
