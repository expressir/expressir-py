"""The C ABI binding tests: load, version, and the engine surfaces.

The cdylib is built by CI from the expressir-rs submodule; locally
point EXPRESSIR_CDYLIB at it. Tests skip with the load error message
when the engine is absent. The suite runs on both engine paths (the
native PyO3 module and the ctypes C ABI) — every surface here is
exercised on both.
"""

import base64
import hashlib
import json
import os
import pathlib
import tempfile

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


def test_schema_inventory_returns_the_compact_declaration_view():
    inventory = expressir.schema_inventory(SCHEMA)
    assert inventory == [
        {"name": "demo", "entities": [{"name": "e", "attributes": ["a"]}]}
    ]
    with pytest.raises(ExpressirError):
        expressir.schema_inventory("not express at all")


def test_attach_format_round_trip():
    wire = expressir.parse_schema(SCHEMA)
    attached = expressir.attach_remarks(wire, SCHEMA)
    text = expressir.format(attached)
    assert "SCHEMA demo;" in text
    stripped = expressir.format(attached, no_remarks=True)
    assert "END_ENTITY;" in stripped


def test_format_options_keep_untagged_remarks():
    source = (
        "SCHEMA inline_probe;\n"
        "USE FROM other_schema; -- ISO/TS 10303-1001\n"
        "ENTITY point;\n"
        "  x : REAL; -- the abscissa\n"
        "  y : REAL;\n"
        "END_ENTITY;\n"
        "END_SCHEMA;\n"
    )
    attached = expressir.attach_remarks(expressir.parse_schema(source), source)

    # no_remarks + keep_untagged_remarks keeps the source's untagged remarks.
    plain = expressir.format_options(
        attached, no_remarks=True, keep_untagged_remarks=True
    )
    assert "-- ISO/TS 10303-1001" in plain
    assert "-- the abscissa" in plain
    assert plain == expressir.format_options(attached, True, True)

    # Without the keep flag the plain form strips untagged remarks and
    # equals format(wire, no_remarks=True).
    stripped = expressir.format_options(attached, no_remarks=True)
    assert "-- the abscissa" not in stripped
    assert stripped == expressir.format(attached, no_remarks=True)

    # With no_remarks off the keep flag is inert and matches format.
    with_remarks = expressir.format_options(attached, keep_untagged_remarks=True)
    assert with_remarks == expressir.format(attached)

    with pytest.raises(ExpressirError):
        expressir.format_options("not json", no_remarks=True)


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


def _set_entry(wire_path: str, source: str) -> dict:
    return {
        "wire_path": wire_path,
        "source_sha": hashlib.sha256(source.encode("utf-8")).hexdigest(),
        "wire_json": json.dumps(expressir.parse_schema(source)),
    }


def test_set_write_and_set_reader_round_trip(tmp_path):
    source_a = "SCHEMA alpha;\nENTITY a;\nEND_ENTITY;\nEND_SCHEMA;\n"
    source_b = "SCHEMA beta;\nENTITY b;\nEND_ENTITY;\nEND_SCHEMA;\n"
    path_a = tmp_path / "alpha.exp"
    path_b = tmp_path / "beta.exp"
    path_a.write_text(source_a)
    path_b.write_text(source_b)
    wire_a = expressir.parse_schema(source_a)
    wire_b = expressir.parse_schema(source_b)
    files = [
        _set_entry("alpha.exp", source_a),
        _set_entry("beta.exp", source_b),
    ]
    artifact = tmp_path / "set.exscs"

    header = expressir.set_write(files, str(artifact))
    assert header["magic"] == "EXSCS1"
    assert header["format_version"] == 1
    assert header["expressir_version"] == expressir.engine_version()
    assert header["grammar_digest"]
    assert header["count"] == 2
    assert len(header["set_digest"]) == 64

    # The entries may also be passed as the JSON text; explicit identity
    # overrides ride the header and the set digest is content-only.
    custom = expressir.set_write(
        json.dumps(files),
        str(tmp_path / "custom.exscs"),
        expressir_version="2.5.32-ffi",
        grammar_digest="grammar-ffi",
    )
    assert custom["expressir_version"] == "2.5.32-ffi"
    assert custom["grammar_digest"] == "grammar-ffi"
    assert custom["set_digest"] == header["set_digest"]

    with expressir.Set(str(artifact)) as reader:
        assert reader.header() == header
        assert reader.digest() == header["set_digest"]
        assert reader.count() == 2
        assert reader.wire_paths() == ["alpha.exp", "beta.exp"]

        one = reader.hydrate_one("beta.exp")
        assert one == {"wire_path": "beta.exp", "wire": wire_b}
        with pytest.raises(ExpressirError):
            reader.hydrate_one("gamma.exp")

        assert reader.next() == {"wire_path": "alpha.exp", "wire": wire_a}
        assert reader.next() == {"wire_path": "beta.exp", "wire": wire_b}
        assert reader.next() is None
        assert reader.next() is None

        read_paths = {"alpha.exp": str(path_a), "beta.exp": str(path_b)}
        assert reader.matches_sources(read_paths) is True
        assert reader.matches_sources(json.dumps(read_paths)) is True

        path_a.write_text(source_a + "(* edited *)\n")
        assert reader.matches_sources(read_paths) is False
        assert reader.matches_sources({"alpha.exp": str(path_a)}) is None
        assert (
            reader.matches_sources({"alpha.exp": str(path_a), "beta.exp": 7})
            is None
        )
        with pytest.raises(ExpressirError):
            reader.matches_sources("not json")
        with pytest.raises(ExpressirError):
            reader.matches_sources("[]")

    with pytest.raises(ExpressirError):
        reader.header()
    with pytest.raises(ExpressirError):
        reader.next()


