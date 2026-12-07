import argparse
import json
import logging
import os

from . import config, pipeline


def load_env_file(path=config.ML_DIR / ".env") -> None:
    """LLM raktai iš ml/.env (KEY=reikšmė); jau nustatyti aplinkos kintamieji neperrašomi."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip().removeprefix("export ").strip(), value.strip().strip("\"'"))

STEPS = {
    "prepare": (pipeline.prepare, "atsisiunčia šaltinius, padalija aibes, atrenka poras"),
    "check-manual": (pipeline.check_manual, "patikrina rankinių porų trafaretą (manual_test_pairs.csv)"),
    "label": (pipeline.label, "LLM nustato gebėjimų ryšius (galima tęsti kitą dieną)"),
    "mine": (pipeline.mine_candidates, "bazinis modelis parenka sunkius nepanašius kandidatus"),
    "confirm": (pipeline.confirm, "LLM patvirtina nepanašius, sudaromi tripletai"),
    "extra": (pipeline.extra_sample, "papildoma mokymo porų imtis, jei jų < 1000"),
    "review-sample": (pipeline.review_sample, "~300 tripletų imtis administratoriui (CSV)"),
    "review-apply": (pipeline.review_apply, "pritaiko administratoriaus sprendimus"),
    "verify": (pipeline.verify, "patikrina aibių taisykles, porų ribą, rankines poras ir JSONL schemą"),
    "export": (pipeline.export, "rinkiniai JSONL formatu į data/processed/"),
    "status": (pipeline.status, "kiek kas padaryta"),
    "report": (pipeline.report, "markdown ataskaita GitHub Actions santraukai ir eigos istorija"),
    "combo-notes": (pipeline.combo_notes, "kombinacijų aprašymai (Spellbook žingsniai) LLM užklausai"),
    "refresh-states": (pipeline.refresh_states, "perskaičiuoja kortų būsenas (tos pačios kortos ir poros)"),
    "clean-negatives": (pipeline.clean_negatives, "pašalina tripletus, kurių neigiamas – teisingas atsakymas"),
    "relabel": (pipeline.relabel, "pirmąsias RELABEL_FIRST pažymėtų porų žymi iš naujo (kitos lieka)"),
    "reset-labels": (pipeline.reset_labels, "išvalo LLM žymėjimus, kad poros būtų žymimos iš naujo"),
}


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m training_data", description="NI-24 mokymo duomenys")
    parser.add_argument("step", choices=STEPS, help="; ".join(f"{k} – {v[1]}" for k, v in STEPS.items()))
    args = parser.parse_args()
    load_env_file()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    result = STEPS[args.step][0]()
    if isinstance(result, str):
        print(result)
    elif result is not None:
        print(json.dumps(result, ensure_ascii=False, indent=2, default=dict))
    if args.step == "verify" and result["problems"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
