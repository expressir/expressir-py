"""The C ABI binding tests: load, version, and the engine surfaces.

The cdylib is built by CI from the expressir-rs submodule; locally
point EXPRESSIR_CDYLIB at it. Tests skip with the load error message
when the engine is absent. The suite runs on both engine paths (the
native PyO3 module and the ctypes C ABI) — every surface here is
exercised on both.
"""

import json
import pathlib

import pytest

import expressir
from expressir import BACKEND
from expressir._engine import available
from expressir._ffi import ExpressirError

SCHEMA = (
    "SCHEMA demo;\n"
    "ENTITY e;\n"
    "  a : STRING;\n"
    "  (*\"demo.e\" the note *)\n"
    "END_ENTITY;\n"
    "END_SCHEMA;\n"
)
POPULATION = (
    "ISO-10303-21;\nHEADER;\nFILE_NAME('x');\nENDSEC;\n"
    "DATA;\n#1=E('v');\nENDSEC;\nEND-ISO-10303-21;\n"
)
REF_SCHEMA = (
    "SCHEMA demo;\n"
    "  ENTITY base;\n"
    "  END_ENTITY;\n"
    "  ENTITY sub SUBTYPE OF (base);\n"
    "    name : base;\n"
    "  END_ENTITY;\n"
    "END_SCHEMA;\n"
)


pytestmark = pytest.mark.skipif(
    not available(),
    reason="no engine: build the native module (cargo build --release "
    "--features pyo3 in expressir-rs) or the cdylib (EXPRESSIR_CDYLIB)",
)


def test_engine_version_is_reported():
    assert expressir.engine_version()


def test_engine_backend_is_one_of_the_two_paths():
    assert BACKEND in ("pyo3", "ctypes")


def test_parse_schema_returns_the_model_wire():
    wire = expressir.parse_schema(SCHEMA)
    schema = wire["schemas"][0]
    assert schema["id"] == "demo"
    assert schema["entities"][0]["id"] == "e"


def test_attach_format_round_trip():
    wire = expressir.parse_schema(SCHEMA)
    attached = expressir.attach_remarks(wire, SCHEMA)
    text = expressir.format(attached)
    assert "SCHEMA demo;" in text
    stripped = expressir.format(attached, no_remarks=True)
    assert "END_ENTITY;" in stripped


def test_check_returns_a_findings_array():
    wire = expressir.parse_schema(SCHEMA)
    findings = expressir.check(wire)
    assert isinstance(findings, list)


def test_parse_population_inventory():
    inventory = expressir.parse_population(POPULATION)
    keywords = {record["keyword"] for record in inventory["records"]}
    assert keywords == {"E"}


def test_validate_population_verdict():
    verdict = expressir.validate_population(["E"], POPULATION)
    assert verdict["valid"] is True
    bad = expressir.validate_population(["NotE"], POPULATION)
    assert bad["valid"] is False


def test_parse_failure_raises_with_the_last_error():
    with pytest.raises(ExpressirError):
        expressir.parse_schema("not express at all")


def test_flatten_schema_runs_the_longform():
    repo_wire = {
        "schemas": [
            {
                "id": "mim",
                "file": "/x/mim.exp",
                "interfaces": [
                    {
                        "_class": "Expressir::Model::Declarations::Interface",
                        "kind": "USE",
                        "schema": {
                            "_class": "Expressir::Model::References::SimpleReference",
                            "id": "arm",
                        },
                    }
                ],
            },
            {"id": "arm", "file": "/x/arm.exp", "interfaces": []},
        ]
    }
    longform = expressir.flatten_schema(repo_wire, "mim", "mim_long")
    parsed = json.loads(longform)
    assert parsed["id"] == "mim_long"


def test_parse_population_recovering_envelope():
    ok = expressir.parse_population_recovering(POPULATION)
    assert ok["ok"] is True
    assert ok["population"]["records"][0]["keyword"] == "E"

    junked = POPULATION.replace(
        "ENDSEC;\nEND-ISO-10303-21;",
        "\n#9999=JUNK(%%%);\nENDSEC;\nEND-ISO-10303-21;",
    )
    bad = expressir.parse_population_recovering(junked)
    assert bad["ok"] is False
    assert bad["error"]["offset"] >= 0
    assert bad["consumed_upto"] == bad["error"]["offset"]