def test_set_write_and_open_errors(tmp_path):
    artifact = tmp_path / "set.exscs"
    with pytest.raises(ExpressirError):
        expressir.set_write("not json", str(artifact))
    with pytest.raises(ExpressirError):
        expressir.set_write([{"wire_path": "a.exp"}], str(artifact))
    with pytest.raises(ExpressirError):
        expressir.set_write([], str(tmp_path / "no-such-dir" / "set.exscs"))
    with pytest.raises(ExpressirError):
        expressir.Set(str(tmp_path / "missing.exscs"))
    junk = tmp_path / "junk.exscs"
    junk.write_bytes(b"not a compiled set")
    with pytest.raises(ExpressirError):
        expressir.Set(str(junk))


def test_batch_stream_compiles_jobs_and_writes_a_set(tmp_path):
    source_a = "SCHEMA alpha;\nENTITY a;\nEND_ENTITY;\nEND_SCHEMA;\n"
    source_b = "SCHEMA beta;\nENTITY b;\nEND_ENTITY;\nEND_SCHEMA;\n"
    path_a = tmp_path / "alpha.exp"
    path_b = tmp_path / "beta.exp"
    path_a.write_text(source_a)
    path_b.write_text(source_b)

    # Job order beta-then-alpha: the artifact follows job order
    # regardless of which worker finishes first. Each compiled wire is
    # stamped with its job's wire_path as the ExpFile path.
    jobs = [[str(path_b), "beta.exp"], [str(path_a), "alpha.exp"]]
    artifact = tmp_path / "batch.exscs"
    seen = {}
    with expressir.BatchStream(jobs, workers=2) as stream:
        outcomes = []
        while (outcome := stream.next()) is not None:
            outcomes.append(outcome)
            seen[outcome["wire_path"]] = outcome
        assert [outcome["ok"] for outcome in outcomes] == [True, True]
        assert seen["alpha.exp"]["wire"]["schemas"][0]["id"] == "alpha"
        assert seen["beta.exp"]["wire"]["schemas"][0]["id"] == "beta"
        assert seen["alpha.exp"]["wire"]["path"] == "alpha.exp"
        assert seen["beta.exp"]["wire"]["path"] == "beta.exp"
        assert stream.next() is None

        read_paths = {"alpha.exp": str(path_a), "beta.exp": str(path_b)}
        header = stream.write_set(str(artifact), read_paths)
        assert header["magic"] == "EXSCS1"
        assert header["count"] == 2
        assert header["expressir_version"] == expressir.engine_version()
        assert header["grammar_digest"]

        custom = stream.write_set(
            str(tmp_path / "batch-custom.exscs"),
            json.dumps(read_paths),
            expressir_version="batch-test",
            grammar_digest="grammar-test",
        )
        assert custom["expressir_version"] == "batch-test"
        assert custom["grammar_digest"] == "grammar-test"
        assert custom["count"] == 2
        assert custom["set_digest"] == header["set_digest"]

        with pytest.raises(ExpressirError):
            stream.write_set(str(tmp_path / "partial.exscs"), {})
        with pytest.raises(ExpressirError):
            stream.write_set(str(tmp_path / "partial.exscs"), "not json")

    with pytest.raises(ExpressirError):
        stream.next()
    with pytest.raises(ExpressirError):
        stream.write_set(str(artifact), {"alpha.exp": str(path_a)})

    with expressir.Set(str(artifact)) as compiled:
        assert compiled.wire_paths() == ["beta.exp", "alpha.exp"]
        assert compiled.next() == {
            "wire_path": "beta.exp",
            "wire": seen["beta.exp"]["wire"],
        }
        assert compiled.next() == {
            "wire_path": "alpha.exp",
            "wire": seen["alpha.exp"]["wire"],
        }
        assert compiled.next() is None


