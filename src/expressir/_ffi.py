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
#: (`expr_string_free`). The session handle functions (`expr_session_new` /
#: `expr_session_apply_edit` / `expr_session_wire` / `expr_session_free`)
#: take a handle and are bound separately in `load`.
_ABI_FUNCTIONS = (
    ("expr_parse_schema", (_C_STRING,)),
    ("expr_attach_remarks", (_C_STRING, _C_STRING, _C_INT)),
    ("expr_format", (_C_STRING, _C_INT)),
    ("expr_check", (_C_STRING, _C_STRING)),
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
    ("expr_interface_dot", (_C_STRING, _C_INT, _C_STRING)),
    ("expr_eval_expression", (_C_STRING, _C_STRING)),
    ("expr_eval_call", (_C_STRING, _C_STRING, _C_STRING)),
    ("expr_eval_rules_check", (_C_STRING, _C_STRING)),
    ("expr_eval_population_check", (_C_STRING, _C_STRING)),
    ("expr_eval_builtin", (_C_STRING, _C_STRING)),
    ("expr_schema_compare", (_C_STRING, _C_STRING)),
    ("expr_schema_patch", (_C_STRING, _C_STRING)),
)


class ExpressirError(RuntimeError):
    """The engine reported a hard error (loading, ABI, NULL input)."""


class ParseFailed(ExpressirError):
    """The engine refused the input; `str()` carries the last error."""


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
