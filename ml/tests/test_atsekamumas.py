"""Atsekamumo vartų įrankis (testavimo plano 4.2 skyrius)."""

import atsekamumas

REQUIREMENTS = [
    {"id": "FR-33", "budas": "V", "busena": "įgyvendinta", "atvejai": ["TA-154"]},
    {"id": "FR-34", "budas": "V+I", "busena": "neįgyvendinta", "atvejai": ["TA-155"]},
    {"id": "NFR-26", "budas": "R", "busena": "įgyvendinta", "atvejai": []},
    {"id": "NFR-13", "budas": "V", "busena": "įgyvendinta", "atvejai": ["TA-204"]},
    {"id": "NFR-18", "budas": "V", "busena": "įgyvendinta", "atvejai": ["TA-200"]},
]

JUNIT = """<testsuites><testsuite>
<testcase classname="tests.a" name="ok"><properties><property name="ta" value="TA-154"/>
<property name="req" value="FR-33"/></properties></testcase>
<testcase classname="tests.a" name="bad"><properties><property name="req" value="NFR-18"/></properties>
<failure message="x"/></testcase>
</testsuite></testsuites>"""


def test_gate_flags_missing_and_failed_tests_but_not_manual_or_unimplemented(tmp_path):
    path = tmp_path / "r.xml"
    path.write_text(JUNIT)
    tests = atsekamumas.read_junit([str(path)])
    assert [t["status"] for t in tests] == ["passed", "failed"]
    rows, problems = atsekamumas.evaluate(REQUIREMENTS, tests)
    results = {r["id"]: r["rezultatas"] for r in rows}
    assert results == {"FR-33": "praėjo", "FR-34": "neįgyvendinta", "NFR-26": "rankinis",
                       "NFR-13": "nėra testo", "NFR-18": "nepraėjo"}
    assert problems == ["NFR-13: nėra testo", "NFR-18: nepraėjo"]
    text = atsekamumas.markdown(rows, problems)
    assert "| FR-33 |" in text and "Vartai nepraeina" in text