def test_batch_stream_reports_failures_and_writes_only_successes(tmp_path):
    source_a = "SCHEMA alpha;\nENTITY a;\nEND_ENTITY;\nEND_SCHEMA;\n"
    path_a = tmp_path / "alpha.exp"
    path_a.write_text(source_a)
    jobs = [
        ["/nonexistent/missing.exp", "missing.exp"],
        [str(path_a), "alpha.exp"],
    ]
    artifact = tmp_path / "partial.exscs"
    with expressir.BatchStream(json.dumps(jobs), workers=2) as stream:
        outcomes = {}
        while (outcome := stream.next()) is not None:
            outcomes[outcome["wire_path"]] = outcome
        assert outcomes["missing.exp"]["ok"] is False
        assert outcomes["missing.exp"]["error"]
        assert outcomes["alpha.exp"]["ok"] is True
        header = stream.write_set(str(artifact), {"alpha.exp": str(path_a)})
        assert header["count"] == 1

    with expressir.Set(str(artifact)) as compiled:
        assert compiled.wire_paths() == ["alpha.exp"]
        assert compiled.count() == 1
        first = compiled.next()
        assert first["wire_path"] == "alpha.exp"
        assert first["wire"]["schemas"][0]["id"] == "alpha"
        assert first["wire"]["path"] == "alpha.exp"
        assert compiled.next() is None


def test_batch_stream_empty_jobs_drain_and_write_an_empty_set(tmp_path):
    artifact = tmp_path / "empty.exscs"
    with expressir.BatchStream([], workers=0) as stream:
        assert stream.next() is None
        header = stream.write_set(str(artifact), {})
        assert header["magic"] == "EXSCS1"
        assert header["count"] == 0
    with expressir.Set(str(artifact)) as compiled:
        assert compiled.count() == 0
        assert compiled.wire_paths() == []
        assert compiled.next() is None


def test_batch_stream_rejects_malformed_jobs():
    with pytest.raises(ExpressirError):
        expressir.BatchStream("not json")
    with pytest.raises(ExpressirError):
        expressir.BatchStream({"a": 1})
    with pytest.raises(ExpressirError):
        expressir.BatchStream([["only-one"]])


def test_engine_exposes_every_public_operation():
    from expressir import api
    from expressir._engine import engine

    factories = {
        "Session": "session",
        "Set": "open_set",
        "BatchStream": "batch_stream",
    }
    missing = [
        name
        for name in api.__all__
        if not hasattr(engine, factories.get(name, name))
    ]
    assert missing == []


def test_native_module_exports_the_full_engine_surface():
    if BACKEND != "pyo3":
        pytest.skip("ctypes backend: the C ABI is bound in _ffi")
    from expressir import _native
    from expressir.api import __all__ as api_exports

    classes = ("Session", "Set", "BatchStream")
    missing = [
        name
        for name in api_exports
        if name not in classes and not hasattr(_native, name)
    ]
    assert missing == []
    for name in classes:
        assert hasattr(_native, name)
    assert hasattr(_native, "version")


SHACL_FIXTURES = (
    "annex_h_schema",
    "battery_passport",
    "constructs",
    "cross_schema_use",
    "ifc_sample",
    "managed_model_sample",
)
SHACL_CUSTOM_BASE = "https://example.org/x#"


