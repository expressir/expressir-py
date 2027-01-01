"""ctypes binding for the expressir C ABI (libexpressir cdylib).

The C surface is expressir-rs's `expr_*` family (expressir#620): JSON
in, JSON out, NULL on failure with `expr_last_error()` holding the
message, and `expr_string_free` releasing every returned string. Every
entry point the C ABI exports is bound here — the full surface the
wasm and Ruby tiers reach through their own bindings. Nothing here
interprets wires — that is `expressir.api`'s job.
"""

from __future__ import annotations

import ctypes
import os
from pathlib import Path

_LIB_NAMES = (
    "libexpressir.dylib",
    "libexpressir.so",
    "expressir.dll",  # cargo emits no lib prefix on windows
    "libexpressir.dll",
)

_C_STRING = ctypes.c_char_p
_C_INT = ctypes.c_int

#: Every string-in/string-out entry point the C ABI exports (expressir-rs
#: `src/ffi/c_express.rs`): symbol -> argtypes. All return an owned string
#: (`expr_string_free`). The handle functions — the incremental session
#: (`expr_session_*`), the compiled-set reader (`expr_set_*`) and the
#: batch compile (`expr_batch_*`) — take opaque handles and are bound
#: separately in `load`.
_ABI_FUNCTIONS = (
    ("expr_parse_schema", (_C_STRING,)),
    ("expr_schema_inventory", (_C_STRING,)),
    ("expr_attach_remarks", (_C_STRING, _C_STRING, _C_INT)),
    ("expr_format", (_C_STRING, _C_INT)),
    ("expr_format_options", (_C_STRING, _C_INT, _C_INT)),
    ("expr_check", (_C_STRING, _C_STRING)),
    ("expr_check_sarif", (_C_STRING, _C_STRING, _C_STRING, _C_STRING)),
    ("expr_receipt_canonical", (_C_STRING,)),
    ("expr_receipt_digest", (_C_STRING,)),
    ("expr_receipt_build", (_C_STRING,)),
    ("expr_receipt_signature_bytes", (_C_STRING,)),
    ("expr_receipt_attach_signature", (_C_STRING, _C_STRING, _C_STRING)),
    ("expr_receipt_verify", (_C_STRING, _C_STRING)),
    ("expr_resolve", (_C_STRING,)),
    ("expr_round_trip_population", (_C_STRING,)),
    ("expr_parse_population", (_C_STRING,)),
    ("expr_validate_population", (_C_STRING, _C_STRING)),
    ("expr_scan_ascii", (_C_STRING, _C_INT)),
    ("expr_diff_population", (_C_STRING, _C_STRING)),
    ("expr_population_json", (_C_STRING,)),
    ("expr_type_population", (_C_STRING, _C_INT, _C_STRING)),
    ("expr_validate_population_semantic", (_C_STRING, _C_INT, _C_STRING)),
    ("expr_coverage", (_C_STRING, _C_STRING)),
    ("expr_uos_xml", (_C_STRING, _C_STRING, _C_STRING)),
    ("expr_xsd_xml", (_C_STRING,)),
    ("expr_lsp_inventory", (_C_STRING,)),
    ("expr_lsp_symbols", (_C_STRING,)),
    ("expr_lsp_rename_edits", (_C_STRING, _C_STRING)),
    ("expr_concat_schema", (_C_STRING, _C_STRING)),
    ("expr_flatten_schema", (_C_STRING, _C_STRING, _C_STRING)),
    ("expr_parse_population_recovering", (_C_STRING,)),
    ("expr_xref", (_C_STRING, _C_STRING)),
    ("expr_scan_remarks", (_C_STRING, _C_INT)),
    ("expr_uos_parse", (_C_STRING, _C_STRING)),
    ("expr_document_parse", (_C_STRING,)),
    ("expr_json_schema", (_C_STRING,)),
    ("expr_owl", (_C_STRING, _C_STRING)),
    ("expr_shacl", (_C_STRING, _C_STRING, _C_STRING, _C_INT)),
    ("expr_jsonld", (_C_STRING, _C_STRING, _C_INT)),
    ("expr_expressg_entity", (_C_STRING, _C_STRING, _C_STRING)),
    ("expr_expressg_schema", (_C_STRING, _C_STRING, _C_STRING)),
    ("expr_expressg_pages", (_C_STRING, _C_STRING, _C_STRING)),
    ("expr_expressg_render", (_C_STRING, _C_STRING)),
    ("expr_interface_dot", (_C_STRING, _C_INT, _C_STRING)),
    ("expr_eval_expression", (_C_STRING, _C_STRING)),
    ("expr_eval_call", (_C_STRING, _C_STRING, _C_STRING)),
    ("expr_eval_rules_check", (_C_STRING, _C_STRING)),
    ("expr_eval_population_check", (_C_STRING, _C_STRING)),
    ("expr_eval_builtin", (_C_STRING, _C_STRING)),
    ("expr_schema_compare", (_C_STRING, _C_STRING)),
    ("expr_schema_patch", (_C_STRING, _C_STRING)),
    ("expr_set_write", (_C_STRING, _C_STRING, _C_STRING, _C_STRING)),
)


