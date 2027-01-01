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


def schema_inventory(source: str) -> list:
    """Parses an EXPRESS schema into the compact declaration inventory:
    a list of ``{"name", "entities": [{"name", "attributes": [names]}]}``
    rows (the shape the wasm ``parse_schema`` export returns), without
    building the full model wire."""
    return json.loads(engine.schema_inventory(source))


def attach_remarks(wire: dict | str, source: str, annotations: bool = False) -> dict:
    """Attaches tagged + untagged remarks to a wire."""
    return json.loads(engine.attach_remarks(_wire(wire), source, annotations))


def format(wire: dict | str, no_remarks: bool = False) -> str:
    """Formats a wire to EXPRESS text."""
    return engine.format(_wire(wire), no_remarks)


def format_options(
    wire: dict | str,
    no_remarks: bool = False,
    keep_untagged_remarks: bool = False,
) -> str:
    """Formats a wire to EXPRESS text with the formatter's full flag pair
    (the Ruby ``Core.format_model_hash(wire, no_remarks,
    keep_untagged_remarks)``). ``no_remarks`` strips remarks;
    ``keep_untagged_remarks`` keeps the source's untagged remarks in the
    plain (``no_remarks``) form — it only has an observable effect when
    ``no_remarks`` is set. ``format(wire, no_remarks)`` equals
    ``format_options(wire, no_remarks, False)``."""
    return engine.format_options(_wire(wire), no_remarks, keep_untagged_remarks)


def check(wire: dict | str, dialect: str | None = None) -> list:
    """Runs the checker over a wire; returns the findings array."""
    return json.loads(engine.check(_wire(wire), dialect))


def resolve(wire: dict | str) -> dict:
    """Resolves a wire's references in place (#635): fills ``base_path``
    on every reference node. Returns the resolved wire."""
    return json.loads(engine.resolve(_wire(wire)))


def check_sarif(
    wire: dict | str,
    findings: list | str | None = None,
    dialect: str | None = None,
    *,
    tool_version: str | None = None,
    cwd: str | None = None,
    sources: dict | str | None = None,
    pretty: bool = True,
    node_regions: bool = False,
) -> str:
    """Renders the checker findings over a wire as a SARIF 2.1.0 document
    (the Ruby ``Express::CheckSarif`` / ``validate check --format sarif``).
    ``findings`` None runs the core checker over the wire (``dialect``
    ``"1994"`` or ``"2004"``, like ``check``); otherwise it is the
    ``check(...)`` finding array. ``sources`` maps each schema ``file``
    path to its source text (supplies the regions; the C ABI's
    ``parse_schema`` stamps ``source.exp``, so either pass a wire whose
    schema ``file`` matches the key or use a wire from a path-aware
    caller). ``tool_version`` overrides the driver version; ``cwd`` is
    the artifact-URI base (the Ruby ``Dir.pwd``); ``pretty`` selects
    pretty-printed JSON (the Ruby default); ``node_regions=True`` marks
    the core checker's offending nodes instead of the schema
    declaration. Returns the SARIF JSON text."""
    options: dict = {"pretty": pretty}
    if tool_version is not None:
        options["tool_version"] = tool_version
    if cwd is not None:
        options["cwd"] = cwd
    if sources is not None:
        options["sources"] = json.loads(sources) if isinstance(sources, str) else sources
    if node_regions:
        options["node_regions"] = True
    findings_json = None
    if findings is not None:
        findings_json = findings if isinstance(findings, str) else json.dumps(findings)
    return engine.check_sarif(
        _wire(wire), findings_json, json.dumps(options), dialect
    )


def receipt_canonical(value: dict | list | str) -> str:
    """Canonical JSON of any JSON value (the Ruby
    ``Receipt.generate`` / ``ValidationReceipt.canonical_json``):
    recursively sorted object keys, UTF-8, compact separators. Receipt
    ``receipt_digest`` values and Ed25519 signatures are computed over
    these bytes."""
    return engine.receipt_canonical(_wire(value))