def test_xref_renders_the_report():
    schema = (
        "SCHEMA xg;\n"
        "ENTITY base;\n  id : STRING;\nEND_ENTITY;\n"
        "ENTITY product\n  SUBTYPE OF (base);\n  note : STRING;\nEND_ENTITY;\n"
        "ENTITY holder;\n  part : product;\nEND_ENTITY;\n"
        "END_SCHEMA;\n"
    )
    population = (
        "ISO-10303-21;\nHEADER;\nFILE_SCHEMA(('XG'));\nENDSEC;\n"
        "DATA;\n#1=BASE('b1');\n#2=PRODUCT('p1','n');\n#3=HOLDER(#2);\n"
        "ENDSEC;\nEND-ISO-10303-21;\n"
    )
    report = expressir.xref(schema, population)
    assert report.startswith("/* Schemata: XG */")
    assert "BASE.id: 'b1'" in report
    assert "refs: #3<HOLDER>" in report


def test_resolve_fills_base_path():
    wire = expressir.parse_schema(REF_SCHEMA)
    assert "base_path" not in json.dumps(wire)
    resolved = expressir.resolve(wire)
    assert '"base_path": "source.exp.demo.base"' in json.dumps(resolved)


def test_concat_schema_embeds_the_closure(tmp_path):
    arm = tmp_path / "arm.exp"
    mim = tmp_path / "mim.exp"
    arm.write_text("SCHEMA arm;\nEND_SCHEMA;\n")
    mim.write_text("SCHEMA mim;\nUSE FROM arm;\nEND_SCHEMA;\n")
    repo_wire = {
        "schemas": [
            {
                "id": "mim",
                "file": str(mim),
                "interfaces": [
                    {
                        "_class": "Expressir::Model::Declarations::Interface",
                        "kind": "USE",
                        "schema": {
                            "_class": "Expressir::Model::References::SimpleReference",
                            "id": "arm",
                        },
                    }
                ],
            },
            {"id": "arm", "file": str(arm), "interfaces": []},
        ]
    }
    result = expressir.concat_schema(repo_wire, "mim")
    assert result["ids"] == ["arm", "mim"]
    assert "Concatenated File produced by expressir" in result["artifact"]
    assert "SCHEMA arm;" in result["artifact"]
    assert "SCHEMA mim;" in result["artifact"]


def test_scan_ascii_reports_violations_with_replacements():
    assert expressir.scan_ascii(SCHEMA) == []
    rows = expressir.scan_ascii("SCHEMA demo; ENTITY \u00e9; END_ENTITY; END_SCHEMA;")
    assert len(rows) == 1
    assert rows[0]["match_text"] == "\u00e9"
    assert rows[0]["char_details"][0]["replacement"] == '"000000E9"'


def test_lsp_inventory_lists_declarations_and_resolved_references():
    inventory = expressir.lsp_inventory(REF_SCHEMA)
    assert [d["id"] for d in inventory["declarations"]] == [
        "demo",
        "base",
        "sub",
        "name",
    ]
    base = next(d for d in inventory["declarations"] if d["id"] == "base")
    assert base["path"] == "document.exp.demo.base"
    refs = [r for r in inventory["references"] if r["id"] == "base"]
    assert len(refs) >= 2
    assert all(r["base_path"] == base["path"] for r in refs)


def test_round_trip_population_reemits_the_exchange_structure():
    text = expressir.round_trip_population(POPULATION)
    assert text.startswith("ISO-10303-21;")
    assert "#1=E('v');" in text


def test_population_wire_json_is_the_tagged_value_wire():
    wire = expressir.population_wire_json(POPULATION)
    assert [h["keyword"] for h in wire["header"]] == ["FILE_NAME"]
    assert wire["instances"]["1"]["keyword"] == "E"
    assert wire["sections"][0]["instance_ids"] == ["1"]


def test_diff_population_reports_added_removed_changed():
    assert expressir.diff_population(POPULATION, POPULATION) == {
        "added": [],
        "removed": [],
        "changed": [],
    }
    changed = expressir.diff_population(
        POPULATION, POPULATION.replace("E('v')", "E('w')")
    )
    assert changed["changed"] == [1]
    extended = POPULATION.replace(
        "ENDSEC;\nEND-ISO-10303-21;", "#2=E('w');\nENDSEC;\nEND-ISO-10303-21;"
    )
    assert expressir.diff_population(POPULATION, extended)["added"] == [2]
    assert expressir.diff_population(extended, POPULATION)["removed"] == [2]


