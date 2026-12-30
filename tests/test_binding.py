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