def test_shacl_and_jsonld_match_the_ruby_canonical_fixtures():
    """Byte-identical SHACL Turtle/JSON-LD and JSON-LD context against
    the Ruby canonical bytes on the shared fixtures (the vertical
    profile schemas, Annex H, a construct-rich schema and a
    cross-schema USE/REFERENCE pair)."""
    fixtures = pathlib.Path(__file__).parent / "fixtures" / "shacl"
    for stem in SHACL_FIXTURES:
        source = (fixtures / f"{stem}.exp").read_text()
        wire = expressir.parse_schema(source)
        schema = wire["schemas"][0]
        assert expressir.shacl(wire) == (fixtures / f"{stem}.turtle").read_text(), stem
        assert (
            expressir.shacl(wire, SHACL_CUSTOM_BASE)
            == (fixtures / f"{stem}.custom.turtle").read_text()
        ), stem
        assert (
            expressir.shacl(wire, format="jsonld")
            == (fixtures / f"{stem}.jsonld").read_text()
        ), stem
        assert (
            expressir.shacl(wire, SHACL_CUSTOM_BASE, "jsonld")
            == (fixtures / f"{stem}.custom.jsonld").read_text()
        ), stem
        assert (
            expressir.shacl(wire, SHACL_CUSTOM_BASE, "jsonld", pretty=False)
            == (fixtures / f"{stem}.custom.compact.jsonld").read_text()
        ), stem
        assert (
            expressir.shacl(wire, format="context")
            == (fixtures / f"{stem}.context.json").read_text()
        ), stem
        assert (
            expressir.shacl(wire, SHACL_CUSTOM_BASE, "context")
            == (fixtures / f"{stem}.custom.context.json").read_text()
        ), stem
        assert (
            expressir.shacl(wire, SHACL_CUSTOM_BASE, "context", pretty=False)
            == (fixtures / f"{stem}.custom.context.compact.json").read_text()
        ), stem
        assert (
            expressir.jsonld(wire) == (fixtures / f"{stem}.context.json").read_text()
        ), stem
        if stem != "cross_schema_use":
            # A lone schema node renders the same bytes when there are
            # no sibling schemas to resolve interfaces against.
            assert expressir.shacl(schema) == (fixtures / f"{stem}.turtle").read_text(), stem
            assert (
                expressir.jsonld(schema) == (fixtures / f"{stem}.context.json").read_text()
            ), stem


def test_shacl_resolves_interfaces_over_an_expfile_wire_only():
    source = (
        "SCHEMA user;\n"
        "  USE FROM base;\n"
        "  ENTITY e;\n"
        "    length : measure;\n"
        "  END_ENTITY;\n"
        "END_SCHEMA;\n"
        "SCHEMA base;\n"
        "  TYPE measure = REAL;\n"
        "  END_TYPE;\n"
        "END_SCHEMA;\n"
    )
    wire = expressir.parse_schema(source)
    resolved = expressir.shacl(wire)
    assert "sh:path ex:length ;\n        sh:datatype xsd:double" in resolved
    lone = expressir.shacl(wire["schemas"][0])
    assert "sh:path ex:length ;\n        sh:class ex:measure" in lone


def test_shacl_options_and_errors():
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
    turtle = expressir.shacl(schema)
    assert turtle.startswith("@prefix ex: <https://expressir.org/owl/demo#> .")
    assert "ex:thingShape a sh:NodeShape" in turtle
    assert 'sh:in ( "red" "green" )' in turtle
    custom = expressir.shacl(schema, SHACL_CUSTOM_BASE)
    assert custom.startswith("@prefix ex: <https://example.org/x#> .")
    assert expressir.shacl(schema, format=None) == turtle
    assert expressir.shacl(schema, format="turtle") == turtle
    assert expressir.shacl(schema, format="TURTLE") == turtle

    shapes = json.loads(expressir.shacl(schema, SHACL_CUSTOM_BASE, "jsonld"))
    assert shapes["@context"]["ex"] == SHACL_CUSTOM_BASE
    assert shapes["@graph"][0]["@id"] == "ex:thingShape"
    compact = expressir.shacl(schema, format="jsonld", pretty=False)
    assert "\n" not in compact
    assert json.loads(compact) == json.loads(expressir.shacl(schema, format="jsonld"))

    context = json.loads(expressir.shacl(schema, format="context"))
    assert context["@context"]["@vocab"] == "https://expressir.org/owl/demo#"
    assert context["@context"]["tint"] == "ex:tint"
    assert context["@context"]["red"] == "ex:red"
    assert expressir.jsonld(schema) == expressir.shacl(schema, format="context")
    compact_context = expressir.jsonld(schema, pretty=False)
    assert "\n" not in compact_context
    assert json.loads(compact_context) == context

    with pytest.raises(ExpressirError):
        expressir.shacl(schema, format="yaml")
    with pytest.raises(ExpressirError):
        expressir.shacl("{not json")
    with pytest.raises(ExpressirError):
        expressir.jsonld("{not json")


EXPRESSG_FIXTURES = pathlib.Path(__file__).parent / "fixtures" / "expressg"


