"""Testavimo ataskaita ir atsekamumo vartai (ataskaitos 3.10 skyrius).

    python tools/atsekamumas.py --junit "reports/*.xml" --dir reports/ataskaita --vartai [--grieztai]
    python tools/atsekamumas.py --tikrinti          # tik katalogo patikra, be testų rezultatų

Šaltiniai:
  docs/testavimas/scenarijai.yml   – testavimo scenarijai (TS) ir atvejai (TA)
  docs/testavimas/reikalavimai.yml – naudotojų istorijos, FR, NFR, UI, langai (L) ir pranešimai (MSG)
  JUnit XML                        – pytest (žymės ta/req, tools/pytest_traceability.py), vitest ir
                                     Playwright (ID testo pavadinime, pvz., „TA-021 FR-05: …“)

Rezultatai (--dir): suvestine.md (paleidimo santraukai), 3.10.1-scenarijai.md, 3.10.2-atvejai.md,
atsekamumas.md, atvejai.csv, atsekamumas.csv ir ataskaita.html (visos lentelės, kopijuojamos į Word).

Vartai (--vartai) nepraeina, jei: nepraėjo bent vienas testas; teste nurodytas nežinomas atvejis ar
reikalavimas; testo reikalavimas nepriskirtas jo atvejui. Su --grieztai papildomai nepraeina, jei
planuojamas atvejis neturi testo arba visi jo testai praleisti.
"""

import argparse
import csv
import glob
import html
import re
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCENARIJAI = ROOT / "docs/testavimas/scenarijai.yml"
REIKALAVIMAI = ROOT / "docs/testavimas/reikalavimai.yml"

TA_ID = re.compile(r"\bTA-\d{3}\b")
REQ_ID = re.compile(r"\b(?:(?:FR|NFR|UI|MSG|L)-\d{2}|NI-\d{2}(?:\.\d+)?)\b")
METHODS = {"V", "I", "E", "K", "P", "D"}
STATES = {"planuojamas", "neįgyvendinta", "kitur"}
GROUPS = [("NI", "Naudotojų istorijos"), ("FR", "Funkciniai"), ("NFR", "Nefunkciniai"),
          ("UI", "Sąsajos"), ("L", "Langai"), ("MSG", "Pranešimai")]

# Atvejo ir reikalavimo rezultatai (rodomi ataskaitoje)
PASSED, FAILED, SKIPPED = "praėjo", "nepraėjo", "praleista"
NOT_WRITTEN, NOT_IMPLEMENTED, ELSEWHERE = "testas neparašytas", "neįgyvendinta", "vykdoma kitur"
PARTLY, UNTESTED, MANUAL, NA, UNCOVERED = "dalinai", "netestuota", "rankinis", "netaikoma", "nepadengta"


# ---------------------------------------------------------------- duomenys

def load_catalog(scenarijai: Path = SCENARIJAI, reikalavimai: Path = REIKALAVIMAI) -> dict:
    import yaml

    data = yaml.safe_load(Path(scenarijai).read_text(encoding="utf-8"))
    reqs = yaml.safe_load(Path(reikalavimai).read_text(encoding="utf-8"))["reikalavimai"]
    return {"ts": data["scenarijai"], "ta": data["atvejai"], "req": reqs}


def group_of(req_id: str) -> str:
    return req_id.split("-", 1)[0]


def check_catalog(cat: dict) -> tuple[list[str], list[str]]:
    """Katalogo vientisumas: klaidos ir įspėjimai."""
    errors, warnings = [], []
    for kind in ("ts", "ta", "req"):
        dup = [i for i, n in Counter(x["id"] for x in cat[kind]).items() if n > 1]
        errors += [f"Pasikartojantis ID: {i}" for i in dup]
    ts_ids = {t["id"] for t in cat["ts"]}
    req_ids = {r["id"] for r in cat["req"]}
    for ta in cat["ta"]:
        where = ta["id"]
        if not TA_ID.fullmatch(where):
            errors.append(f"{where}: netinkamas atvejo ID")
        if ta.get("ts") not in ts_ids:
            errors.append(f"{where}: nežinomas scenarijus {ta.get('ts')}")
        for r in ta.get("reikalavimai") or []:
            if r not in req_ids:
                errors.append(f"{where}: nežinomas reikalavimas {r}")
        if not ta.get("reikalavimai"):
            errors.append(f"{where}: nenurodyti reikalavimai")
        if not set(ta.get("budas") or []) or not set(ta["budas"]) <= METHODS:
            errors.append(f"{where}: netinkamas būdas {ta.get('budas')}")
        if ta.get("busena") not in STATES:
            errors.append(f"{where}: netinkama būsena {ta.get('busena')}")
    for ts in cat["ts"]:
        for r in (ts.get("ni") or []) + (ts.get("langai") or []):
            if r not in req_ids:
                errors.append(f"{ts['id']}: nežinomas reikalavimas {r}")
        if not any(ta["ts"] == ts["id"] for ta in cat["ta"]):
            warnings.append(f"{ts['id']}: scenarijus neturi atvejų")
    covered = cases_by_requirement(cat)
    for req in cat["req"]:
        if not covered.get(req["id"]) and not req.get("rankinis") and not req.get("netaikoma"):
            warnings.append(f"{req['id']}: reikalavimo netikrina joks atvejis")
    return errors, warnings