class ExpressirError(RuntimeError):
    """The engine reported a hard error (loading, ABI, NULL input)."""


class ParseFailed(ExpressirError):
    """The engine refused the input; `str()` carries the last error."""


class ExpressgRenderError(ExpressirError):
    """The EXPRESS-G renderer failed (the ruby `Expressg::Renderer::Error`)."""


class ExpressgInvalidDocumentError(ExpressgRenderError):
    """The document is not a DIM 0.2 document (a DIM 0.2 JSON object)."""


class ExpressgUnavailableError(ExpressgRenderError):
    """No etassia executable was found to render the document."""


class ExpressgUnsupportedError(ExpressgRenderError):
    """The etassia engine cannot render DIM 0.2 (it predates DIM 0.2)."""


_RENDER_ERROR_CLASSES = {
    "invalid_document": ExpressgInvalidDocumentError,
    "unavailable": ExpressgUnavailableError,
    "unsupported": ExpressgUnsupportedError,
    "render": ExpressgRenderError,
}


def render_error(kind: str, message: str) -> ExpressgRenderError:
    """Build the typed renderer exception for a C ABI/PyO3 error kind."""
    return _RENDER_ERROR_CLASSES.get(kind, ExpressgRenderError)(message)


def _candidate_paths() -> list[str]:
    candidates: list[str] = []
    env = os.environ.get("EXPRESSIR_CDYLIB")
    if env:
        candidates.append(env)
    # A loaded PyO3 extension IS the same cdylib: bind its exact file so
    # the ctypes calls and the native module share one library image.
    try:
        from . import _native as loaded

        loaded_path = getattr(loaded, "__file__", None)
        if loaded_path:
            candidates.append(loaded_path)
    except ImportError:
        pass
    here = Path(__file__).resolve().parent
    packaged = here / "lib"
    for name in _LIB_NAMES:
        candidates.append(str(packaged / name))
    # The platform wheels ship one cdylib as the PyO3 extension; it
    # exports the same expr_* entry points, so the ctypes path loads it.
    for name in ("_native.abi3.so", "_native.pyd"):
        candidates.append(str(here / name))
    for name in _LIB_NAMES:
        candidates.append(name)  # system loader search
    return candidates


_lib: ctypes.CDLL | None = None
_version: str | None = None


