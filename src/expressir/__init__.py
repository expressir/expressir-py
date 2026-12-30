"""expressir — Python runtime for the EXPRESS/Part-21 core.

Drives the expressir-rs engine through its C ABI: schema parse,
remark attach, format, check, resolve, the ISO 10303-21 population
(parse, validate, round trip, diff, typing, semantic validation),
SHTOLO/expand, coverage, the interop writers (XSD, UOS), ASCII scan
and the LSP navigation rows — the same engine the ruby, rust, wasm,
and TypeScript runtimes use.
"""

from ._engine import BACKEND, engine_version
from ._ffi import ExpressirError, ParseFailed, load
from .api import (
    attach_remarks,
    check,
    concat_schema,
    coverage,
    diff_population,
    flatten_schema,
    format,
    lsp_inventory,
    parse_population,
    parse_population_recovering,
    parse_schema,
    population_wire_json,
    resolve,
    round_trip_population,
    scan_ascii,
    type_population,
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
    "ExpressirError",
    "ParseFailed",
    "attach_remarks",
    "check",
    "concat_schema",
    "coverage",
    "diff_population",
    "engine_version",
    "flatten_schema",
    "format",
    "load",
    "lsp_inventory",
    "parse_population",
    "parse_population_recovering",
    "parse_schema",
    "population_wire_json",
    "resolve",
    "round_trip_population",
    "scan_ascii",
    "type_population",
    "uos_xml",
    "validate_population",
    "validate_population_semantic",
    "xref",
    "xsd_xml",
    "__version__",
]