def _expressg_source(stem: str) -> str:
    return (EXPRESSG_FIXTURES / f"{stem}.exp").read_text()


def _assert_expressg_golden(actual: str, name: str) -> None:
    assert actual + "\n" == (EXPRESSG_FIXTURES / name).read_text(), name


def _expressg_wire(stem: str, attach: bool = True) -> dict:
    source = _expressg_source(stem)
    wire = expressir.parse_schema(source)
    if attach:
        wire = expressir.attach_remarks(wire, source)
    return wire


def test_expressg_entity_matches_the_ruby_goldens():
    for stem in ("annex_j1", "annex_j2", "annex_j3", "annex_j4"):
        _assert_expressg_golden(
            expressir.expressg_entity(_expressg_wire(stem)), f"{stem}.entity.json"
        )
    for stem in (
        "features",
        "decl",
        "simples",
        "annex_d_branches",
        "annex_d_constraints",
    ):
        _assert_expressg_golden(
            expressir.expressg_entity(_expressg_wire(stem)), f"{stem}.entity.json"
        )

    example = _expressg_wire("j_example1")
    _assert_expressg_golden(
        expressir.expressg_entity(example, "top"), "j_example1.entity.json"
    )
    # A lone schema node wire has no repository scope (the Ruby
    # Schema.from_hash hydration).
    top = next(schema for schema in example["schemas"] if schema["id"] == "top")
    _assert_expressg_golden(
        expressir.expressg_entity(top), "lone_example1_top.entity.json"
    )
    annex = _expressg_wire("annex_j1")
    _assert_expressg_golden(
        expressir.expressg_entity(annex["schemas"][0]), "lone_j1.entity.json"
    )

    simples = _expressg_wire("simples")
    _assert_expressg_golden(
        expressir.expressg_entity(
            simples, options={"title": False, "description": False}
        ),
        "simples.no_title.json",
    )
    _assert_expressg_golden(
        expressir.expressg_entity(
            simples,
            options={"title": "Custom title", "description": "Custom desc"},
        ),
        "simples.custom_title.json",
    )
    # A JSON string wire and a dict wire are equivalent.
    custom = expressir.expressg_entity(
        simples, options='{"title": "Custom title", "description": "Custom desc"}'
    )
    assert custom == expressir.expressg_entity(
        json.dumps(simples),
        options={"title": "Custom title", "description": "Custom desc"},
    )
    document = json.loads(custom)
    assert document["title"] == "Custom title"
    assert "title" not in json.loads(
        expressir.expressg_entity(simples, options={"title": False})
    )


def test_expressg_schema_matches_the_ruby_goldens():
    example = _expressg_wire("j_example1")
    _assert_expressg_golden(
        expressir.expressg_schema(example), "j_example1.schema.json"
    )
    _assert_expressg_golden(
        expressir.expressg_schema(example, "geom"), "j_example1.schema_geom.json"
    )
    _assert_expressg_golden(
        expressir.expressg_schema(
            example, options={"title": False, "description": False}
        ),
        "j_example1.schema_no_text.json",
    )
    top = next(schema for schema in example["schemas"] if schema["id"] == "top")
    _assert_expressg_golden(
        expressir.expressg_schema(top), "lone_example1_top.schema.json"
    )

    _assert_expressg_golden(
        expressir.expressg_schema(_expressg_wire("j_example2")),
        "j_example2.schema.json",
    )
    unloaded = _expressg_wire("schema_unloaded")
    _assert_expressg_golden(
        expressir.expressg_schema(unloaded), "schema_unloaded.json"
    )
    _assert_expressg_golden(
        expressir.expressg_schema(unloaded, options={"graph_id": "custom-graph"}),
        "schema_unloaded.custom_graph.json",
    )


