"""Workflow žingsnio rezultatą įrašo kaip JUnit testą, kad jis patektų į atsekamumą.

    python tools/junit_zingsnis.py --out reports/e2e-zingsniai.xml --name "docker compose up --wait" \\
        --ta TA-194 --req NFR-56,NFR-62 --outcome "${{ steps.up.outcome }}"

outcome – GitHub Actions žingsnio rezultatas: success, failure, cancelled arba skipped.
"""

import argparse
import xml.etree.ElementTree as ET
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--ta", required=True, help="atvejai, atskirti kableliais")
    parser.add_argument("--req", default="", help="reikalavimai, atskirti kableliais")
    parser.add_argument("--outcome", required=True)
    parser.add_argument("--classname", default="workflow")
    args = parser.parse_args(argv)

    path = Path(args.out)
    root = ET.parse(path).getroot() if path.exists() else ET.Element("testsuite", name="workflow")
    case = ET.SubElement(root, "testcase", classname=args.classname, name=args.name)
    props = ET.SubElement(case, "properties")
    ET.SubElement(props, "property", name="ta", value=args.ta)
    if args.req:
        ET.SubElement(props, "property", name="req", value=args.req)
    if args.outcome in ("skipped", "cancelled"):
        ET.SubElement(case, "skipped", message=args.outcome)
    elif args.outcome != "success":
        ET.SubElement(case, "failure", message=f"žingsnio rezultatas: {args.outcome}")
    path.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