def load() -> ctypes.CDLL:
    """dlopen the cdylib once and bind the entry points."""
    global _lib, _version
    if _lib is not None:
        return _lib

    errors: list[str] = []
    lib: ctypes.CDLL | None = None
    for candidate in _candidate_paths():
        try:
            lib = ctypes.CDLL(candidate)
            break
        except OSError as error:
            errors.append(f"{candidate}: {error}")
    if lib is None:
        raise ExpressirError(
            "libexpressir not found (build it with `cargo build --release` "
            "in expressir-rs and point EXPRESSIR_CDYLIB at the dylib, or "
            "install a wheel that vendors it). Tried:\n  " + "\n  ".join(errors)
        )

    c_char_p = ctypes.c_char_p
    c_void_p = ctypes.c_void_p

    lib.expr_version.argtypes = []
    lib.expr_version.restype = c_char_p
    lib.expr_last_error.argtypes = []
    lib.expr_last_error.restype = c_char_p
    lib.expr_expressg_render_error_kind.argtypes = []
    lib.expr_expressg_render_error_kind.restype = c_char_p
    lib.expr_string_free.argtypes = [c_void_p]
    lib.expr_string_free.restype = None

    for name, argtypes in _ABI_FUNCTIONS:
        fn = getattr(lib, name)
        fn.argtypes = list(argtypes)
        fn.restype = c_void_p

    # The incremental session handle (expressir-rs#294): the constructor
    # returns the opaque handle, the other two return an owned string,
    # and free releases it (NULL and already-freed handles are ignored).
    lib.expr_session_new.argtypes = [c_char_p]
    lib.expr_session_new.restype = c_void_p
    lib.expr_session_apply_edit.argtypes = [c_void_p, ctypes.c_size_t, ctypes.c_size_t, c_char_p]
    lib.expr_session_apply_edit.restype = c_void_p
    lib.expr_session_wire.argtypes = [c_void_p]
    lib.expr_session_wire.restype = c_void_p
    lib.expr_session_free.argtypes = [c_void_p]
    lib.expr_session_free.restype = None

    # The compiled-set reader handle (expressir-rs#301): open returns the
    # opaque handle, the accessors return owned strings (count returns
    # the file count, or -1 with the error slot set), and free releases
    # it (NULL and already-freed handles are ignored).
    lib.expr_set_open.argtypes = [c_char_p]
    lib.expr_set_open.restype = c_void_p
    lib.expr_set_header.argtypes = [c_void_p]
    lib.expr_set_header.restype = c_void_p
    lib.expr_set_digest.argtypes = [c_void_p]
    lib.expr_set_digest.restype = c_void_p
    lib.expr_set_count.argtypes = [c_void_p]
    lib.expr_set_count.restype = ctypes.c_int64
    lib.expr_set_wire_paths.argtypes = [c_void_p]
    lib.expr_set_wire_paths.restype = c_void_p
    lib.expr_set_next.argtypes = [c_void_p]
    lib.expr_set_next.restype = c_void_p
    lib.expr_set_hydrate_one.argtypes = [c_void_p, c_char_p]
    lib.expr_set_hydrate_one.restype = c_void_p
    lib.expr_set_matches_sources.argtypes = [c_void_p, c_char_p]
    lib.expr_set_matches_sources.restype = c_void_p
    lib.expr_set_free.argtypes = [c_void_p]
    lib.expr_set_free.restype = None

    # The batch-compile handle (expressir-rs#301): start returns the
    # opaque handle, next and write_set return owned strings, and free
    # releases it (dropping the receiver stops the workers).
    lib.expr_batch_start.argtypes = [c_char_p, ctypes.c_size_t]
    lib.expr_batch_start.restype = c_void_p
    lib.expr_batch_next.argtypes = [c_void_p]
    lib.expr_batch_next.restype = c_void_p
    lib.expr_batch_write_set.argtypes = [c_void_p, c_char_p, c_char_p, c_char_p, c_char_p]
    lib.expr_batch_write_set.restype = c_void_p
    lib.expr_batch_free.argtypes = [c_void_p]
    lib.expr_batch_free.restype = None

    _lib = lib
    _version = _borrow(lib.expr_version())
    return lib


def _borrow(ptr: int | None) -> str:
    """Copy a returned C string the engine still owns.

    `expr_version` points into static memory and `expr_last_error`
    into a thread-local slot — freeing those is undefined behavior.
    """
    if not ptr:
        return ""
    return ctypes.cast(ptr, ctypes.c_char_p).value.decode("utf-8")


def _take(ptr: int | None) -> str:
    """Copy a returned C string and release it (the expr_* results)."""
    if not ptr:
        raise ExpressirError(_last_error() or "NULL with no error message")
    try:
        return _borrow(ptr)
    finally:
        load().expr_string_free(ptr)


def _last_error() -> str:
    return _borrow(load().expr_last_error())


def call(fn, *args: str | int | None) -> str:
    """Run one expr_* function; NULL means failure."""
    encoded = [a.encode("utf-8") if isinstance(a, str) else a for a in args]
    ptr = fn(*encoded)
    if not ptr:
        raise ParseFailed(_last_error() or f"{fn.__name__ if hasattr(fn, '__name__') else 'expr_*'} returned NULL")
    return _take(ptr)


def render_error_kind() -> str:
    """The typed kind of the last `expr_expressg_render` failure."""
    return _borrow(load().expr_expressg_render_error_kind())


def call_render(fn, *args: str | int | None) -> str:
    """Run `expr_expressg_render`; a NULL raises the typed render error."""
    encoded = [a.encode("utf-8") if isinstance(a, str) else a for a in args]
    ptr = fn(*encoded)
    if not ptr:
        raise render_error(
            render_error_kind(),
            _last_error() or "expr_expressg_render returned NULL",
        )
    return _take(ptr)


