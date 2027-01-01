"""Engine selection: the native PyO3 module when the wheel ships it,
the ctypes path over the C ABI otherwise.

Both engines expose the same operations with the same Python-level
signatures — JSON or text in and out, bools and ``None`` as native
values — and raise the same exceptions: the engine's message comes
out as ``ParseFailed`` on both. The native module (``expressir._native``,
built from expressir-rs's ``src/ffi/py_express.rs``) wraps every
``expr_*`` entry point as typed PyO3 functions (the GIL released inside
the engine, no per-call ctypes overhead) plus the ``Session`` (incremental
session), ``Set`` (compiled-set reader) and ``BatchStream`` (batch compile)
classes for the stateful handles. The ctypes path drives the same shared
object's ``expr_*`` C ABI through ``_ffi``: it is the source-build and
pure-wheel fallback (``EXPRESSIR_CDYLIB`` or a local cargo build). One
library, one error contract, so the two paths cannot drift.
"""

from __future__ import annotations

from ._ffi import (
    CtypesBatchStream,
    CtypesSession,
    CtypesSet,
    ExpressirError,
    ParseFailed,
    call,
    call_render,
    engine_version as _ctypes_version,
    load,
    render_error,
)

try:
    from . import _native as _pyo3  # type: ignore[attr-defined]
except ImportError:  # a source build, or a platform without the extension
    _pyo3 = None


def _run(fn, *args):
    """Run a PyO3 call, mapping the engine's RuntimeError to ParseFailed."""
    try:
        return fn(*args)
    except RuntimeError as error:  # the engine's message (expr_last_error)
        raise ParseFailed(str(error)) from error


