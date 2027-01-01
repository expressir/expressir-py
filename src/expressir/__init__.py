"""expressir — Python runtime for the EXPRESS/Part-21 core.

Drives the expressir-rs engine through its C ABI: schema parse (the
model wire and the compact declaration inventory), remark attach, remark
scan, format (with options), check, resolve, the ISO 10303-21
population (parse, validate, round trip, diff, typing, semantic
validation), SHTOLO/expand, coverage, the interop writers (XSD, UOS,
JSON Schema, OWL) and readers (UOS, iso_10303_28 document), the
evaluator (expressions, calls, WHERE rules, population check,
builtins), schema compare/patch, the incremental session, compiled sets
+ batch compile, interface DOT, ASCII scan and the LSP navigation rows —
the same engine the ruby, rust, wasm, and TypeScript runtimes use.
"""

from ._engine import BACKEND, engine_version
from ._ffi import ExpressirError, ParseFailed, load
from .api import (
    BatchStream,
    Session,
    Set,
    attach_remarks,
    check,
    concat_schema,
    coverage,
    diff_population,
    document_parse,
    eval_builtin,
    eval_call,
    eval_expression,
    eval_population_check,
    eval_rules_check,
    flatten_schema,
    format,
    format_options,
    interface_dot,
    json_schema,
    jsonld,
    lsp_inventory,
    lsp_rename_edits,
    lsp_symbols,
    owl,
    parse_population,
    parse_population_recovering,
    parse_schema,
    population_wire_json,
    resolve,
    round_trip_population,
    scan_ascii,
    scan_remarks,
    schema_compare,
    schema_inventory,
    schema_patch,
    set_write,
    shacl,
    type_population,
    uos_parse,
    uos_xml,
    validate_population,
    validate_population_semantic,
    xref,
    xsd_xml,
)

try:
    from importlib.metadata import PackageNotFoundError, version

    __version__ = version("expressir")
except PackageNotFoundError:  # running from a source checkout
    __version__ = "0.0.0.dev0"

__all__ = [
    "BACKEND",
    "BatchStream",
    "ExpressirError",
    "ParseFailed",
    "Session",
    "Set",
    "attach_remarks",
    "check",
    "concat_schema",
    "coverage",
    "diff_population",
    "document_parse",
    "engine_version",
    "eval_builtin",
    "eval_call",
    "eval_expression",
    "eval_population_check",
    "eval_rules_check",
    "flatten_schema",
    "format",
    "format_options",
    "interface_dot",
    "json_schema",
    "jsonld",
    "load",
    "lsp_inventory",
    "lsp_rename_edits",
    "lsp_symbols",
    "owl",
    "parse_population",
    "parse_population_recovering",
    "parse_schema",
    "population_wire_json",
    "resolve",
    "round_trip_population",
    "scan_ascii",
    "scan_remarks",
    "schema_compare",
    "schema_inventory",
    "schema_patch",
    "set_write",
    "shacl",
    "type_population",
    "uos_parse",
    "uos_xml",
    "validate_population",
    "validate_population_semantic",
    "xref",
    "xsd_xml",
    "__version__",
]
