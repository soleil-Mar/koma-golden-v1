#!/usr/bin/env python3
"""Drive Koma's headless JSONL agent interface over the shared golden cases.

Works identically on macOS (Koma.app/Contents/MacOS/Koma) and Windows (koma.exe).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--binary", required=True, help="path to Koma headless executable")
    ap.add_argument("--out", required=True, help="output directory for rendered TIFFs")
    ap.add_argument("--cases", default=str(ROOT / "golden" / "cases.json"))
    ap.add_argument("--report", default=None, help="report JSON path (default: <out>/../export_report.json)")
    args = ap.parse_args()

    in_dir = ROOT / "golden" / "inputs"
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    cases = json.loads(Path(args.cases).read_text(encoding="utf-8"))

    lines = []
    for case in cases:
        call = {
            "name": "koma_export",
            "arguments": {
                "input": case["input"],
                "output": case["output"],
                "edit": case["edit"],
                "exportOptions": case["exportOptions"],
            },
        }
        lines.append(json.dumps(call, ensure_ascii=False))

    proc = subprocess.run(
        [args.binary, "--agent", str(in_dir), str(out_dir)],
        input=("\n".join(lines) + "\n").encode("utf-8"),
        capture_output=True,
        check=False,
    )
    stdout = proc.stdout.decode("utf-8", errors="replace")
    stderr = proc.stderr.decode("utf-8", errors="replace")
    replies = [json.loads(line) for line in stdout.splitlines() if line.strip().startswith("{")]
    if len(replies) != len(cases):
        print(f"WARN: expected {len(cases)} replies, got {len(replies)}", file=sys.stderr)

    results = []
    for case, reply in zip(cases, replies):
        actual_name = reply.get("output", case["output"]) if reply.get("ok") else None
        actual_path = out_dir / actual_name if actual_name else None
        results.append({
            "id": case["id"],
            "ok": bool(reply.get("ok")),
            "error": reply.get("error"),
            "output": actual_name,
            "sha256": sha256(actual_path) if actual_path and actual_path.exists() else None,
            "reply": reply,
        })
    report = {
        "binary": args.binary,
        "cases": len(cases),
        "ok_count": sum(1 for r in results if r["ok"]),
        "returncode": proc.returncode,
        "stderr": stderr[-4000:],
        "results": results,
    }
    report_path = Path(args.report) if args.report else out_dir.parent / "export_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{report['ok_count']}/{len(cases)} exports ok; report: {report_path}")
    return 0 if report["ok_count"] == len(cases) and proc.returncode == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
