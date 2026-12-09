"""Testavimo ataskaitos ir atsekamumo vartų įrankis (tools/atsekamumas.py)."""

import atsekamumas

CATALOG = {
    "ts": [{"id": "TS-01", "pavadinimas": "Registracija", "ni": ["NI-01"], "langai": []},
           {"id": "TS-02", "pavadinimas": "Paieška", "ni": ["NI-14"], "langai": []}],
    "ta": [
        {"id": "TA-001", "ts": "TS-01", "reikalavimai": ["FR-01", "MSG-02"], "budas": ["I"], "busena": "planuojamas",
         "ivestis": "a", "laukiama": "b"},
        {"id": "TA-002", "ts": "TS-01", "reikalavimai": ["FR-01"], "budas": ["V"], "busena": "planuojamas",
         "ivestis": "a", "laukiama": "b"},
        {"id": "TA-003", "ts": "TS-01", "reikalavimai": ["NFR-76"], "budas": ["E"], "busena": "planuojamas",
         "ivestis": "a", "laukiama": "b"},
        {"id": "TA-004", "ts": "TS-02", "reikalavimai": ["FR-19"], "budas": ["I"], "busena": "neįgyvendinta",
         "ivestis": "a", "laukiama": "b"},
        {"id": "TA-005", "ts": "TS-01", "reikalavimai": ["NFR-48"], "budas": ["P"], "busena": "kitur",
         "ivestis": "a", "laukiama": "b", "pastaba": "performance.yml"},
    ],
    "req": [{"id": "NI-01", "pavadinimas": "Registracija", "busena": "įgyvendinta"},
            {"id": "NI-14", "pavadinimas": "Semantinė paieška", "busena": "neįgyvendinta"},
            {"id": "FR-01", "pavadinimas": "Registracija"}, {"id": "FR-19", "pavadinimas": "Semantinė paieška"},
            {"id": "NFR-25", "pavadinimas": "Versijų valdymas", "rankinis": "Peržiūra"},
            {"id": "NFR-48", "pavadinimas": "Atsako laikas"}, {"id": "NFR-76", "pavadinimas": "Slaptažodžiai"},
            {"id": "UI-27", "pavadinimas": "Prieinamumas", "netaikoma": "Netikrinama"},
            {"id": "MSG-02", "pavadinimas": "Neteisingas el. paštas."}],
}

JUNIT = """<testsuites><testsuite>
<testcase classname="tests.a" name="ok"><properties><property name="ta" value="TA-001"/>
<property name="req" value="FR-01,MSG-02"/></properties></testcase>
<testcase classname="tests.a" name="bad"><properties><property name="ta" value="TA-002"/></properties>
<failure message="x"/></testcase>
<testcase classname="e2e.spec.ts" name="TS-01 Registracija › TA-003 NFR-76: slaptažodis nesaugomas"/>
<testcase classname="tests.a" name="be_zymes"/>
</testsuite></testsuites>"""


def test_report_links_tests_to_cases_and_requirements(tmp_path):
    path = tmp_path / "r.xml"
    path.write_text(JUNIT, encoding="utf-8")
    tests = atsekamumas.read_junit([str(path)])
    assert [t["ta"] for t in tests] == [["TA-001"], ["TA-002"], ["TA-003"], []]
    assert tests[2]["req"] == ["NFR-76"]          # ID iš Playwright testo pavadinimo

    res = atsekamumas.evaluate(CATALOG, tests)
    cases = {r["id"]: r["rezultatas"] for r in res["ta"]}
    assert cases == {"TA-001": "praėjo", "TA-002": "nepraėjo", "TA-003": "praėjo",
                     "TA-004": "neįgyvendinta", "TA-005": "vykdoma kitur"}
    reqs = {r["id"]: r["rezultatas"] for r in res["req"]}
    assert reqs["FR-01"] == "nepraėjo" and reqs["NFR-76"] == "praėjo"
    assert reqs["NI-14"] == "neįgyvendinta" and reqs["NFR-48"] == "vykdoma kitur"
    assert reqs["NFR-25"] == "rankinis" and reqs["UI-27"] == "netaikoma"
    assert reqs["NI-01"] == "nepraėjo"            # NI padengia jos scenarijaus atvejai
    assert res["errors"] == ["Nepraėjo: tests.a::bad"]

    atsekamumas.write_reports(res, tmp_path / "out")
    assert "| TA-001 | TS-01 |" in (tmp_path / "out/3.10.2-atvejai.md").read_text(encoding="utf-8")
    assert "<table>" in (tmp_path / "out/ataskaita.html").read_text(encoding="utf-8")


def test_gate_rejects_unknown_ids_and_requirements_outside_the_case():
    tests = [{"name": "t1", "status": "passed", "ta": ["TA-999"], "req": [], "source": "x"},
             {"name": "t2", "status": "passed", "ta": ["TA-002"], "req": ["MSG-02"], "source": "x"},
             {"name": "t3", "status": "passed", "ta": ["TA-005"], "req": [], "source": "x"}]
    errors = atsekamumas.evaluate(CATALOG, tests)["errors"]
    assert errors[:2] == ["t1: nežinomas atvejis TA-999",
                          "t2: reikalavimo MSG-02 nėra atvejo TA-002 reikalavimuose"]
    assert errors[2].startswith("TA-005: pažymėtas „kitur“, bet jo testas vykdomas šiame workflow")
    assert len(errors) == 3


def test_strict_mode_requires_tests_for_planned_cases():
    res = atsekamumas.evaluate(CATALOG, [], strict=True)
    assert {"TA-001: testas neparašytas", "TA-002: testas neparašytas",
            "TA-003: testas neparašytas"} <= set(res["errors"])
    assert not any("TA-004" in e or "TA-005" in e for e in res["errors"])
    assert atsekamumas.compact(["TA-001", "TA-002", "TA-003", "TA-007"]) == "TA-001–TA-003, TA-007"
