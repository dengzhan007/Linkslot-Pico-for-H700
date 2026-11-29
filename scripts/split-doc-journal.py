#!/usr/bin/env python3
"""Split dated log sections out of PROJECT-STATUS.md / roadmap.md into docs/journal/YYYY-MM-DD.md.

Read-only by default; --apply writes files.

Rules
-----
* A section is a level-2 heading plus everything up to the next level-1/2 heading.
* A section is "dated" when its heading (or, for a small manual allowlist, its
  known day) carries an ISO date.
* Identical sections present in both files are emitted once. Sections that share
  a heading but differ are both kept and labelled by source.
* Each day file keeps two blocks (PROJECT-STATUS first, roadmap second) so the
  original intra-file ordering, which is evidence ordering, is never reordered.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

DATE = re.compile(r"(20\d{2}-\d{2}-\d{2})")
HEADING = re.compile(r"^(#{1,2})\s")

# Headings with no date but a known day (verified by surrounding content).
MANUAL_DAY = {
    "## CI correction for boot partition metadata test": "2026-11-28",
    "## Final CI reconciliation for read-only boot partition metadata probe": "2026-11-28",
}

SOURCES = ["docs/PROJECT-STATUS.md", "docs/roadmap.md"]
LABELS = {
    "docs/PROJECT-STATUS.md": "PROJECT-STATUS.md",
    "docs/roadmap.md": "roadmap.md",
}


def parse_sections(text: str) -> list[dict]:
    lines = text.splitlines(keepends=True)
    sections, cur = [], None
    for idx, line in enumerate(lines):
        m = HEADING.match(line)
        if m:
            if cur is not None:
                cur["end"] = idx
                sections.append(cur)
                cur = None
            if len(m.group(1)) == 2:
                cur = {"heading": line.strip(), "start": idx, "end": None}
    if cur is not None:
        cur["end"] = len(lines)
        sections.append(cur)
    for s in sections:
        s["body"] = "".join(lines[s["start"]:s["end"]])
    return sections


def day_of(heading: str) -> str | None:
    m = DATE.search(heading)
    if m:
        return m.group(1)
    return MANUAL_DAY.get(heading)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path("."))
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    root = args.root

    by_day: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    kept: dict[str, list[dict]] = {}
    seen: dict[str, tuple[str, str]] = {}  # sha -> (source, heading)
    stats, deduped = {}, []

    for rel in SOURCES:
        text = (root / rel).read_text(encoding="utf-8", errors="replace")
        sections = parse_sections(text)
        keep = []
        for s in sections:
            day = day_of(s["heading"])
            if not day:
                keep.append(s)
                continue
            norm = "\n".join(l.rstrip() for l in s["body"].splitlines()).strip()
            sha = hashlib.sha256(norm.encode()).hexdigest()
            s["source"], s["day"], s["sha"] = rel, day, sha
            if sha in seen:
                deduped.append({"heading": s["heading"], "dropped_from": rel,
                                "kept_from": seen[sha][0]})
                continue
            seen[sha] = (rel, s["heading"])
            by_day[day][rel].append(s)
        kept[rel] = keep
        stats[rel] = {
            "lines": len(text.splitlines()),
            "sections": len(sections),
            "kept_in_master": len(keep),
            "moved": sum(len(v) for v in by_day.values() for x in v if x["source"] == rel)
            if False else 0,
        }

    # recompute moved counts
    for rel in SOURCES:
        stats[rel]["moved"] = sum(
            1 for day in by_day.values() for s in day.get(rel, []))

    summary = {
        day: {
            "total": sum(len(v) for v in blocks.values()),
            **{LABELS[k]: len(v) for k, v in blocks.items()},
            "bytes": sum(len(s["body"]) for v in blocks.values() for s in v),
        }
        for day, blocks in sorted(by_day.items())
    }
    print(json.dumps({"sources": stats, "days": summary,
                      "deduped": deduped}, indent=2, ensure_ascii=False))

    if not args.apply:
        return 0

    jdir = root / "docs" / "journal"
    jdir.mkdir(parents=True, exist_ok=True)
    index_rows = []
    for day, blocks in sorted(by_day.items()):
        out = [f"# {day} 工作日志\n\n",
               "> 本文件由 `PROJECT-STATUS.md` 与 `roadmap.md` 的按日小节归集而来，"
               "正文逐字保留，仅移动位置，未改写任何证据。\n",
               "> 每日本文件按来源分两块：`PROJECT-STATUS.md` 为**倒序追加**（最新在最上），"
               "`roadmap.md` 为**正序**（较早在上）。块内顺序即原文件顺序。\n"]
        for rel in SOURCES:
            secs = blocks.get(rel)
            if not secs:
                continue
            out.append(f"\n---\n\n**来源：{LABELS[rel]}**（{len(secs)} 节）\n\n")
            for s in secs:
                body = s["body"]
                if not body.endswith("\n"):
                    body += "\n"
                out.append(body)
                if not body.endswith("\n\n"):
                    out.append("\n")
        (jdir / f"{day}.md").write_text("".join(out), encoding="utf-8")
        n = sum(len(v) for v in blocks.values())
        size = sum(len(s["body"]) for v in blocks.values() for s in v)
        index_rows.append((day, n, size))
        print(f"wrote docs/journal/{day}.md ({n} sections, {size/1024:.1f} KB)")

    (root / "build" / "journal-index.json").write_text(
        json.dumps({"index": index_rows, "stats": stats, "deduped": deduped},
                   indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