def cases_by_requirement(cat: dict) -> dict[str, list[str]]:
    """Reikalavimas -> atvejai. NI ir langus padengia ir jų scenarijų atvejai."""
    result = defaultdict(list)
    ts_cases = defaultdict(list)
    for ta in cat["ta"]:
        ts_cases[ta["ts"]].append(ta["id"])
        for r in ta.get("reikalavimai") or []:
            result[r].append(ta["id"])
    for ts in cat["ts"]:
        for r in (ts.get("ni") or []) + (ts.get("langai") or []):
            result[r] += [c for c in ts_cases[ts["id"]] if c not in result[r]]
    return {k: sorted(v) for k, v in result.items()}


def read_junit(paths: list[str]) -> list[dict]:
    """JUnit testai su atvejų ir reikalavimų ID (iš <properties> arba testo pavadinimo)."""
    tests = []
    for path in paths:
        for case in ET.parse(path).getroot().iter("testcase"):
            props = defaultdict(list)
            for p in case.iter("property"):
                props[p.get("name")] += [i for i in (p.get("value") or "").split(",") if i]
            name = case.get("name") or ""
            ta = props.get("ta") or TA_ID.findall(name)
            req = props.get("req") or ([] if props.get("ta") else REQ_ID.findall(name))
            if case.find("failure") is not None or case.find("error") is not None:
                status = "failed"
            elif case.find("skipped") is not None:
                status = "skipped"
            else:
                status = "passed"
            tests.append({"name": f"{case.get('classname') or Path(path).stem}::{name}",
                          "status": status, "ta": sorted(set(ta)), "req": sorted(set(req)),
                          "source": Path(path).name})
    return tests


# ---------------------------------------------------------------- vertinimas

