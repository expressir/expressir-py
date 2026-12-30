"""Engine selection: the native PyO3 module when the wheel ships it,
the ctypes path over the C ABI otherwise.

Both engines expose the same operations with the same Python-level
signatures — JSON or text in and out, bools and ``None`` as native
values — and raise the same exceptions: the engine's message comes
out as ``ParseFailed`` on both. The native module (``expressir._native``,
built from expressir-rs's ``src/ffi/py_express.rs``) carries a subset
of the engine's ``expr_*`` entry points as typed PyO3 functions (the
GIL released inside the engine, no per-call ctypes overhead); the
remaining operations — and every operation on the source-build ctypes
path — call the same shared object's ``expr_*`` C ABI through
``_ffi``. One library, one error contract, so the two paths cannot
drift; a wheel whose PyO3 module grows the remaining functions is
picked up automatically (``_NativeEngine`` prefers the PyO3 binding
whenever ``_native`` has it).
"""

from __future__ import annotations

from ._ffi import ExpressirError, ParseFailed, call, engine_version as _ctypes_version, load

try:
    from . import _native as _pyo3  # type: ignore[attr-defined]
except ImportError:  # a source build, or a platform without the extension
    _pyo3 = None


class _Abi:
    """The full C ABI (``expr_*``) through ctypes: Python-typed in, JSON or
    text out."""

    def parse_schema(self, source: str) -> str:
        return call(load().expr_parse_schema, source)

    def attach_remarks(self, wire_json: str, source: str, annotations: bool) -> str:
        return call(load().expr_attach_remarks, wire_json, source, int(annotations))

    def format(self, wire_json: str, no_remarks: bool) -> str:
        return call(load().expr_format, wire_json, int(no_remarks))

    def check(self, wire_json: str, dialect: str | None) -> str:
        return call(load().expr_check, wire_json, dialect)

    def resolve(self, wire_json: str) -> str:
        return call(load().expr_resolve, wire_json)

    def round_trip_population(self, source: str) -> str:
        return call(load().expr_round_trip_population, source)

    def parse_population(self, source: str) -> str:
        return call(load().expr_parse_population, source)

    def validate_population(self, entities_json: str, source: str) -> str:
        return call(load().expr_validate_population, entities_json, source)

    def scan_ascii(self, source: str, check_remarks: bool) -> str:
        return call(load().expr_scan_ascii, source, int(check_remarks))

    def diff_population(self, base: str, revised: str) -> str:
        return call(load().expr_diff_population, base, revised)

    def population_wire_json(self, source: str) -> str:
        return call(load().expr_population_json, source)

    def type_population(self, schema_wire: str, schema_index: int, source: str) -> str:
        return call(load().expr_type_population, schema_wire, int(schema_index), source)

    def validate_population_semantic(self, schema_wire: str, schema_index: int, source: str) -> str:
        return call(
            load().expr_validate_population_semantic,
            schema_wire,
            int(schema_index),
            source,
        )

    def coverage(self, wire_json: str, skip_types_json: str) -> str:
        return call(load().expr_coverage, wire_json, skip_types_json)

    def uos_xml(self, population_json: str, schema_json: str, options_json: str) -> str:
        return call(load().expr_uos_xml, population_json, schema_json, options_json)

    def xsd_xml(self, schema_json: str) -> str:
        return call(load().expr_xsd_xml, schema_json)

    def lsp_inventory(self, source: str) -> str:
        return call(load().expr_lsp_inventory, source)

    def concat_schema(self, repository_wire: str, root_id: str) -> str:
        return call(load().expr_concat_schema, repository_wire, root_id)

    def flatten_schema(self, repository_wire: str, root_id: str, longform_name: str) -> str:
        return call(load().expr_flatten_schema, repository_wire, root_id, longform_name)

    def parse_population_recovering(self, source: str) -> str:
        return call(load().expr_parse_population_recovering, source)

    def xref(self, schema_source: str, population_source: str) -> str:
        return call(load().expr_xref, schema_source, population_source)


