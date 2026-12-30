"""The expressir core surface, one function per engine entry point.

Every tier (rust, C, wasm, python) exposes the same operations over the
model-hash wire JSON and the Part 21 exchange structure; this module is
the python projection. The engine underneath is selected in ``_engine``
(the native PyO3 module when the wheel ships it, the ctypes path
otherwise — both over the same ``expr_*`` C ABI) — the functions here
only turn wires into dicts and lists.
"""

from __future__ import annotations

import json

from ._engine import engine


def _wire(value: dict | list | str) -> str:
    return value if isinstance(value, str) else json.dumps(value)


def parse_schema(source: str) -> dict:
    """Parses an EXPRESS schema into the model-hash wire JSON."""
    return json.loads(engine.parse_schema(source))


def attach_remarks(wire: dict | str, source: str, annotations: bool = False) -> dict:
    """Attaches tagged + untagged remarks to a wire."""
    return json.loads(engine.attach_remarks(_wire(wire), source, annotations))


def format(wire: dict | str, no_remarks: bool = False) -> str:
    """Formats a wire to EXPRESS text."""
    return engine.format(_wire(wire), no_remarks)


def check(wire: dict | str, dialect: str | None = None) -> list:
    """Runs the checker over a wire; returns the findings array."""
    return json.loads(engine.check(_wire(wire), dialect))


def resolve(wire: dict | str) -> dict:
    """Resolves a wire's references in place (#635): fills ``base_path``
    on every reference node. Returns the resolved wire."""
    return json.loads(engine.resolve(_wire(wire)))


def parse_population(source: str) -> dict:
    """Parses an ISO-10303-21 population into its structural inventory."""
    return json.loads(engine.parse_population(source))


def validate_population(entities: list[str], source: str) -> dict:
    """Validates a population's records against an entity inventory."""
    return json.loads(engine.validate_population(json.dumps(list(entities)), source))


def round_trip_population(source: str) -> str:
    """Parses an ISO-10303-21 exchange structure and re-emits it (#642):
    the parse -> write round trip through the full value model."""
    return engine.round_trip_population(source)


def population_wire_json(source: str) -> dict:
    """Serializes an ISO-10303-21 exchange structure to the tagged-value
    JSON wire (#642)."""
    return json.loads(engine.population_wire_json(source))


def diff_population(base: str, revised: str) -> dict:
    """Diffs two ISO-10303-21 exchange structures (#642): the added,
    removed and changed instance ids."""
    return json.loads(engine.diff_population(base, revised))


def type_population(schema_wire: dict | str, schema_index: int, source: str) -> dict:
    """Types a population's instances against a schema wire (ISO 10303-11
    9.2.5, #642). ``schema_index`` selects the schema among the wire's
    schemas (0-based)."""
    return json.loads(
        engine.type_population(_wire(schema_wire), int(schema_index), source)
    )


def validate_population_semantic(
    schema_wire: dict | str, schema_index: int, source: str
) -> dict:
    """Validates a population against a schema wire (ISO 10303-21 clause 12
    semantics, #642). ``schema_index`` selects the schema among the wire's
    schemas (0-based). Returns the notes."""
    return json.loads(
        engine.validate_population_semantic(
            _wire(schema_wire), int(schema_index), source
        )
    )


def scan_ascii(source: str, check_remarks: bool = False) -> list:
    """Scans an EXPRESS source for non-ASCII violations (#643); returns
    the violation rows with replacement suggestions."""
    return json.loads(engine.scan_ascii(source, check_remarks))


def coverage(wire: dict | str, skip_types: list[str] | str | None = None) -> dict:
    """Runs the documentation-coverage engine (#644) over an attached model
    wire; ``skip_types`` is the skip-expression list (e.g. ``"ATTRIBUTE"``,
    ``"TYPE:STRING"``, ``"FUNCTION:INNER"``)."""
    skip_json = "[]" if skip_types is None else _wire(skip_types)
    return json.loads(engine.coverage(_wire(wire), skip_json))


def lsp_inventory(source: str) -> dict:
    """The LSP navigation inventory (#646): declarations + resolved
    references in one native pass."""
    return json.loads(engine.lsp_inventory(source))


def uos_xml(
    population_wire: dict | str,
    schema_wire: dict | str,
    options: dict | str,
) -> str:
    """Emits the ISO 10303-28 clause 9 uos document (#640) for a population
    wire (see ``population_wire_json``) and a single schema wire
    (e.g. ``parse_schema(...)["schemas"][0]``)."""
    return engine.uos_xml(
        _wire(population_wire), _wire(schema_wire), _wire(options)
    )


def xsd_xml(schema_wire: dict | str) -> str:
    """Emits the XML Schema rendering of a single schema wire (#641)
    (e.g. ``parse_schema(...)["schemas"][0]``)."""
    return engine.xsd_xml(_wire(schema_wire))


def flatten_schema(repository_wire: dict | str, root_id: str, longform_name: str) -> str:
    """Runs the SHTOLO longform over a resolved repository wire (#636).

    The full stage order returns the longform schema wire JSON.
    """
    return engine.flatten_schema(_wire(repository_wire), root_id, longform_name)


def concat_schema(repository_wire: dict | str, root_id: str) -> dict:
    """The interface closure of ``root_id`` over a resolved repository wire
    (#636): ``{"ids": [...], "artifact": "..."}``. The sections embed the
    files the wire names, read from the host filesystem."""
    return json.loads(engine.concat_schema(_wire(repository_wire), root_id))


def xref(schema_source: str, population_source: str) -> str:
    """Renders the eengine-style cross-reference report (--xref parity).

    The report text over an EXPRESS schema and a Part 21 population.
    """
    return engine.xref(schema_source, population_source)


def parse_population_recovering(source: str) -> dict:
    """Parses an ISO-10303-21 population through the recovery envelope (#627).

    The population inventory on well-formed input; the failure
    forensics on malformed input.
    """
    return json.loads(engine.parse_population_recovering(source))


__all__ = [
    "attach_remarks",
    "check",
    "concat_schema",
    "coverage",
    "diff_population",
    "flatten_schema",
    "format",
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
]