def receipt_digest(value: dict | list | str) -> str:
    """SHA-256 hex of the canonical JSON of ``value`` (the Ruby
    ``ValidationReceipt.digest_for``)."""
    return engine.receipt_digest(_wire(value))


def receipt_build(
    files: list | dict | str,
    *,
    dialect: str | None = None,
    tool_version: str | None = None,
    grammar_digest: str | None = None,
    generated_at: str | None = None,
) -> dict:
    """Builds a clause-cited validation receipt (the Ruby
    ``ValidationReceipt.generate``). ``files`` is a list of
    ``{"path", "source"}`` entries (``path`` is the recorded display
    path) or a ``{path: source}`` mapping. The receipt records the
    clause-cited findings with 1-based line and byte column, the file
    digests, the summary and ``receipt_digest``; the returned dict is
    the parsed canonical receipt (``receipt_canonical(receipt)`` gives
    the exact bytes). ``dialect`` accepts ``"1994"`` / ``"2004"`` or
    the normalized ``"10303-11:1994"`` / ``"10303-11:2004"``.
    ``generated_at`` omitted leaves the receipt deterministic (the
    Ruby ``--no-timestamp`` form). Ed25519 signing is the host's step
    over ``receipt_signature_bytes`` — the engine adds no crypto
    dependency."""
    entries = json.loads(files) if isinstance(files, str) else files
    payload: dict = {"files": entries}
    if dialect is not None:
        payload["dialect"] = dialect
    if tool_version is not None:
        payload["tool_version"] = tool_version
    if grammar_digest is not None:
        payload["grammar_digest"] = grammar_digest
    if generated_at is not None:
        payload["generated_at"] = generated_at
    return json.loads(engine.receipt_build(json.dumps(payload)))


def receipt_signature_bytes(receipt: dict | str) -> str:
    """The exact canonical UTF-8 bytes an Ed25519 signature covers: the
    canonical receipt without ``signature`` (including
    ``receipt_digest``). Sign or verify these bytes with the host's
    crypto library (Python ``cryptography``, etc.)."""
    return engine.receipt_signature_bytes(_wire(receipt))


def receipt_attach_signature(
    receipt: dict | str,
    signature: str,
    alg: str = "ed25519",
) -> dict:
    """Attaches ``{"alg", "value"}`` (``signature`` is the base64
    signature computed over ``receipt_signature_bytes``) and returns
    the signed receipt as a dict (``receipt_canonical(...)`` gives the
    canonical bytes)."""
    return json.loads(
        engine.receipt_attach_signature(_wire(receipt), alg, signature)
    )


def receipt_verify(
    receipt: dict | str,
    files: list | dict | str | None = None,
    *,
    verify_signature: bool = False,
    signature_valid: bool | None = None,
    cwd: str | None = None,
) -> dict:
    """Verifies a receipt (the Ruby ``ValidationReceipt.verify_json``):
    digest, file digests, re-run findings and summary equality, and the
    signature structure. ``files`` supplies the current sources
    (``[{"path", "source"}]`` or ``{path: source}``) matched to the
    recorded paths by basename/order. Ed25519 verification is the
    host's step over ``receipt_signature_bytes``: pass
    ``signature_valid=True/False`` with that verdict; absent leaves a
    signed receipt at the Ruby no-key ``missing_key`` status.
    ``verify_signature=True`` requires a signature to be present.
    Returns ``{"verified", "checks", "errors"}``."""
    options: dict = {}
    if files is not None:
        options["files"] = json.loads(files) if isinstance(files, str) else files
    if verify_signature:
        options["verify_signature"] = True
    if signature_valid is not None:
        options["signature_valid"] = signature_valid
    if cwd is not None:
        options["cwd"] = cwd
    options_json = json.dumps(options) if options else None
    return json.loads(engine.receipt_verify(_wire(receipt), options_json))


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


