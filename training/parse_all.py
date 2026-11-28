"""Parse every petition PDF once and cache the result (work/parsed.json) for
label cleaning, training and evaluation.

Usage: python training/parse_all.py <petitions-dir> work/parsed.json
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from ccms.parse import parse_petition, read_pdf  # noqa: E402


def main(src: Path, out_path: Path) -> None:
    out = {}
    for p in sorted(src.glob("*.pdf")):
        pages = read_pdf(p.read_bytes())
        pt = parse_petition(pages)
        out[p.name] = dict(pages=pages, court=pt.court, case_type=pt.case_type, respondents=pt.respondents,
                           resp_page=pt.respondents_page, prayer=pt.prayer, relief=pt.relief, warnings=pt.warnings)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(out))
    print(f"parsed {len(out)} PDFs -> {out_path}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
