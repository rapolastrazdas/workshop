"""Atsekamumo lentelė ir vartai (testavimo plano 4.2 skyrius).

    python tools/atsekamumas.py --reikalavimai docs/testavimas/reikalavimai.yml \\
        --junit reports/*.xml --out reports/atsekamumas.md [--vartai]

Surenka JUnit XML testus su „ta“ ir „req“ žymomis (tools/pytest_traceability.py) ir kiekvienam
reikalavimui nustato būseną. Su --vartai grąžina klaidos kodą, jei bent vienas įgyvendintas,
automatiškai tikrinamas reikalavimas neturi praėjusio testo arba kuris nors jo testas nepraėjo.
"""

import argparse
import glob
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path


AUTOMATIC = {"V", "I", "E", "K", "P", "D"}
STATUS_TEXT = {"passed": "praėjo", "failed": "nepraėjo", "skipped": "praleista"}


def read_junit(paths: list[str]) -> list[dict]:
    tests = []
    for path in paths:
        for case in ET.parse(path).getroot().iter("testcase"):
            props = {p.get("name"): p.get("value") for p in case.iter("property")}
            if case.find("failure") is not None or case.find("error") is not None:
                status = "failed"
            elif case.find("skipped") is not None:
                status = "skipped"
            else:
                status = "passed"
            tests.append({
                "name": f"{case.get('classname')}::{case.get('name')}", "status": status,
                "ta": [i for i in props.get("ta", "").split(",") if i],
                "req": [i for i in props.get("req", "").split(",") if i],
            })
    return tests


def evaluate(requirements: list[dict], tests: list[dict]) -> tuple[list[dict], list[str]]:
    by_id = defaultdict(list)
    for test in tests:
        for ident in test["req"] + test["ta"]:
            by_id[ident].append(test)
    rows, problems = [], []
    for req in requirements:
        found = by_id.get(req["id"], [])
        statuses = {t["status"] for t in found}
        method = req.get("budas") or "–"
        implemented = req.get("busena") == "įgyvendinta"
        gated = implemented and set(method.replace(" ", "").split("+")) & AUTOMATIC
        if "failed" in statuses:
            result = "nepraėjo"
        elif "passed" in statuses:
            result = "praėjo"
        elif not implemented:
            result = req.get("busena") or "neparuošta"
        elif not gated:
            result = "rankinis" if "R" in method else "netaikoma"
        else:
            result = "nėra testo"
        if gated and result in {"nepraėjo", "nėra testo"}:
            problems.append(f"{req['id']}: {result}")
        rows.append({**req, "rezultatas": result, "testai": len(found),
                     "praejo": sum(t["status"] == "passed" for t in found)})
    return rows, problems


def markdown(rows: list[dict], problems: list[str]) -> str:
    lines = ["| Reikalavimas | Pavadinimas | Būdas | Atvejai | Testai (praėjo / visi) | Rezultatas |",
             "|---|---|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['id']} | {r.get('pavadinimas', '')} | {r.get('budas') or '–'} | "
                     f"{', '.join(r.get('atvejai') or []) or '–'} | {r['praejo']} / {r['testai']} | "
                     f"{r['rezultatas']} |")
    summary = defaultdict(int)
    for r in rows:
        summary[r["rezultatas"]] += 1
    head = ["## Atsekamumas", "", "Rezultatų suvestinė: " +
            ", ".join(f"{k} – {v}" for k, v in sorted(summary.items())), ""]
    if problems:
        head += ["**Vartai nepraeina:** " + "; ".join(problems), ""]
    return "\n".join(head + lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reikalavimai", required=True)
    parser.add_argument("--junit", nargs="+", required=True)
    parser.add_argument("--out")
    parser.add_argument("--vartai", action="store_true")
    args = parser.parse_args()
    import yaml

    requirements = yaml.safe_load(Path(args.reikalavimai).read_text(encoding="utf-8"))["reikalavimai"]
    paths = [p for pattern in args.junit for p in glob.glob(pattern)]
    if not paths:
        print("Nerasta JUnit failų", file=sys.stderr)
        return 2
    rows, problems = evaluate(requirements, read_junit(paths))
    text = markdown(rows, problems)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 1 if args.vartai and problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