class _Abi:
    """The full C ABI (``expr_*``) through ctypes: Python-typed in, JSON or
    text out."""

    def parse_schema(self, source: str) -> str:
        return call(load().expr_parse_schema, source)

    def schema_inventory(self, source: str) -> str:
        return call(load().expr_schema_inventory, source)

    def attach_remarks(self, wire_json: str, source: str, annotations: bool) -> str:
        return call(load().expr_attach_remarks, wire_json, source, int(annotations))

    def format(self, wire_json: str, no_remarks: bool) -> str:
        return call(load().expr_format, wire_json, int(no_remarks))

    def format_options(
        self, wire_json: str, no_remarks: bool, keep_untagged_remarks: bool
    ) -> str:
        return call(
            load().expr_format_options,
            wire_json,
            int(no_remarks),
            int(keep_untagged_remarks),
        )

    def check(self, wire_json: str, dialect: str | None) -> str:
        return call(load().expr_check, wire_json, dialect)

    def check_sarif(
        self,
        wire_json: str,
        findings_json: str | None,
        options_json: str | None,
        dialect: str | None,
    ) -> str:
        return call(
            load().expr_check_sarif,
            wire_json,
            findings_json,
            options_json,
            dialect,
        )

    def receipt_canonical(self, value_json: str) -> str:
        return call(load().expr_receipt_canonical, value_json)

    def receipt_digest(self, value_json: str) -> str:
        return call(load().expr_receipt_digest, value_json)

    def receipt_build(self, input_json: str) -> str:
        return call(load().expr_receipt_build, input_json)

    def receipt_signature_bytes(self, receipt_json: str) -> str:
        return call(load().expr_receipt_signature_bytes, receipt_json)

    def receipt_attach_signature(
        self, receipt_json: str, alg: str, value: str
    ) -> str:
        return call(load().expr_receipt_attach_signature, receipt_json, alg, value)

    def receipt_verify(self, receipt_json: str, options_json: str | None) -> str:
        return call(load().expr_receipt_verify, receipt_json, options_json)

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

    def lsp_symbols(self, source: str) -> str:
        return call(load().expr_lsp_symbols, source)

    def lsp_rename_edits(self, source: str, path: str) -> str:
        return call(load().expr_lsp_rename_edits, source, path)

    def concat_schema(self, repository_wire: str, root_id: str) -> str:
        return call(load().expr_concat_schema, repository_wire, root_id)

    def flatten_schema(self, repository_wire: str, root_id: str, longform_name: str) -> str:
        return call(load().expr_flatten_schema, repository_wire, root_id, longform_name)

    def parse_population_recovering(self, source: str) -> str:
        return call(load().expr_parse_population_recovering, source)

    def xref(self, schema_source: str, population_source: str) -> str:
        return call(load().expr_xref, schema_source, population_source)

    def scan_remarks(self, source: str, annotations: bool) -> str:
        return call(load().expr_scan_remarks, source, int(annotations))

    def uos_parse(self, xml: str, schema_json: str) -> str:
        return call(load().expr_uos_parse, xml, schema_json)

    def document_parse(self, xml: str) -> str:
        return call(load().expr_document_parse, xml)

    def json_schema(self, schema_json: str) -> str:
        return call(load().expr_json_schema, schema_json)

    def owl(self, schema_json: str, base_iri: str | None) -> str:
        return call(load().expr_owl, schema_json, base_iri)

    def shacl(
        self,
        schema_json: str,
        base_iri: str | None,
        format: str | None,
        pretty: bool,
    ) -> str:
        return call(
            load().expr_shacl, schema_json, base_iri, format, int(pretty)
        )

    def jsonld(self, schema_json: str, base_iri: str | None, pretty: bool) -> str:
        return call(load().expr_jsonld, schema_json, base_iri, int(pretty))

    def expressg_entity(
        self, wire_json: str, schema: str | None, options_json: str | None
    ) -> str:
        return call(load().expr_expressg_entity, wire_json, schema, options_json)

    def expressg_schema(
        self, wire_json: str, schema: str | None, options_json: str | None
    ) -> str:
        return call(load().expr_expressg_schema, wire_json, schema, options_json)

    def expressg_pages(
        self, wire_json: str, schema: str | None, options_json: str | None
    ) -> str:
        return call(load().expr_expressg_pages, wire_json, schema, options_json)

    def expressg_render(self, document_json: str, options_json: str | None) -> str:
        return call_render(load().expr_expressg_render, document_json, options_json)

    def interface_dot(self, repository_json: str, root_schema: int, options_json: str | None) -> str:
        return call(load().expr_interface_dot, repository_json, int(root_schema), options_json)

    def eval_expression(self, expression_json: str, variables_json: str) -> str:
        return call(load().expr_eval_expression, expression_json, variables_json)

    def eval_call(self, schema_json: str, name: str, arguments_json: str) -> str:
        return call(load().expr_eval_call, schema_json, name, arguments_json)

    def eval_rules_check(self, schema_json: str, population_json: str) -> str:
        return call(load().expr_eval_rules_check, schema_json, population_json)

    def eval_population_check(self, schema_json: str, population_json: str) -> str:
        return call(load().expr_eval_population_check, schema_json, population_json)

    def eval_builtin(self, name: str, arguments_json: str) -> str:
        return call(load().expr_eval_builtin, name, arguments_json)

    def schema_compare(self, base_json: str, revised_json: str) -> str:
        return call(load().expr_schema_compare, base_json, revised_json)

    def schema_patch(self, base_json: str, deltas_json: str) -> str:
        return call(load().expr_schema_patch, base_json, deltas_json)

    def set_write(
        self,
        files_json: str,
        out_path: str,
        expressir_version: str | None = None,
        grammar_digest: str | None = None,
    ) -> str:
        return call(
            load().expr_set_write,
            files_json,
            out_path,
            expressir_version,
            grammar_digest,
        )


class _NativeSession:
    """The PyO3 ``Session`` class with the same surface as the ctypes
    session: the native class frees its handle on Drop, so `close` drops
    the reference."""

    def __init__(self, session):
        self._session = session

    def _live(self):
        if self._session is None:
            raise ParseFailed("session is closed")
        return self._session

    def apply_edit(self, start_byte: int, end_byte: int, replacement: str) -> str:
        return _run(self._live().apply_edit, int(start_byte), int(end_byte), replacement)

    def wire(self) -> str:
        return _run(self._live().wire)

    def close(self) -> None:
        self._session = None


class _NativeSet:
    """The PyO3 ``Set`` class with the same surface as the ctypes set:
    the native class frees its handle on Drop, so `close` drops the
    reference."""

    def __init__(self, compiled_set):
        self._set = compiled_set

    def _live(self):
        if self._set is None:
            raise ParseFailed("set is closed")
        return self._set

    def header(self) -> str:
        return _run(self._live().header)

    def digest(self) -> str:
        return _run(self._live().digest)

    def count(self) -> int:
        return int(_run(self._live().count))

    def wire_paths(self) -> str:
        return _run(self._live().wire_paths)

    def matches_sources(self, read_paths_json: str) -> str:
        return _run(self._live().matches_sources, read_paths_json)

    def next(self) -> str:
        return _run(self._live().next)

    def hydrate_one(self, wire_path: str) -> str:
        return _run(self._live().hydrate_one, wire_path)

    def close(self) -> None:
        self._set = None