def test_type_population_types_instances_against_the_schema():
    wire = expressir.parse_schema(SCHEMA)
    report = expressir.type_population(wire, 0, POPULATION)
    assert report == {"results": [{"id": 1, "entities": ["e"], "issues": []}]}


def test_validate_population_semantic_reports_notes():
    wire = expressir.parse_schema(SCHEMA)
    assert expressir.validate_population_semantic(wire, 0, POPULATION) == {
        "notes": []
    }
    bad = expressir.validate_population_semantic(
        wire, 0, POPULATION.replace("E('v')", "NotE('v')")
    )
    assert bad["notes"][0]["id"] == "p21_unknown_entity"
    assert bad["notes"][0]["severity"] == "error"
    assert bad["notes"][0]["instance"] == 1


def test_coverage_reports_documented_rows_over_an_attached_wire():
    attached = expressir.attach_remarks(expressir.parse_schema(SCHEMA), SCHEMA)
    report = expressir.coverage(attached)
    assert report["total"] == 2
    assert report["documented"] == 1
    rows = report["schemas"][0]["rows"]
    assert [(r["type"], r["name"], r["documented"]) for r in rows] == [
        ("ENTITY", "e", True),
        ("ATTRIBUTE", "a", False),
    ]
    skipped = expressir.coverage(attached, ["ATTRIBUTE"])
    assert skipped["total"] == 1
    assert skipped["schemas"][0]["rows"][1]["skipped"] is True


def test_uos_xml_emits_the_clause_9_document():
    wire = expressir.parse_schema(SCHEMA)
    xml = expressir.uos_xml(
        expressir.population_wire_json(POPULATION),
        wire["schemas"][0],
        {
            "id": "uos1",
            "schema_ref": "DEMO",
            "target_namespace": "urn:example",
            "prefix": "u",
        },
    )
    assert xml.startswith('<u:uos id="uos1" express="demo"')
    assert '<u:E id="id1">' in xml
    assert "<A>v</A>" in xml


def test_xsd_xml_renders_a_single_schema_wire():
    schema = expressir.parse_schema(SCHEMA)["schemas"][0]
    xsd = expressir.xsd_xml(schema)
    assert xsd.startswith("<xs:schema ")
    assert '<xs:element name="e" type="e">' in xsd
    assert '<xs:element name="a" type="xs:string">' in xsd


def test_lsp_symbols_lists_declarations():
    source = (
        "SCHEMA demo;\n"
        "  ENTITY base;\n"
        "  END_ENTITY;\n"
        "  ENTITY sub SUBTYPE OF (base);\n"
        "  END_ENTITY;\n"
        "END_SCHEMA;\n"
    )
    symbols = expressir.lsp_symbols(source)
    assert [row["name"] for row in symbols] == ["demo", "base", "sub"]


def test_lsp_rename_edits_covers_declaration_and_references():
    source = (
        "SCHEMA demo;\n"
        "  ENTITY base;\n"
        "  END_ENTITY;\n"
        "  ENTITY sub SUBTYPE OF (base);\n"
        "  END_ENTITY;\n"
        "END_SCHEMA;\n"
    )
    edits = expressir.lsp_rename_edits(source, "document.exp.demo.base")
    assert len(edits) == 2


def test_scan_remarks_returns_remark_units():
    source = (
        "SCHEMA demo;\n"
        "  ENTITY e;\n"
        '    (*"demo.e" the note *)\n'
        "    a : STRING;\n"
        "  END_ENTITY;\n"
        "END_SCHEMA;\n"
        "-- trailing remark\n"
    )
    rows = expressir.scan_remarks(source)
    assert len(rows) == 2
    assert rows[0]["format"] == "embedded"
    assert rows[0]["tag"] == "demo.e"
    assert rows[0]["text"] == "the note"
    assert rows[0]["line"] == 3
    assert rows[0]["position"] == source.find("(*")
    assert rows[0]["end_position"] == source.find("the note *)") + len("the note *)")
    assert rows[1]["format"] == "tail"
    assert rows[1]["tag"] is None
    assert rows[1]["text"] == "trailing remark"
    assert rows[1]["line"] == 7

    annotated = "SCHEMA demo;\n  --- a schema annotation\nEND_SCHEMA;\n"
    assert expressir.scan_remarks(annotated, annotations=True)[0]["format"] == (
        "tail_annotation"
    )
    assert expressir.scan_remarks(annotated)[0]["format"] == "tail"