class _NativeEngine:
    """The PyO3 module, with the C ABI filling in what it does not expose."""

    backend = "pyo3"

    def __init__(self):
        self._abi = _Abi()

    def _run(self, fn, *args):
        try:
            return fn(*args)
        except RuntimeError as error:  # the engine's message (expr_last_error)
            raise ParseFailed(str(error)) from error

    def _dispatch(self, name: str, *args):
        fn = getattr(_pyo3, name, None)
        if fn is not None:
            return self._run(fn, *args)
        return getattr(self._abi, name)(*args)

    def version(self) -> str:
        return _pyo3.version()

    def parse_schema(self, source: str) -> str:
        return self._dispatch("parse_schema", source)

    def attach_remarks(self, wire_json: str, source: str, annotations: bool) -> str:
        return self._dispatch("attach_remarks", wire_json, source, annotations)

    def format(self, wire_json: str, no_remarks: bool) -> str:
        return self._dispatch("format", wire_json, no_remarks)

    def check(self, wire_json: str, dialect: str | None) -> str:
        return self._dispatch("check", wire_json, dialect)

    def resolve(self, wire_json: str) -> str:
        return self._dispatch("resolve", wire_json)

    def round_trip_population(self, source: str) -> str:
        return self._dispatch("round_trip_population", source)

    def parse_population(self, source: str) -> str:
        return self._dispatch("parse_population", source)

    def validate_population(self, entities_json: str, source: str) -> str:
        return self._dispatch("validate_population", entities_json, source)

    def scan_ascii(self, source: str, check_remarks: bool) -> str:
        return self._dispatch("scan_ascii", source, check_remarks)

    def diff_population(self, base: str, revised: str) -> str:
        return self._dispatch("diff_population", base, revised)

    def population_wire_json(self, source: str) -> str:
        return self._dispatch("population_wire_json", source)

    def type_population(self, schema_wire: str, schema_index: int, source: str) -> str:
        return self._dispatch("type_population", schema_wire, schema_index, source)

    def validate_population_semantic(self, schema_wire: str, schema_index: int, source: str) -> str:
        return self._dispatch("validate_population_semantic", schema_wire, schema_index, source)

    def coverage(self, wire_json: str, skip_types_json: str) -> str:
        return self._dispatch("coverage", wire_json, skip_types_json)

    def uos_xml(self, population_json: str, schema_json: str, options_json: str) -> str:
        return self._dispatch("uos_xml", population_json, schema_json, options_json)

    def xsd_xml(self, schema_json: str) -> str:
        return self._dispatch("xsd_xml", schema_json)

    def lsp_inventory(self, source: str) -> str:
        return self._dispatch("lsp_inventory", source)

    def concat_schema(self, repository_wire: str, root_id: str) -> str:
        return self._dispatch("concat_schema", repository_wire, root_id)

    def flatten_schema(self, repository_wire: str, root_id: str, longform_name: str) -> str:
        return self._dispatch("flatten_schema", repository_wire, root_id, longform_name)

    def parse_population_recovering(self, source: str) -> str:
        return self._dispatch("parse_population_recovering", source)

    def xref(self, schema_source: str, population_source: str) -> str:
        return self._dispatch("xref", schema_source, population_source)


class _CtypesEngine(_Abi):
    """The C ABI through ctypes: the source-build path."""

    backend = "ctypes"

    def version(self) -> str:
        return _ctypes_version()


engine: _NativeEngine | _CtypesEngine = _NativeEngine() if _pyo3 is not None else _CtypesEngine()

BACKEND: str = engine.backend


def engine_version() -> str:
    return engine.version()


def available() -> bool:
    """Whether an engine can run: the native module imported, or the
    cdylib loads (a source build, or EXPRESSIR_CDYLIB)."""
    if _pyo3 is not None:
        return True
    try:
        load()
        return True
    except ExpressirError:
        return False


__all__ = ["BACKEND", "engine", "engine_version", "available"]