def test_expressg_pages_match_the_ruby_goldens():
    annex = _expressg_wire("annex_j1")
    _assert_expressg_golden(
        expressir.expressg_pages(annex), "annex_j1.pages_default.json"
    )
    _assert_expressg_golden(
        expressir.expressg_pages(annex, options={"max_nodes": 2}),
        "annex_j1.pages_max2.json",
    )
    _assert_expressg_golden(
        expressir.expressg_pages(
            annex, options={"max_nodes": 2, "include_schema_level": True}
        ),
        "annex_j1.pages_max2_schema.json",
    )

    set_theory = _expressg_wire("set_theory_schema")
    _assert_expressg_golden(
        expressir.expressg_pages(set_theory), "set_theory.pages.json"
    )
    _assert_expressg_golden(
        expressir.expressg_pages(_expressg_wire("remark_app"), "app"),
        "pages_schema_remarks.json",
    )
    _assert_expressg_golden(
        expressir.expressg_pages(_expressg_wire("anchors")), "pages_anchors.json"
    )
    _assert_expressg_golden(
        expressir.expressg_pages(_expressg_wire("duplicate")),
        "pages_duplicate_local.json",
    )

    # Plan overrides: "auto" ignores the remarks, "remarks" on a schema
    # with none yields an empty array.
    auto = json.loads(expressir.expressg_pages(set_theory, options={"plan": "auto"}))
    assert len(auto) == 1
    assert auto[0]["graph"]["id"] == "schema-set_theory_schema-page-1"
    assert (
        json.loads(expressir.expressg_pages(annex, options={"plan": "remarks"}))
        == []
    )
    # Without attached remarks the same wire takes the automatic plan.
    unattached = _expressg_wire("set_theory_schema", attach=False)
    auto_docs = json.loads(expressir.expressg_pages(unattached))
    assert len(auto_docs) == 1
    assert auto_docs[0]["graph"]["id"] == "schema-set_theory_schema-page-1"


def test_expressg_options_and_errors():
    for name in (
        "expressg_entity",
        "expressg_schema",
        "expressg_pages",
        "expressg_render",
        "ExpressgRenderError",
        "ExpressgInvalidDocumentError",
        "ExpressgUnavailableError",
        "ExpressgUnsupportedError",
    ):
        assert name in expressir.__all__, name

    wire = _expressg_wire("annex_j1")
    for func in (
        expressir.expressg_entity,
        expressir.expressg_schema,
        expressir.expressg_pages,
    ):
        with pytest.raises(ExpressirError):
            func(wire, "nope")
        with pytest.raises(ExpressirError):
            func("{not json")
        with pytest.raises(ExpressirError):
            func(wire, options="{not json")
    for func in (expressir.expressg_entity, expressir.expressg_schema):
        with pytest.raises(ExpressirError):
            func(wire, options={"title": 5})
    with pytest.raises(ExpressirError):
        expressir.expressg_entity({"schemas": []})
    with pytest.raises(ExpressirError):
        expressir.expressg_pages(wire, options={"max_nodes": -1})
    with pytest.raises(ExpressirError):
        expressir.expressg_pages(wire, options={"include_schema_level": "yes"})
    with pytest.raises(ExpressirError):
        expressir.expressg_pages(wire, options={"plan": "magic"})
    with pytest.raises(ExpressirError):
        expressir.expressg_schema(wire, options={"graph_id": 5})


def test_expressg_render_typed_errors():
    assert issubclass(expressir.ExpressgInvalidDocumentError, expressir.ExpressgRenderError)
    assert issubclass(expressir.ExpressgUnavailableError, expressir.ExpressgRenderError)
    assert issubclass(expressir.ExpressgUnsupportedError, expressir.ExpressgRenderError)
    assert issubclass(expressir.ExpressgRenderError, ExpressirError)

    document = json.loads(expressir.expressg_entity(_expressg_wire("annex_j1")))
    with pytest.raises(expressir.ExpressgInvalidDocumentError, match="not valid JSON"):
        expressir.expressg_render("{")
    with pytest.raises(
        expressir.ExpressgInvalidDocumentError, match="must be a JSON object"
    ):
        expressir.expressg_render("[]")
    with pytest.raises(
        expressir.ExpressgInvalidDocumentError,
        match="renders DIM 0.2 documents only",
    ):
        expressir.expressg_render(
            {
                "dim": "0.1",
                "notation": "express-g",
                "graph": {"id": "g", "children": [], "edges": []},
            }
        )
    with pytest.raises(
        expressir.ExpressgUnavailableError, match="/nonexistent/etassia"
    ):
        expressir.expressg_render(
            document,
            options={"env": {"EXPRESSIR_ETASSIA_BIN": "/nonexistent/etassia"}},
        )
    with tempfile.TemporaryDirectory() as empty:
        with pytest.raises(
            expressir.ExpressgUnavailableError, match="etassia is not available"
        ):
            expressir.expressg_render(
                document, options={"env": {"PATH": empty}}
            )
    with pytest.raises(expressir.ExpressgRenderError, match="options json"):
        expressir.expressg_render(document, options={"env": 5})

    if os.name != "posix":
        return
    with tempfile.TemporaryDirectory() as directory:
        script = pathlib.Path(directory) / "etassia"
        script.write_text("#!/bin/sh\nprintf '%s' '<svg>ok</svg>' > \"$4\"\n")
        script.chmod(0o755)
        env = {"env": {"EXPRESSIR_ETASSIA_BIN": str(script)}}
        assert expressir.expressg_render(document, options=env) == "<svg>ok</svg>"
        assert (
            expressir.expressg_render(json.dumps(document), options=env)
            == "<svg>ok</svg>"
        )

        script.write_text(
            "#!/bin/sh\nprintf '%s\\n' 'unknown field `title`' >&2\nexit 1\n"
        )
        with pytest.raises(
            expressir.ExpressgUnsupportedError,
            match="etassia cannot render DIM 0.2",
        ):
            expressir.expressg_render(document, options=env)

        script.write_text("#!/bin/sh\necho boom >&2\nexit 2\n")
        with pytest.raises(
            expressir.ExpressgRenderError, match="etassia render failed \\(exit 2\\)"
        ):
            expressir.expressg_render(document, options=env)