def test_uos_parse_reads_the_uos_document_against_a_schema_wire():
    source = (
        "SCHEMA demo;\n  ENTITY thing;\n    label : STRING;\n"
        "  END_ENTITY;\nEND_SCHEMA;\n"
    )
    schema = expressir.parse_schema(source)["schemas"][0]
    uos = (
        '<ep:uos id="uos01" express="demo" xmlns:ep="URN:demo">'
        '<ep:thing id="id1"><Label>gadget</Label></ep:thing>'
        "</ep:uos>"
    )
    parsed = expressir.uos_parse(uos, schema)
    assert parsed["instances"][0]["id"] == 1
    assert parsed["instances"][0]["records"][0]["keyword"] == "THING"
    assert parsed["instances"][0]["records"][0]["params"][0] == "gadget"
    with pytest.raises(ExpressirError):
        expressir.uos_parse("<wrong_root/>", schema)


def test_document_parse_reads_the_iso_10303_28_envelope():
    document = (
        "<iso_10303_28>"
        '<express id="x1" schema_name="demo">SCHEMA demo; ENTITY thing; '
        "label : STRING; END_ENTITY; END_SCHEMA;</express>"
        '<uos schema="x1"><thing id="id1"><Label>gadget</Label></thing></uos>'
        "</iso_10303_28>"
    )
    parsed = expressir.document_parse(document)
    assert parsed["express"][0]["id"] == "x1"
    assert parsed["express"][0]["schema_name"] == "demo"
    assert (
        parsed["units"]["x1"]["instances"][0]["records"][0]["keyword"] == "THING"
    )
    with pytest.raises(ExpressirError):
        expressir.document_parse("<wrong_root/>")