def evaluate(cat: dict, tests: list[dict], strict: bool = False) -> dict:
    errors, warnings = check_catalog(cat)
    ta_by = {t["id"]: t for t in cat["ta"]}
    req_ids = {r["id"] for r in cat["req"]}
    tests_by_ta = defaultdict(list)

    for test in tests:
        if test["status"] == "failed":
            errors.append(f"Nepraėjo: {test['name']}")
        for t in test["ta"]:
            if t not in ta_by:
                errors.append(f"{test['name']}: nežinomas atvejis {t}")
                continue
            tests_by_ta[t].append(test)
        for r in test["req"]:
            if r not in req_ids:
                errors.append(f"{test['name']}: nežinomas reikalavimas {r}")
        known = [ta_by[t] for t in test["ta"] if t in ta_by]
        if known:
            allowed = {r for ta in known for r in ta.get("reikalavimai") or []}
            for r in test["req"]:
                if r in req_ids and r not in allowed:
                    errors.append(f"{test['name']}: reikalavimo {r} nėra atvejo "
                                  f"{', '.join(t['id'] for t in known)} reikalavimuose")

    ta_rows = []
    for ta in cat["ta"]:
        found = tests_by_ta.get(ta["id"], [])
        statuses = {t["status"] for t in found}
        if "failed" in statuses:
            result = FAILED
        elif "passed" in statuses:
            result = PASSED
        elif statuses:
            result = SKIPPED
        elif ta["busena"] == "neįgyvendinta":
            result = NOT_IMPLEMENTED
        elif ta["busena"] == "kitur":
            result = ELSEWHERE
        else:
            result = NOT_WRITTEN
        if found and ta["busena"] == "kitur":
            errors.append(f"{ta['id']}: pažymėtas „kitur“, bet jo testas vykdomas šiame workflow – "
                          f"žymė uždėta ne tam testui arba pakeisk būseną į „planuojamas“")
        if found and ta["busena"] == "neįgyvendinta":
            warnings.append(f"{ta['id']}: pažymėtas „neįgyvendinta“, bet turi testą – pakeisk į „planuojamas“")
        if strict and ta["busena"] == "planuojamas" and result in {NOT_WRITTEN, SKIPPED}:
            errors.append(f"{ta['id']}: {result}")
        ta_rows.append({**ta, "rezultatas": result, "testai": [t["name"] for t in found],
                        "praejo": sum(t["status"] == "passed" for t in found)})

    ta_result = {r["id"]: r["rezultatas"] for r in ta_rows}
    by_req = cases_by_requirement(cat)
    req_rows = []
    for req in cat["req"]:
        cases = by_req.get(req["id"], [])
        results = [ta_result[c] for c in cases]
        active = [r for r in results if r not in {NOT_IMPLEMENTED, ELSEWHERE}]
        if req.get("netaikoma"):
            result = NA
        elif FAILED in results:
            result = FAILED
        elif active and all(r == PASSED for r in active):
            numbered_criterion = req["id"].startswith("NI-") and "." in req["id"]
            result = PARTLY if numbered_criterion and NOT_IMPLEMENTED in results else PASSED
        elif PASSED in active:
            result = PARTLY
        elif active:
            result = UNTESTED
        elif results and all(r == NOT_IMPLEMENTED for r in results):
            result = NOT_IMPLEMENTED
        elif results:
            result = ELSEWHERE if ELSEWHERE in results and NOT_IMPLEMENTED not in results else NOT_IMPLEMENTED
        elif req.get("rankinis"):
            result = MANUAL
        else:
            result = UNCOVERED
        if req.get("rankinis") and result not in {MANUAL, NA}:
            result += " + rankinis"
        if strict and result == UNCOVERED:
            errors.append(f"{req['id']}: {UNCOVERED}")
        req_rows.append({**req, "atvejai": cases, "rezultatas": result})

    ts_rows = []
    for ts in cat["ts"]:
        mine = [r for r in ta_rows if r["ts"] == ts["id"]]
        ts_rows.append({**ts, "atvejai": len(mine), "praejo": sum(r["rezultatas"] == PASSED for r in mine),
                        "nepraejo": sum(r["rezultatas"] == FAILED for r in mine),
                        "neigyvendinta": sum(r["rezultatas"] == NOT_IMPLEMENTED for r in mine)})

    untagged = [t["name"] for t in tests if not t["ta"]]
    not_written = [r["id"] for r in ta_rows if r["rezultatas"] == NOT_WRITTEN]
    if not strict and not_written:
        warnings.append(f"Neparašyti planuojamų atvejų testai ({len(not_written)}): {compact(not_written)}")
    if untagged:
        warnings.append(f"Testai be atvejo žymės: {len(untagged)} (į atsekamumą neįskaičiuoti)")
    return {"ta": ta_rows, "req": req_rows, "ts": ts_rows, "errors": errors, "warnings": warnings,
            "tests": len(tests), "untagged": untagged}


def compact(ids: list[str]) -> str:
    """TA-001, TA-002, TA-003, TA-005 -> TA-001–TA-003, TA-005"""
    nums = sorted(int(i[3:]) for i in ids)
    parts, start = [], None
    for i, n in enumerate(nums):
        if start is None:
            start = n
        if i + 1 == len(nums) or nums[i + 1] != n + 1:
            parts.append(f"TA-{start:03d}" if start == n else f"TA-{start:03d}–TA-{n:03d}")
            start = None
    return ", ".join(parts)


# ---------------------------------------------------------------- lentelės