def engine_version() -> str:
    load()
    return _version or ""


class CtypesSession:
    """An incremental parse session over the C ABI's opaque handle.

    `apply_edit` and `wire` return the raw JSON strings the engine emits;
    `close` releases the handle with `expr_session_free` (idempotent).
    """

    def __init__(self, source: str):
        self._handle = None
        lib = load()
        handle = lib.expr_session_new(source.encode("utf-8"))
        if not handle:
            raise ParseFailed(_last_error() or "expr_session_new returned NULL")
        self._handle = handle

    def _live_handle(self):
        if self._handle is None:
            raise ParseFailed("session is closed")
        return self._handle

    def apply_edit(self, start_byte: int, end_byte: int, replacement: str) -> str:
        return call(
            load().expr_session_apply_edit,
            self._live_handle(),
            int(start_byte),
            int(end_byte),
            replacement,
        )

    def wire(self) -> str:
        return call(load().expr_session_wire, self._live_handle())

    def close(self) -> None:
        handle, self._handle = self._handle, None
        if handle is not None:
            load().expr_session_free(handle)

    def __del__(self):
        try:
            self.close()
        except Exception:  # best-effort release during interpreter shutdown
            pass


class CtypesSet:
    """A compiled-set artifact reader over the C ABI's opaque handle.

    `header`, `digest`, `wire_paths`, `next`, `hydrate_one` and
    `matches_sources` return the raw JSON/text the engine emits; `count`
    is the file count; `close` releases the handle with `expr_set_free`
    (idempotent).
    """

    def __init__(self, path: str):
        self._handle = None
        lib = load()
        handle = lib.expr_set_open(path.encode("utf-8"))
        if not handle:
            raise ParseFailed(_last_error() or "expr_set_open returned NULL")
        self._handle = handle

    def _live_handle(self):
        if self._handle is None:
            raise ParseFailed("set is closed")
        return self._handle

    def header(self) -> str:
        return call(load().expr_set_header, self._live_handle())

    def digest(self) -> str:
        return call(load().expr_set_digest, self._live_handle())

    def count(self) -> int:
        count = load().expr_set_count(self._live_handle())
        if count < 0:
            raise ParseFailed(_last_error() or "expr_set_count returned -1")
        return int(count)

    def wire_paths(self) -> str:
        return call(load().expr_set_wire_paths, self._live_handle())

    def next(self) -> str:
        return call(load().expr_set_next, self._live_handle())

    def hydrate_one(self, wire_path: str) -> str:
        return call(load().expr_set_hydrate_one, self._live_handle(), wire_path)

    def matches_sources(self, read_paths_json: str) -> str:
        return call(
            load().expr_set_matches_sources, self._live_handle(), read_paths_json
        )

    def close(self) -> None:
        handle, self._handle = self._handle, None
        if handle is not None:
            load().expr_set_free(handle)

    def __del__(self):
        try:
            self.close()
        except Exception:  # best-effort release during interpreter shutdown
            pass


class CtypesBatchStream:
    """A running batch compile over the C ABI's opaque handle.

    `next` and `write_set` return the raw JSON strings the engine emits;
    `close` releases the handle with `expr_batch_free` (idempotent) and
    stops the workers.
    """

    def __init__(self, jobs_json: str, workers: int = 0):
        self._handle = None
        lib = load()
        handle = lib.expr_batch_start(jobs_json.encode("utf-8"), int(workers))
        if not handle:
            raise ParseFailed(_last_error() or "expr_batch_start returned NULL")
        self._handle = handle

    def _live_handle(self):
        if self._handle is None:
            raise ParseFailed("batch stream is closed")
        return self._handle

    def next(self) -> str:
        return call(load().expr_batch_next, self._live_handle())

    def write_set(
        self,
        out_path: str,
        read_paths_json: str,
        expressir_version: str | None = None,
        grammar_digest: str | None = None,
    ) -> str:
        return call(
            load().expr_batch_write_set,
            self._live_handle(),
            out_path,
            read_paths_json,
            expressir_version,
            grammar_digest,
        )

    def close(self) -> None:
        handle, self._handle = self._handle, None
        if handle is not None:
            load().expr_batch_free(handle)

    def __del__(self):
        try:
            self.close()
        except Exception:  # best-effort release during interpreter shutdown
            pass