def test_json_schema_renders_a_schema_wire():
    source = (
        "SCHEMA demo;\n"
        "  TYPE color = ENUMERATION OF (red, green);\n"
        "  END_TYPE;\n"
        "  ENTITY thing;\n"
        "    label : STRING;\n"
        "    tint : color;\n"
        "  END_ENTITY;\n"
        "END_SCHEMA;\n"
    )
    schema = expressir.parse_schema(source)["schemas"][0]
    document = expressir.json_schema(schema)
    assert document["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert "thing" in document["$defs"]


def test_owl_renders_turtle_with_default_and_explicit_iri():
    source = (
        "SCHEMA demo;\n  TYPE color = ENUMERATION OF (red, green);\n"
        "  END_TYPE;\n  ENTITY thing;\n    label : STRING;\n"
        "  END_ENTITY;\nEND_SCHEMA;\n"
    )
    schema = expressir.parse_schema(source)["schemas"][0]
    turtle = expressir.owl(schema)
    assert "@prefix ex: <https://expressir.org/owl/demo#> ." in turtle
    assert "owl:Ontology" in turtle
    assert "ex:thing" in turtle
    custom = expressir.owl(schema, "https://example.org/x#")
    assert "@prefix ex: <https://example.org/x#> ." in custom


def test_interface_dot_renders_the_dependency_graph():
    source = (
        "SCHEMA base;\n  ENTITY b;\n  END_ENTITY;\nEND_SCHEMA;\n"
        "SCHEMA user_schema;\n  USE FROM base;\n  ENTITY u;\n"
        "  END_ENTITY;\nEND_SCHEMA;\n"
    )
    resolved = expressir.resolve(expressir.parse_schema(source))
    dot = expressir.interface_dot(resolved, 1)
    assert f"//    {expressir.engine_version()}\n" in dot
    assert "edge [color=blue];" in dot
    assert "edge [color=green];" in dot
    assert "user_schema -> base" in dot

    use_only = expressir.interface_dot(
        resolved,
        1,
        {
            "iface": "use",
            "uf_color": "red",
            "rf_color": "orange",
            "depth": 1,
            "prune": [],
            "version": "9.9.9",
        },
    )
    assert "//    9.9.9\n" in use_only
    assert "edge [color=red];" in use_only
    assert "edge [color=orange];" not in use_only
    assert "user_schema -> base" in use_only

    pruned = expressir.interface_dot(resolved, 1, {"prune": ["BASE"]})
    assert "->" not in pruned


def test_eval_expression_evaluates_literals_and_variables():
    literal = {
        "_class": "Expressir::Model::Expressions::BinaryExpression",
        "operator": "ADDITION",
        "operand1": {"_class": "Expressir::Model::Literals::Integer", "value": "3"},
        "operand2": {"_class": "Expressir::Model::Literals::Integer", "value": "4"},
    }
    assert expressir.eval_expression(literal) == 7

    variable = {
        "_class": "Expressir::Model::Expressions::BinaryExpression",
        "operator": "ADDITION",
        "operand1": {
            "_class": "Expressir::Model::References::SimpleReference",
            "id": "x",
        },
        "operand2": {"_class": "Expressir::Model::Literals::Integer", "value": "2"},
    }
    assert expressir.eval_expression(variable, {"x": 5}) == 7
    with pytest.raises(ExpressirError):
        expressir.eval_expression(variable, {})


def test_eval_call_runs_a_schema_function():
    source = (
        "SCHEMA demo;\n"
        "  FUNCTION add(a : INTEGER; b : INTEGER) : INTEGER;\n"
        "    RETURN (a + b);\n"
        "  END_FUNCTION;\n"
        "END_SCHEMA;\n"
    )
    schema = expressir.parse_schema(source)["schemas"][0]
    assert expressir.eval_call(schema, "add", [3, 4]) == 7
    with pytest.raises(ExpressirError):
        expressir.eval_call(schema, "mystery_fn", [1])


def test_eval_rules_check_reports_where_rule_results():
    source = (
        "SCHEMA eval_rules_gate;\n"
        "  ENTITY base;\n"
        "    code : INTEGER;\n"
        "  END_ENTITY;\n"
        "  ENTITY node SUBTYPE OF (base);\n"
        "    label : STRING;\n"
        "  WHERE\n"
        "    named : label <> '';\n"
        "    check_code : code > 0;\n"
        "  END_ENTITY;\n"
        "END_SCHEMA;\n"
    )
    schema = expressir.parse_schema(source)["schemas"][0]
    population = {
        "instances": [
            {
                "id": 1,
                "records": [{"keyword": "NODE", "params": [{"number": "5"}, "a"]}],
            },
            {
                "id": 2,
                "records": [{"keyword": "NODE", "params": [{"number": "0"}, ""]}],
            },
        ]
    }
    checked = expressir.eval_rules_check(schema, population)
    rows = checked["results"]
    assert len(rows) == 4
    assert [(r["instance"], r["rule_id"], r["status"]) for r in rows] == [
        ("#1", "named", "pass"),
        ("#1", "check_code", "pass"),
        ("#2", "named", "fail"),
        ("#2", "check_code", "fail"),
    ]


def test_eval_population_check_reports_unique_and_where_findings():
    source = (
        "SCHEMA pop_demo;\n"
        "  ENTITY base ABSTRACT SUPERTYPE;\n"
        "    code : INTEGER;\n"
        "  END_ENTITY;\n"
        "  ENTITY material SUBTYPE OF (base);\n"
        "    UNIQUE u1 : code;\n"
        "    WHERE nonneg : code >= 0;\n"
        "  END_ENTITY;\n"
        "  ENTITY special SUBTYPE OF (material);\n"
        "  END_ENTITY;\n"
        "  ENTITY document SUBTYPE OF (base);\n"
        "    text : STRING;\n"
        "  END_ENTITY;\n"
        "END_SCHEMA;\n"
    )
    schema = expressir.parse_schema(source)["schemas"][0]
    duplicate = {
        "instances": [
            {"id": 1, "records": [{"keyword": "MATERIAL", "params": [{"number": "9"}]}]},
            {"id": 2, "records": [{"keyword": "SPECIAL", "params": [{"number": "9"}]}]},
        ]
    }
    findings = expressir.eval_population_check(schema, duplicate)["findings"]
    assert findings
    clean = {
        "instances": [
            {"id": 1, "records": [{"keyword": "MATERIAL", "params": [{"number": "5"}]}]},
        ]
    }
    assert expressir.eval_population_check(schema, clean)["findings"] == []


def test_eval_builtin_calls_the_builtin_table():
    assert expressir.eval_builtin("ABS", [-5]) == 5
    assert expressir.eval_builtin("ODD", [7]) == {"logical": "TRUE"}
    with pytest.raises(ExpressirError):
        expressir.eval_builtin("NO_SUCH_BUILTIN", [1])


def test_schema_compare_and_patch_round_trip_the_delta():
    base_source = (
        "SCHEMA demo;\n  ENTITY part;\n    name : STRING;\n"
        "  END_ENTITY;\nEND_SCHEMA;\n"
    )
    revised_source = (
        "SCHEMA demo;\n  ENTITY part;\n    name : STRING;\n    code : INTEGER;\n"
        "  END_ENTITY;\n  ENTITY bundle;\n  END_ENTITY;\nEND_SCHEMA;\n"
    )
    base = expressir.parse_schema(base_source)["schemas"][0]
    revised = expressir.parse_schema(revised_source)["schemas"][0]
    deltas = expressir.schema_compare(base, revised)
    ops = [delta["op"] for delta in deltas["deltas"]]
    assert "added" in ops
    assert '"bundle"' in json.dumps(deltas)
    assert '"code"' in json.dumps(deltas)

    patched = expressir.schema_patch(base, deltas)
    entities = patched["entities"]
    assert any(entity["id"] == "bundle" for entity in entities)
    part = next(entity for entity in entities if entity["id"] == "part")
    assert any(attribute["id"] == "code" for attribute in part["attributes"])


def test_session_wire_and_incremental_edit_match_a_fresh_parse():
    source = (
        "SCHEMA demo;\n  ENTITY e;\n    a : STRING;\n"
        "  END_ENTITY;\nEND_SCHEMA;\n"
    )
    with expressir.Session(source) as session:
        assert session.wire() == expressir.parse_schema(source)

        insert_at = source.find("  END_ENTITY;")
        result = session.apply_edit(insert_at, insert_at, "  b : INTEGER;\n")
        assert result == {"ok": True}
        edited = source[:insert_at] + "  b : INTEGER;\n" + source[insert_at:]
        assert session.wire() == expressir.parse_schema(edited)

        # A broken edit reports ok=false and leaves the session without a
        # tree; the next edit re-seeds from a full parse.
        semi = edited.rfind(";")
        broken = session.apply_edit(semi, semi + 1, "")
        assert broken["ok"] is False
        assert broken["error"]
        with pytest.raises(ExpressirError):
            session.wire()

        repaired = session.apply_edit(semi, semi, ";")
        assert repaired == {"ok": True}
        assert session.wire() == expressir.parse_schema(edited)

        with pytest.raises(ExpressirError):
            session.apply_edit(0, 99_999, "x")
        with pytest.raises(ExpressirError):
            session.apply_edit(4, 2, "x")

    with pytest.raises(ExpressirError):
        session.wire()


def test_session_rejects_unparsable_sources_and_mid_character_spans():
    with pytest.raises(ExpressirError):
        expressir.Session("not express at all")

    source = "SCHEMA demo;\n-- Příliš\nEND_SCHEMA;\n"
    with expressir.Session(source) as session:
        split = source.encode("utf-8").find("ř".encode("utf-8")) + 1
        with pytest.raises(ExpressirError):
            session.apply_edit(split, split + 1, "x")


def test_engine_exposes_every_public_operation():
    from expressir import api
    from expressir._engine import engine

    missing = [
        name
        for name in api.__all__
        if not hasattr(engine, "session" if name == "Session" else name)
    ]
    assert missing == []


def test_native_module_exports_the_full_engine_surface():
    if BACKEND != "pyo3":
        pytest.skip("ctypes backend: the C ABI is bound in _ffi")
    from expressir import _native
    from expressir.api import __all__ as api_exports

    missing = [
        name
        for name in api_exports
        if name != "Session" and not hasattr(_native, name)
    ]
    assert missing == []
    assert hasattr(_native, "Session")
    assert hasattr(_native, "version")