def lsp_symbols(source: str) -> list:
    """The LSP document-symbol rows (#646): declaration names, kinds,
    ranges and selection ranges in source order."""
    return json.loads(engine.lsp_symbols(source))


def lsp_rename_edits(source: str, path: str) -> list:
    """The LSP rename edit rows (#646) for the declaration at ``path``
    (e.g. ``"document.exp.demo.base"``)."""
    return json.loads(engine.lsp_rename_edits(source, path))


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


def scan_remarks(source: str, annotations: bool = False) -> list:
    """Scans an EXPRESS source for remarks; returns the RemarkUnit rows
    (position, end_position, line, text, tag, format) in source order.
    ``annotations`` enables the EXPRESSdoc ``---`` / ``(**`` forms."""
    return json.loads(engine.scan_remarks(source, annotations))


def uos_parse(xml: str, schema_wire: dict | str) -> dict:
    """Parses a clause 9 uos document against a single schema wire
    (e.g. ``parse_schema(...)["schemas"][0]``) — the ``P28::Uos.parse``
    surface. Returns the population gate encoding."""
    return json.loads(engine.uos_parse(xml, _wire(schema_wire)))


def document_parse(xml: str) -> dict:
    """Parses an iso_10303_28 envelope — the ``P28::Document.parse``
    surface. Returns the express elements, parsed schemas and per-uos
    populations."""
    return json.loads(engine.document_parse(xml))


def json_schema(schema_wire: dict | str) -> dict:
    """Renders a single schema wire (e.g. ``parse_schema(...)["schemas"][0]``)
    as a JSON Schema 2020-12 document."""
    return json.loads(engine.json_schema(_wire(schema_wire)))


def owl(schema_wire: dict | str, base_iri: str | None = None) -> str:
    """Renders a single schema wire as OWL 2 Turtle. ``base_iri`` None
    selects the default ``<https://expressir.org/owl/{id}#>`` IRI."""
    return engine.owl(_wire(schema_wire), base_iri)


def shacl(
    schema_wire: dict | str,
    base_iri: str | None = None,
    format: str | None = "turtle",
    pretty: bool = True,
) -> str:
    """Renders a single schema wire (e.g. ``parse_schema(...)["schemas"][0]``)
    — or an ExpFile wire, whose first schema is rendered with its
    siblings resolving ``USE``/``REFERENCE FROM`` interface items — as a
    SHACL 1.0 shapes graph (the Ruby ``Interop::Shacl``). ``format``
    selects the serialization: ``"turtle"`` (default, the shapes graph
    in Turtle), ``"jsonld"`` (the shapes graph as JSON-LD) or
    ``"context"`` (the JSON-LD ``@context`` document). ``base_iri``
    None selects the default ``<https://expressir.org/owl/{id}#>`` IRI;
    ``pretty`` selects pretty-printed JSON for the JSON formats."""
    return engine.shacl(_wire(schema_wire), base_iri, format, pretty)


def jsonld(
    schema_wire: dict | str,
    base_iri: str | None = None,
    pretty: bool = True,
) -> str:
    """Renders a schema wire as the JSON-LD ``@context`` document (the
    Ruby ``Interop::JsonLd.export`` / ``Interop::Shacl.export_context``).
    ``base_iri`` None selects the default ``<https://expressir.org/owl/{id}#>``
    IRI; ``pretty`` selects pretty-printed JSON."""
    return engine.jsonld(_wire(schema_wire), base_iri, pretty)