class _NativeBatchStream:
    """The PyO3 ``BatchStream`` class with the same surface as the ctypes
    stream: the native class frees its handle on Drop, so `close` drops
    the reference (stopping the workers)."""

    def __init__(self, stream):
        self._stream = stream

    def _live(self):
        if self._stream is None:
            raise ParseFailed("batch stream is closed")
        return self._stream

    def next(self) -> str:
        return _run(self._live().next)

    def write_set(
        self,
        out_path: str,
        read_paths_json: str,
        expressir_version: str | None = None,
        grammar_digest: str | None = None,
    ) -> str:
        return _run(
            self._live().write_set,
            out_path,
            read_paths_json,
            expressir_version,
            grammar_digest,
        )

    def close(self) -> None:
        self._stream = None


class _NativeEngine:
    """The PyO3 module — the complete C ABI surface, typed and GIL-free."""

    backend = "pyo3"

    def _get(self, name: str):
        attr = getattr(_pyo3, name, None)
        if attr is None:
            raise ExpressirError(
                f"expressir._native does not export {name!r}: the native extension "
                "does not match this package (rebuild it from the expressir-rs "
                "submodule or reinstall expressir)"
            )
        return attr

    def _call(self, name: str, *args):
        return _run(self._get(name), *args)

    def version(self) -> str:
        return self._call("version")

    def parse_schema(self, source: str) -> str:
        return self._call("parse_schema", source)

    def schema_inventory(self, source: str) -> str:
        return self._call("schema_inventory", source)

    def attach_remarks(self, wire_json: str, source: str, annotations: bool) -> str:
        return self._call("attach_remarks", wire_json, source, annotations)

    def format(self, wire_json: str, no_remarks: bool) -> str:
        return self._call("format", wire_json, no_remarks)

    def format_options(
        self, wire_json: str, no_remarks: bool, keep_untagged_remarks: bool
    ) -> str:
        return self._call(
            "format_options", wire_json, no_remarks, keep_untagged_remarks
        )

    def check(self, wire_json: str, dialect: str | None) -> str:
        return self._call("check", wire_json, dialect)

    def check_sarif(
        self,
        wire_json: str,
        findings_json: str | None,
        options_json: str | None,
        dialect: str | None,
    ) -> str:
        return self._call(
            "check_sarif", wire_json, findings_json, options_json, dialect
        )

    def receipt_canonical(self, value_json: str) -> str:
        return self._call("receipt_canonical", value_json)

    def receipt_digest(self, value_json: str) -> str:
        return self._call("receipt_digest", value_json)

    def receipt_build(self, input_json: str) -> str:
        return self._call("receipt_build", input_json)

    def receipt_signature_bytes(self, receipt_json: str) -> str:
        return self._call("receipt_signature_bytes", receipt_json)

    def receipt_attach_signature(
        self, receipt_json: str, alg: str, value: str
    ) -> str:
        return self._call("receipt_attach_signature", receipt_json, alg, value)

    def receipt_verify(self, receipt_json: str, options_json: str | None) -> str:
        return self._call("receipt_verify", receipt_json, options_json)

    def resolve(self, wire_json: str) -> str:
        return self._call("resolve", wire_json)

    def round_trip_population(self, source: str) -> str:
        return self._call("round_trip_population", source)

    def parse_population(self, source: str) -> str:
        return self._call("parse_population", source)

    def validate_population(self, entities_json: str, source: str) -> str:
        return self._call("validate_population", entities_json, source)

    def scan_ascii(self, source: str, check_remarks: bool) -> str:
        return self._call("scan_ascii", source, check_remarks)

    def diff_population(self, base: str, revised: str) -> str:
        return self._call("diff_population", base, revised)

    def population_wire_json(self, source: str) -> str:
        return self._call("population_wire_json", source)

    def type_population(self, schema_wire: str, schema_index: int, source: str) -> str:
        return self._call("type_population", schema_wire, schema_index, source)

    def validate_population_semantic(self, schema_wire: str, schema_index: int, source: str) -> str:
        return self._call("validate_population_semantic", schema_wire, schema_index, source)

    def coverage(self, wire_json: str, skip_types_json: str) -> str:
        return self._call("coverage", wire_json, skip_types_json)

    def uos_xml(self, population_json: str, schema_json: str, options_json: str) -> str:
        return self._call("uos_xml", population_json, schema_json, options_json)

    def xsd_xml(self, schema_json: str) -> str:
        return self._call("xsd_xml", schema_json)

    def lsp_inventory(self, source: str) -> str:
        return self._call("lsp_inventory", source)

    def lsp_symbols(self, source: str) -> str:
        return self._call("lsp_symbols", source)

    def lsp_rename_edits(self, source: str, path: str) -> str:
        return self._call("lsp_rename_edits", source, path)

    def concat_schema(self, repository_wire: str, root_id: str) -> str:
        return self._call("concat_schema", repository_wire, root_id)

    def flatten_schema(self, repository_wire: str, root_id: str, longform_name: str) -> str:
        return self._call("flatten_schema", repository_wire, root_id, longform_name)

    def parse_population_recovering(self, source: str) -> str:
        return self._call("parse_population_recovering", source)

    def xref(self, schema_source: str, population_source: str) -> str:
        return self._call("xref", schema_source, population_source)

    def scan_remarks(self, source: str, annotations: bool) -> str:
        return self._call("scan_remarks", source, annotations)

    def uos_parse(self, xml: str, schema_json: str) -> str:
        return self._call("uos_parse", xml, schema_json)

    def document_parse(self, xml: str) -> str:
        return self._call("document_parse", xml)

    def json_schema(self, schema_json: str) -> str:
        return self._call("json_schema", schema_json)

    def owl(self, schema_json: str, base_iri: str | None) -> str:
        return self._call("owl", schema_json, base_iri)

    def shacl(
        self,
        schema_json: str,
        base_iri: str | None,
        format: str | None,
        pretty: bool,
    ) -> str:
        return self._call("shacl", schema_json, base_iri, format, pretty)

    def jsonld(self, schema_json: str, base_iri: str | None, pretty: bool) -> str:
        return self._call("jsonld", schema_json, base_iri, pretty)

    def expressg_entity(
        self, wire_json: str, schema: str | None, options_json: str | None
    ) -> str:
        return self._call("expressg_entity", wire_json, schema, options_json)

    def expressg_schema(
        self, wire_json: str, schema: str | None, options_json: str | None
    ) -> str:
        return self._call("expressg_schema", wire_json, schema, options_json)

    def expressg_pages(
        self, wire_json: str, schema: str | None, options_json: str | None
    ) -> str:
        return self._call("expressg_pages", wire_json, schema, options_json)

    def expressg_render(self, document_json: str, options_json: str | None) -> str:
        fn = self._get("expressg_render")
        try:
            return fn(document_json, options_json)
        except RuntimeError as error:
            kind = self._get("expressg_render_error_kind")()
            raise render_error(kind, str(error)) from error

    def interface_dot(self, repository_json: str, root_schema: int, options_json: str | None) -> str:
        return self._call("interface_dot", repository_json, root_schema, options_json)

    def eval_expression(self, expression_json: str, variables_json: str) -> str:
        return self._call("eval_expression", expression_json, variables_json)

    def eval_call(self, schema_json: str, name: str, arguments_json: str) -> str:
        return self._call("eval_call", schema_json, name, arguments_json)

    def eval_rules_check(self, schema_json: str, population_json: str) -> str:
        return self._call("eval_rules_check", schema_json, population_json)

    def eval_population_check(self, schema_json: str, population_json: str) -> str:
        return self._call("eval_population_check", schema_json, population_json)

    def eval_builtin(self, name: str, arguments_json: str) -> str:
        return self._call("eval_builtin", name, arguments_json)

    def schema_compare(self, base_json: str, revised_json: str) -> str:
        return self._call("schema_compare", base_json, revised_json)

    def schema_patch(self, base_json: str, deltas_json: str) -> str:
        return self._call("schema_patch", base_json, deltas_json)

    def set_write(
        self,
        files_json: str,
        out_path: str,
        expressir_version: str | None = None,
        grammar_digest: str | None = None,
    ) -> str:
        return self._call(
            "set_write", files_json, out_path, expressir_version, grammar_digest
        )

    def session(self, source: str) -> _NativeSession:
        return _NativeSession(_run(self._get("Session"), source))

    def open_set(self, path: str) -> _NativeSet:
        return _NativeSet(_run(self._get("Set"), path))

    def batch_stream(self, jobs_json: str, workers: int = 0) -> _NativeBatchStream:
        return _NativeBatchStream(
            _run(self._get("BatchStream"), jobs_json, int(workers))
        )


class _CtypesEngine(_Abi):
    """The C ABI through ctypes: the source-build / pure-wheel path."""

    backend = "ctypes"

    def version(self) -> str:
        return _ctypes_version()

    def session(self, source: str) -> CtypesSession:
        return CtypesSession(source)

    def open_set(self, path: str) -> CtypesSet:
        return CtypesSet(path)

    def batch_stream(self, jobs_json: str, workers: int = 0) -> CtypesBatchStream:
        return CtypesBatchStream(jobs_json, int(workers))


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