def tables(res: dict) -> dict[str, tuple[list[str], list[list[str]]]]:
    ts = (["TS", "Pavadinimas", "Užduotys", "Naudotojų istorijos", "Prielaidos", "Pagrindinė eiga",
           "Tikrinamos alternatyvos", "Atvejai (praėjo / visi)"],
          [[t["id"], t["pavadinimas"], ", ".join(t.get("uzduotys") or []) or "–",
            ", ".join(t.get("ni") or []) or "–", t.get("prielaidos") or "", t.get("eiga") or "",
            t.get("alternatyvos") or "", f"{t['praejo']} / {t['atvejai']}"] for t in res["ts"]])
    ta = (["TA", "TS", "Reikalavimai", "Įvestis ir veiksmai", "Laukiamas rezultatas", "Būdas", "Rezultatas"],
          [[r["id"], r["ts"], ", ".join(r["reikalavimai"]), r["ivestis"], r["laukiama"],
            " + ".join(r["budas"]), r["rezultatas"] + (f" ({r['pastaba']})" if r.get("pastaba") else "")]
           for r in res["ta"]])
    req = (["Reikalavimas", "Pavadinimas", "Atvejai", "Rezultatas"],
           [[r["id"], r.get("pavadinimas", ""), compact(r["atvejai"]) or "–",
             r["rezultatas"] + (f" ({r['rankinis']})" if r.get("rankinis") else "")
             + (f" ({r['netaikoma']})" if r.get("netaikoma") else "")] for r in res["req"]])
    cov_head = ["Grupė", "Reikalavimų", "Praėjo", "Dalinai", "Nepraėjo", "Netestuota",
                "Neįgyvendinta", "Kitur / rankinis / netaikoma", "Nepadengta"]
    cov_body = []
    for prefix, title in GROUPS:
        rows = [r for r in res["req"] if group_of(r["id"]) == prefix]
        c = Counter(r["rezultatas"].split(" + ")[0] for r in rows)
        cov_body.append([title, len(rows), c[PASSED], c[PARTLY], c[FAILED], c[UNTESTED], c[NOT_IMPLEMENTED],
                         c[ELSEWHERE] + c[MANUAL] + c[NA], c[UNCOVERED]])
    tac = Counter(r["rezultatas"] for r in res["ta"])
    summary = (["Atvejų", "Praėjo", "Nepraėjo", "Praleista", "Testas neparašytas", "Neįgyvendinta",
                "Vykdoma kitur", "Testų iš viso", "Testai be atvejo"],
               [[len(res["ta"]), tac[PASSED], tac[FAILED], tac[SKIPPED], tac[NOT_WRITTEN],
                 tac[NOT_IMPLEMENTED], tac[ELSEWHERE], res["tests"], len(res["untagged"])]])
    return {"summary": summary, "coverage": (cov_head, cov_body), "ts": ts, "ta": ta, "req": req}


def md_table(head, body) -> str:
    esc = lambda v: str(v).replace("|", "\\|").replace("\n", " ")  # noqa: E731
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
                     + ["| " + " | ".join(esc(v) for v in row) + " |" for row in body]) + "\n"


def problems_md(res: dict) -> str:
    out = []
    if res["errors"]:
        out += ["**Vartai nepraeina:**", ""] + [f"- {e}" for e in res["errors"]] + [""]
    if res["warnings"]:
        out += ["**Įspėjimai:**", ""] + [f"- {w}" for w in res["warnings"]] + [""]
    return "\n".join(out)