def expressg_entity(
    wire: dict | str,
    schema: str | None = None,
    options: dict | str | None = None,
) -> str:
    """Renders a schema wire as an EXPRESS-G Annex D entity-level DIM 0.2
    document (the Ruby ``Expressir::Interop::Expressg.entity_json``) and
    returns the pretty-printed JSON without a trailing newline.

    ``wire`` is an ExpFile/repository wire (e.g.
    ``parse_schema(source)``) or a single schema node; ``schema`` names
    the schema to render (None selects the first). ``options`` is an
    optional object (or JSON string): ``title`` / ``description`` — a
    string, ``False`` to omit the field, or None for the default."""
    options_json = None if options is None else _wire(options)
    return engine.expressg_entity(_wire(wire), schema, options_json)


def expressg_schema(
    wire: dict | str,
    schema: str | None = None,
    options: dict | str | None = None,
) -> str:
    """Renders a schema wire as an EXPRESS-G Annex D schema-level DIM 0.2
    document over the CLI entry set (the selected schema, or every
    schema of the wire, followed by the USE/REFERENCE interface targets
    not loaded in the wire). ``schema`` None selects every schema;
    ``options`` may carry ``title``, ``description`` and ``graph_id``."""
    options_json = None if options is None else _wire(options)
    return engine.expressg_schema(_wire(wire), schema, options_json)


def expressg_pages(
    wire: dict | str,
    schema: str | None = None,
    options: dict | str | None = None,
) -> str:
    """Renders the EXPRESS-G page DIM 0.2 documents of one schema as a
    pretty-printed JSON array. ``options`` may carry ``max_nodes``
    (default 20), ``include_schema_level`` (default False) and ``plan``
    (``"auto"``, ``"remarks"``, or None for the Ruby default: the
    ``__expressg`` remarks when the schema has them, else automatic
    pagination). Explicit plans read the schema's ``__expressg`` remark
    items, so pass a wire with attached remarks
    (``attach_remarks(parse_schema(source), source)``)."""
    options_json = None if options is None else _wire(options)
    return engine.expressg_pages(_wire(wire), schema, options_json)


def expressg_render(
    document: dict | str,
    options: dict | str | None = None,
) -> str:
    """Renders a DIM 0.2 document (a dict or JSON text) to SVG through an
    external etassia executable (the Ruby ``Expressg::Renderer``).

    The document is validated first: malformed JSON, a non-object or a
    ``dim`` other than ``"0.2"`` raises
    ``ExpressgInvalidDocumentError``. The engine is discovered from
    ``EXPRESSIR_ETASSIA_BIN`` then ``etassia`` on PATH and invoked as
    ``etassia render FILE --output OUT``; a missing engine raises
    ``ExpressgUnavailableError``, an engine that predates DIM 0.2
    ``ExpressgUnsupportedError`` and a failed render
    ``ExpressgRenderError`` (the Ruby tier's in-process gem discovery is
    not part of this bridge). ``options`` may carry ``env`` (an object of
    environment overrides, the Ruby ``Renderer.new(env:)`` hash)."""
    options_json = None if options is None else _wire(options)
    return engine.expressg_render(_wire(document), options_json)


def interface_dot(
    repository_wire: dict | str,
    root_schema: int,
    options: dict | str | None = None,
) -> str:
    """Renders the interface dependency GraphViz DOT text over a resolved
    repository wire (``resolve(parse_schema(...))``). ``root_schema`` is
    the root schema's index in ``schemas``. ``options`` is an optional
    object (or JSON string): ``iface`` (``"both"`` | ``"use"`` | ``"ref"``),
    ``uf_color``, ``rf_color``, ``depth``, ``prune`` (schema names) and
    ``version`` (header line)."""
    options_json = None if options is None else _wire(options)
    return engine.interface_dot(_wire(repository_wire), int(root_schema), options_json)


def eval_expression(
    expression: dict | str, variables: dict | str | None = None
) -> object:
    """Evaluates one expression wire node against a JSON variable map
    (``name -> value``); returns the result value."""
    variables_json = "{}" if variables is None else _wire(variables)
    return json.loads(engine.eval_expression(_wire(expression), variables_json))


