#!/usr/bin/env python3
"""Assemble the new master files after docs/journal/ split.

Master file = new banner + H1 + kept structural sections (verbatim from git HEAD)
             + journal index.
Refuses to run if any kept section is missing, so nothing is silently dropped.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path

HEADING = re.compile(r"^(#{1,2})\s")

KEEP_PS = [
    "## 1. 项目目标与固定约束",
    "## 2. 分支与源码基线",
    "## 3. 当前总体进展",
    "## 4. 当前 CPU 调频切片（本轮重点）",
    "## 5. H700 CPU DVFS 硬件证据和安全门槛",
    "## 6. 下一步任务（按顺序执行）",
    "## 7. 续接规则",
]
KEEP_RM = [
    "## M0：项目基线",
    "## 当前工作：GammaOS LK → H700 BL33 → H700 HAL → Linkslot main 1.0.49",
    "## Linkslot 大版本发布后",
    "## 完整功能阶段（依赖上游集成与 HAL 完成）",
    "## 开发原则",
]

PS_BANNER = """\
> **阅读须知（2026-11-29 按日拆分）**
>
> 1. 本文件已改为**摘要 + 索引**，不再承载逐条变更流水。2026-11-25 至 2026-11-29 的全部
>    历史小节已原样迁入 [`docs/journal/`](journal/)，按日一个文件，正文逐字保留、未改写。
> 2. **当前阶段、安全门、未闭合阻断项、下一步任务**以 [CURRENT-STATE.md](CURRENT-STATE.md) 为准；
>    本文件只保留项目目标、基线、续接规则与索引。
> 3. 新增进展请写入**当天**的 `docs/journal/YYYY-MM-DD.md`，不要再往本文件尾部追加流水。
> 4. 旧条目里的已被更正的数值（UART `+0x04` 是 DLH 而非 IER、SPL2 entry `0x20060@0x20000`、
>    CPU2/3 helper `0x221e0`/`0x22224`、Thumb 入口 `0x23188`、PMIC 为 `x-powers,axp2202`、
>    `test` 分支 1.0.60/854 文件、编号改用 Milestone A/B/C）已随小节一起迁入 journal，
>    检索旧值时请以这里列出的现行值为准。

"""

RM_BANNER = """\
> **阅读须知（2026-11-29 按日拆分）**
>
> 1. 本文件只保留**阶段性路线**（M0、当前工作、发布后阶段、开发原则）与日志索引。
>    带日期的推进记录已迁入 [`docs/journal/`](journal/)，正文逐字保留。
> 2. 阶段编号以 **Milestone A / B / C** 为准；`M0`、`M1-T*`、`M1-S*` 属历史编号。
>    A = 最小可诊断 LK 启动，是当前唯一在做的里程碑。

"""

INDEX_HEAD = """
## 日志索引（2026-11-25 → 2026-11-29）

每个文件是一天的工作流水，含当日全部审计结论、命令、CI run 号与证据边界。
`PROJECT-STATUS.md` 原文为倒序追加，`roadmap.md` 原文为正序，两处同日内容已合并去重。

| 日期 | 文件 | 小节数 | 当日主线 |
|---|---|---:|---|
"""


def sections(text: str) -> list[dict]:
    lines = text.splitlines(keepends=True)
    out, cur = [], None
    for i, line in enumerate(lines):
        m = HEADING.match(line)
        if m:
            if cur is not None:
                cur["end"] = i
                out.append(cur)
                cur = None
            if len(m.group(1)) == 2:
                cur = {"heading": line.strip(), "start": i}
    if cur is not None:
        cur["end"] = len(lines)
        out.append(cur)
    for s in out:
        s["body"] = "".join(lines[s["start"]:s["end"]])
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path("."))
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    root = args.root

    index = json.loads((root / "build/journal-index.json").read_text(encoding="utf-8"))
    rows = index["index"]

    def build(rel: str, h1: str, keep: list[str], banner: str,
              feature: dict[str, str]) -> str:
        old = subprocess.run(["git", "show", f"HEAD:{rel}"], cwd=root,
                             capture_output=True, text=True, check=True).stdout
        by_head = {s["heading"]: s["body"] for s in sections(old)}
        missing = [h for h in keep if h not in by_head]
        if missing:
            raise SystemExit(f"{rel}: missing kept sections {missing}")
        parts = [banner, f"# {h1}\n"]
        for h in keep:
            body = by_head[h]
            if not body.endswith("\n"):
                body += "\n"
            parts.append("\n" + body)
        parts.append(INDEX_HEAD)
        for day, n, size in rows:
            parts.append(f"| {day} | [journal/{day}.md](journal/{day}.md) | {n} "
                         f"| {feature.get(day, '—')} |\n")
        parts.append(
            f"\n> 拆分前：`PROJECT-STATUS.md` 4,687 行 / 834 KB，`roadmap.md` 1,389 行 / 204 KB。\n"
            f"> 拆分后：共 {sum(n for _, n, _ in rows)} 个历史小节迁入 "
            f"{len(rows)} 个按日文件，正文逐字保留；两个主文件只留结构化章节与本索引。\n")
        return "".join(parts)

    ps = build("docs/PROJECT-STATUS.md", "项目当前状态与续接记录", KEEP_PS,
               PS_BANNER, FEATURE_PS)
    rm = build("docs/roadmap.md", "开发路线与阶段验收", KEEP_RM,
               RM_BANNER, FEATURE_RM)
    print(f"PROJECT-STATUS.md -> {len(ps)} chars, roadmap.md -> {len(rm)} chars")
    if args.apply:
        (root / "docs/PROJECT-STATUS.md").write_text(ps, encoding="utf-8")
        (root / "docs/roadmap.md").write_text(rm, encoding="utf-8")
        print("written")
    return 0


FEATURE_PS = {
    "2026-11-25": "armGBA 逆向、Slot 实机采集、显示/ION 取证基线",
    "2026-11-26": "120 Hz 判定、输入路由抽取、LK event-step 接入、FPS 采样",
    "2026-11-27": "无拆机/独立 TF1/PI12 路线确立；BL31 suspend 与 RTC 静态审计",
    "2026-11-28": "M1 SPL 链接、只读 GPT/固件适配器、PMIC AXP2202 运行时确认",
    "2026-11-29": "Boot0/SPL2 手递手解码、M1 geometry-only 契约、文档校订",
}
FEATURE_RM = {
    "2026-11-25": "Linkslot 1.0.49/1.1.0 三分支归档",
    "2026-11-26": "PSCI/BL33 入口态、输入链路、LK MMU、PI12 门控",
    "2026-11-27": "BL31 PSCI/SYSTEM_SUSPEND 与 RTC/TWI 选择子闭环",
    "2026-11-28": "M1 候选计量更新",
    "2026-11-29": "M1 linked SPL SRAM/heap 契约加固",
}

if __name__ == "__main__":
    raise SystemExit(main())