# --- SARIF 2.1.0 and clause-cited validation receipts (expressir#1102) ---

SARIF_TOOL_VERSION = "2.5.54"


def _wire_with_file(source, path):
    wire = expressir.parse_schema(source)
    wire["schemas"][0]["file"] = path
    return wire


def test_sarif_matches_the_ruby_canonical_fixtures():
    fixtures = pathlib.Path(__file__).parent / "fixtures" / "sarif"
    for stem in ("clean_schema", "constructs", "rich_violations", "unresolved_use"):
        source = (fixtures / f"{stem}.exp").read_text()
        wire = _wire_with_file(source, f"{stem}.exp")
        sources = {f"{stem}.exp": source}
        sarif = expressir.check_sarif(
            wire, tool_version=SARIF_TOOL_VERSION, sources=sources
        )
        assert sarif == (fixtures / f"{stem}.sarif").read_text(), stem
        noded = expressir.check_sarif(
            wire,
            tool_version=SARIF_TOOL_VERSION,
            sources=sources,
            node_regions=True,
        )
        assert noded == (fixtures / f"{stem}.nodes.sarif").read_text(), stem
        # The check() findings render the same document.
        assert (
            expressir.check_sarif(
                wire,
                findings=expressir.check(wire),
                tool_version=SARIF_TOOL_VERSION,
                sources=sources,
            )
            == sarif
        )

    source = (fixtures / "dialect_1994.exp").read_text()
    wire = _wire_with_file(source, "dialect_1994.exp")
    sources = {"dialect_1994.exp": source}
    sarif = expressir.check_sarif(
        wire, dialect="1994", tool_version=SARIF_TOOL_VERSION, sources=sources
    )
    assert sarif == (fixtures / "dialect_1994.1994.sarif").read_text()
    noded = expressir.check_sarif(
        wire,
        dialect="1994",
        tool_version=SARIF_TOOL_VERSION,
        sources=sources,
        node_regions=True,
    )
    assert noded == (fixtures / "dialect_1994.1994.nodes.sarif").read_text()


def test_sarif_options_and_errors():
    source = "SCHEMA demo; USE FROM missing_schema; ENTITY e; x : STRING; END_ENTITY; END_SCHEMA;\n"
    wire = _wire_with_file(source, "demo.exp")
    compact = expressir.check_sarif(
        wire,
        tool_version="9.9.9",
        sources={"demo.exp": source},
        pretty=False,
        node_regions=True,
    )
    assert "\n" not in compact
    doc = json.loads(compact)
    assert doc["runs"][0]["tool"]["driver"]["version"] == "9.9.9"
    assert doc["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["region"][
        "startLine"
    ] == 1
    assert expressir.check_sarif(wire, dialect="1994", pretty=False)
    with pytest.raises(ExpressirError):
        expressir.check_sarif("{not json")
    with pytest.raises(ExpressirError):
        expressir.check_sarif(wire, findings="{not json")


RECEIPT_CASES = (
    ("clean_schema", ["clean_schema"], None),
    ("constructs", ["constructs"], None),
    ("dialect_1994", ["dialect_1994"], "10303-11:1994"),
    ("rich_violations", ["rich_violations"], None),
    ("two_files", ["clean_schema", "unresolved_use"], None),
    ("unresolved_use", ["unresolved_use"], None),
)