def eval_call(
    schema_wire: dict | str, name: str, arguments: list | str | None = None
) -> object:
    """Calls a schema function (falling through to the builtin table) by
    name over JSON arguments; returns the result value."""
    arguments_json = "[]" if arguments is None else _wire(arguments)
    return json.loads(engine.eval_call(_wire(schema_wire), name, arguments_json))


def eval_rules_check(schema_wire: dict | str, population: dict | str) -> dict:
    """Checks a population's WHERE rules against a schema wire; returns
    the RuleResult sequence (``{"results": [...]}``). ``population`` is
    the population gate encoding (``{"instances": [...]}``)."""
    return json.loads(
        engine.eval_rules_check(_wire(schema_wire), _wire(population))
    )


def eval_population_check(schema_wire: dict | str, population: dict | str) -> dict:
    """Checks a population at population scale (WHERE rules over the
    subtype hierarchy, UNIQUE rules, global rules); returns
    ``{"findings": [...]}``."""
    return json.loads(
        engine.eval_population_check(_wire(schema_wire), _wire(population))
    )


def eval_builtin(name: str, arguments: list | str | None = None) -> object:
    """Calls one EXPRESS builtin by name over JSON arguments; returns the
    result value."""
    arguments_json = "[]" if arguments is None else _wire(arguments)
    return json.loads(engine.eval_builtin(name, arguments_json))


def schema_compare(base_wire: dict | str, revised_wire: dict | str) -> dict:
    """Compares two schema wires; returns the delta sequence envelope
    (``{"deltas": [...]}``) — the input to ``schema_patch``."""
    return json.loads(
        engine.schema_compare(_wire(base_wire), _wire(revised_wire))
    )


def schema_patch(base_wire: dict | str, deltas: dict | str) -> dict:
    """Applies a ``schema_compare`` delta sequence to a base schema wire;
    returns the revised schema wire."""
    return json.loads(engine.schema_patch(_wire(base_wire), _wire(deltas)))


def set_write(
    files: list | str,
    out_path: str,
    expressir_version: str | None = None,
    grammar_digest: str | None = None,
) -> dict:
    """Writes a compiled-set artifact (``EXSCS1``) from ``{"wire_path",
    "source_sha", "wire_json"}`` entries — ``wire_json`` is the wire JSON
    text. ``expressir_version`` / ``grammar_digest`` None (or empty)
    select the engine's own values. Returns the artifact header
    (``magic``, ``format_version``, ``expressir_version``,
    ``grammar_digest``, ``set_digest``, ``count``)."""
    return json.loads(
        engine.set_write(
            _wire(files), out_path, expressir_version, grammar_digest
        )
    )


class Session:
    """An incremental parse session over one EXPRESS source.

    ``wire()`` returns the model wire JSON ``parse_schema`` returns for
    the current source; ``apply_edit(start_byte, end_byte, replacement)``
    replaces the byte range ``[start_byte, end_byte)`` and re-parses
    incrementally, returning ``{"ok": True}`` or
    ``{"ok": False, "error": "..."}``. A failed edit leaves the session
    without a tree (``wire()`` raises) until a later edit repairs it.
    ``close()`` releases the session; ``Session`` is also a context
    manager.
    """

    def __init__(self, source: str):
        self._session = engine.session(source)

    def apply_edit(self, start_byte: int, end_byte: int, replacement: str) -> dict:
        """Replaces the bytes ``[start_byte, end_byte)`` of the session's
        source with ``replacement`` and re-parses incrementally."""
        return json.loads(
            self._session.apply_edit(int(start_byte), int(end_byte), replacement)
        )

    def wire(self) -> dict:
        """The session's current model wire JSON."""
        return json.loads(self._session.wire())

    def close(self) -> None:
        self._session.close()

    def __enter__(self) -> "Session":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()