def write_reports(res: dict, out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    t = tables(res)
    status = "❌ vartai nepraeina" if res["errors"] else "✅ vartai praeina"
    (out_dir / "suvestine.md").write_text(
        f"## Testavimas: {status}\n\n" + md_table(*t["summary"]) + "\n### Reikalavimų padengimas\n\n"
        + md_table(*t["coverage"]) + "\n" + problems_md(res)
        + "\nVisos lentelės – artefakte „testavimo-ataskaita“ (ataskaita.html).\n", encoding="utf-8")
    (out_dir / "3.10.1-scenarijai.md").write_text("## 3.10.1 Testavimo scenarijai\n\n" + md_table(*t["ts"]),
                                                  encoding="utf-8")
    (out_dir / "3.10.2-atvejai.md").write_text("## 3.10.2 Testavimo atvejai\n\n" + md_table(*t["ta"]),
                                               encoding="utf-8")
    (out_dir / "atsekamumas.md").write_text(
        "## Atsekamumas: reikalavimas → atvejai → rezultatas\n\n" + md_table(*t["coverage"]) + "\n"
        + "\n".join(f"### {title}\n\n" + md_table(t["req"][0], [row for row in t["req"][1]
                                                                 if group_of(row[0]) == prefix])
                    for prefix, title in GROUPS), encoding="utf-8")
    for name, key in (("atvejai.csv", "ta"), ("atsekamumas.csv", "req"), ("scenarijai.csv", "ts")):
        with open(out_dir / name, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(t[key][0])
            writer.writerows(t[key][1])
    (out_dir / "ataskaita.html").write_text(html_report(res, t, status), encoding="utf-8")


def html_table(head, body, caption) -> str:
    rows = "".join("<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in row) + "</tr>" for row in body)
    return (f"<p class='cap'>{html.escape(caption)}</p><table><thead><tr>"
            + "".join(f"<th>{html.escape(h)}</th>" for h in head) + f"</tr></thead><tbody>{rows}</tbody></table>")


def html_report(res: dict, t: dict, status: str) -> str:
    parts = [html_table(*t["summary"], "Atvejų suvestinė"),
             html_table(*t["coverage"], "Reikalavimų padengimas testais"),
             "<h2>3.10.1 Testavimo scenarijai</h2>", html_table(*t["ts"], "Testavimo scenarijai"),
             "<h2>3.10.2 Testavimo atvejai</h2>", html_table(*t["ta"], "Testavimo atvejai")]
    parts.append("<h2>Atsekamumo matrica</h2>")
    for prefix, title in GROUPS:
        parts.append(html_table(t["req"][0], [r for r in t["req"][1] if group_of(r[0]) == prefix],
                                f"{title} reikalavimai"))
    if res["errors"] or res["warnings"]:
        parts.append("<h2>Problemos</h2><ul>" + "".join(
            f"<li>{html.escape(x)}</li>" for x in res["errors"] + res["warnings"]) + "</ul>")
    style = ("body{font-family:'Times New Roman',serif;font-size:11pt;margin:2em}"
             "table{border-collapse:collapse;width:100%;margin-bottom:1.5em}"
             "th,td{border:1px solid #000;padding:2pt 4pt;vertical-align:top;text-align:left}"
             "th{background:#d9d9d9}.cap{font-style:italic;margin:.5em 0 .2em}")
    return (f"<!DOCTYPE html><html lang='lt'><head><meta charset='utf-8'><title>Testavimo ataskaita</title>"
            f"<style>{style}</style></head><body><h1>Testavimo ataskaita: {html.escape(status)}</h1>"
            f"<p>Lenteles galima pažymėti ir nukopijuoti į Word – formatavimas išlieka.</p>"
            + "".join(parts) + "</body></html>")


# ---------------------------------------------------------------- CLI

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--scenarijai", default=str(SCENARIJAI))
    parser.add_argument("--reikalavimai", default=str(REIKALAVIMAI))
    parser.add_argument("--junit", nargs="*", default=[], help="JUnit XML failai arba šablonai")
    parser.add_argument("--dir", help="katalogas ataskaitos failams")
    parser.add_argument("--out", help="vienas markdown failas (suvestinė ir atsekamumas)")
    parser.add_argument("--vartai", action="store_true", help="klaidos atveju grąžinti kodą 1")
    parser.add_argument("--grieztai", action="store_true", help="reikalauti testų visiems planuojamiems atvejams")
    parser.add_argument("--tikrinti", action="store_true", help="tik katalogo patikra")
    args = parser.parse_args(argv)

    cat = load_catalog(Path(args.scenarijai), Path(args.reikalavimai))
    if args.tikrinti:
        errors, warnings = check_catalog(cat)
        for w in warnings:
            print(f"ĮSPĖJIMAS: {w}")
        for e in errors:
            print(f"KLAIDA: {e}", file=sys.stderr)
        print(f"Scenarijų: {len(cat['ts'])}, atvejų: {len(cat['ta'])}, reikalavimų: {len(cat['req'])}")
        return 1 if errors else 0

    paths = sorted({p for pattern in args.junit for p in glob.glob(pattern)})
    if args.junit and not paths:
        print("Nerasta JUnit failų: " + " ".join(args.junit), file=sys.stderr)
        return 2
    res = evaluate(cat, read_junit(paths), strict=args.grieztai)
    if args.dir:
        write_reports(res, Path(args.dir))
    t = tables(res)
    text = ("## Atsekamumas\n\n" + md_table(*t["summary"]) + "\n" + md_table(*t["coverage"]) + "\n"
            + problems_md(res) + "\n" + md_table(*t["req"]))
    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(text, encoding="utf-8")
    print(md_table(*t["summary"]) + "\n" + md_table(*t["coverage"]) + "\n" + problems_md(res))
    return 1 if args.vartai and res["errors"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