def test_receipts_match_the_ruby_canonical_fixtures():
    fixtures = pathlib.Path(__file__).parent / "fixtures" / "receipt"
    for stem, names, dialect in RECEIPT_CASES:
        golden_text = (fixtures / f"{stem}.receipt.json").read_text()
        version = json.loads(golden_text)["tool"]["version"]
        files = [
            {
                "path": f"{name}.exp",
                "source": (fixtures / f"{name}.exp").read_text(),
            }
            for name in names
        ]
        receipt = expressir.receipt_build(
            files, dialect=dialect, tool_version=version
        )
        assert expressir.receipt_canonical(receipt) == golden_text, stem
        report = expressir.receipt_verify(golden_text, files=files)
        assert (
            expressir.receipt_canonical(report)
            == (fixtures / f"{stem}.verify.json").read_text()
        ), stem


def test_receipt_canonical_digest_and_clause_citations():
    assert (
        expressir.receipt_canonical({"b": 1, "a": [{"z": 0, "y": 1}]})
        == '{"a":[{"y":1,"z":0}],"b":1}'
    )
    assert (
        expressir.receipt_digest({"b": 1, "a": 2})
        == hashlib.sha256(b'{"a":2,"b":1}').hexdigest()
    )
    source = "SCHEMA demo;\n  USE FROM missing_schema;\n  ENTITY e; x : STRING; END_ENTITY;\nEND_SCHEMA;\n"
    receipt = expressir.receipt_build(
        [{"path": "demo.exp", "source": source}], tool_version="9.9.9"
    )
    finding = receipt["findings"][0]
    assert finding["id"] == "check_unresolved_ref"
    assert finding["clause"] == "10.2, 12.7.1"
    assert finding["line"] == 2 and finding["column"] == 3
    assert finding["path"] == "demo.exp"
    assert receipt["summary"] == {
        "errors": 2,
        "warnings": 0,
        "notes": 0,
        "total": 2,
        "ok": False,
    }
    assert (
        expressir.receipt_digest({k: v for k, v in receipt.items() if k != "receipt_digest"})
        == receipt["receipt_digest"]
    )
    with pytest.raises(ExpressirError):
        expressir.receipt_canonical("{not json")
    with pytest.raises(ExpressirError):
        expressir.receipt_build([])
    with pytest.raises(ExpressirError):
        expressir.receipt_build(
            [{"path": "demo.exp", "source": source}], dialect="bogus"
        )


def test_receipt_signing_boundary_and_verification_errors():
    fixtures = pathlib.Path(__file__).parent / "fixtures" / "receipt"
    golden_text = (fixtures / "unresolved_use.receipt.json").read_text()
    receipt = json.loads(golden_text)
    files = [
        {
            "path": "unresolved_use.exp",
            "source": (fixtures / "unresolved_use.exp").read_text(),
        }
    ]

    # The signature covers the canonical unsigned receipt.
    assert expressir.receipt_signature_bytes(receipt) == golden_text
    signature = base64.b64encode(bytes(64)).decode()
    signed = expressir.receipt_attach_signature(receipt, signature)
    assert signed["signature"] == {"alg": "ed25519", "value": signature}
    assert expressir.receipt_signature_bytes(signed) == golden_text

    verified = expressir.receipt_verify(signed, files, signature_valid=True)
    assert verified["verified"] is True
    assert verified["checks"]["signature"] == "verified"
    assert verified["checks"]["receipt_digest"] == "ok"
    assert verified["checks"]["findings"] == "match"
    assert verified["checks"]["summary"] == "match"

    rejected = expressir.receipt_verify(signed, files, signature_valid=False)
    assert rejected["verified"] is False
    assert rejected["checks"]["signature"] == "invalid"

    no_key = expressir.receipt_verify(signed, files)
    assert no_key["checks"]["signature"] == "missing_key"

    unsigned = expressir.receipt_verify(golden_text, files, verify_signature=True)
    assert unsigned["checks"]["signature"] == "unsigned"

    missing = expressir.receipt_verify(golden_text)
    assert missing["checks"]["files"][0]["status"] == "missing"
    assert missing["checks"]["findings"] == "skipped"

    tampered = json.loads(golden_text)
    tampered["findings"][0]["message"] = "rewritten"
    report = expressir.receipt_verify(tampered, files)
    assert report["verified"] is False
    assert report["checks"]["receipt_digest"] == "mismatch"
    assert report["checks"]["findings"] == "mismatch"

    with pytest.raises(ExpressirError):
        expressir.receipt_verify("{not json")
    with pytest.raises(ExpressirError):
        expressir.receipt_attach_signature("{not json", signature)