class Set:
    """A compiled-set artifact reader (the Ruby ``Expressir::Core::Set``).

    ``Set(path)`` opens an artifact written by ``set_write`` or
    ``BatchStream.write_set``. ``header()`` returns the artifact header
    as a dict; ``digest()`` the bare SHA-256 hex set digest; ``count()``
    the number of compiled files; ``wire_paths()`` the wire paths in
    artifact order; ``next()`` the next ``{"wire_path", "wire"}`` entry
    in artifact order or ``None`` once drained; ``hydrate_one(wire_path)``
    reads one file by wire path without moving the ``next()`` cursor;
    ``matches_sources(read_paths)`` answers whether the artifact still
    matches the sources named in a wire-path -> physical source-path
    mapping (``True`` / ``False``, or ``None`` when a wire path is absent
    from the mapping). ``close()`` releases the reader; ``Set`` is also a
    context manager.
    """

    def __init__(self, path: str):
        self._set = engine.open_set(path)

    def header(self) -> dict:
        return json.loads(self._set.header())

    def digest(self) -> str:
        return self._set.digest()

    def count(self) -> int:
        return self._set.count()

    def wire_paths(self) -> list:
        return json.loads(self._set.wire_paths())

    def next(self) -> dict | None:
        return json.loads(self._set.next())

    def hydrate_one(self, wire_path: str) -> dict:
        return json.loads(self._set.hydrate_one(wire_path))

    def matches_sources(self, read_paths: dict | str) -> bool | None:
        return json.loads(self._set.matches_sources(_wire(read_paths)))

    def close(self) -> None:
        self._set.close()

    def __enter__(self) -> "Set":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()


class BatchStream:
    """A running batch compile over ``[read_path, wire_path]`` jobs.

    ``BatchStream(jobs, workers=0)`` starts the compile (``jobs`` is a
    list of ``[read_path, wire_path]`` pairs or its JSON text; ``workers``
    0 selects the available parallelism). ``next()`` yields the next
    outcome in completion order — ``{"wire_path", "ok": True, "wire"}``
    for a compiled file or ``{"wire_path", "ok": False, "error"}`` for a
    failed one — or ``None`` once the queue has drained. ``write_set(
    out_path, read_paths, expressir_version=None, grammar_digest=None)``
    writes a compiled-set artifact from the retained successful wires in
    job order (``read_paths`` maps each retained wire path to its
    physical source path) and returns the artifact header. ``close()``
    releases the stream and stops the workers; ``BatchStream`` is also a
    context manager.
    """

    def __init__(self, jobs: list | str, workers: int = 0):
        self._stream = engine.batch_stream(_wire(jobs), int(workers))

    def next(self) -> dict | None:
        return json.loads(self._stream.next())

    def write_set(
        self,
        out_path: str,
        read_paths: dict | str,
        expressir_version: str | None = None,
        grammar_digest: str | None = None,
    ) -> dict:
        return json.loads(
            self._stream.write_set(
                out_path,
                _wire(read_paths),
                expressir_version,
                grammar_digest,
            )
        )

    def close(self) -> None:
        self._stream.close()

    def __enter__(self) -> "BatchStream":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()


__all__ = [
    "BatchStream",
    "Session",
    "Set",
    "attach_remarks",
    "check",
    "check_sarif",
    "concat_schema",
    "coverage",
    "diff_population",
    "document_parse",
    "eval_builtin",
    "eval_call",
    "eval_expression",
    "eval_population_check",
    "eval_rules_check",
    "flatten_schema",
    "format",
    "expressg_entity",
    "expressg_pages",
    "expressg_render",
    "expressg_schema",
    "format_options",
    "interface_dot",
    "json_schema",
    "jsonld",
    "lsp_inventory",
    "lsp_rename_edits",
    "lsp_symbols",
    "owl",
    "parse_population",
    "parse_population_recovering",
    "parse_schema",
    "population_wire_json",
    "receipt_attach_signature",
    "receipt_build",
    "receipt_canonical",
    "receipt_digest",
    "receipt_signature_bytes",
    "receipt_verify",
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
]
