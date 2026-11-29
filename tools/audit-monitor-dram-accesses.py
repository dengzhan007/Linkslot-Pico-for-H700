#!/usr/bin/env python3
"""Summarize BL31 pre-ERET data accesses in the bounded Unicorn DRAM map."""
import json
import sys
from collections import Counter
from pathlib import Path

PACKAGE_SHA256 = "e6c20e3a54c51b9336c798e3a4fa1ca6c45b28c6f70456e2db9c252aa4ba4604"
BOOT0_SHA256 = "bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f"
DRAM_START, DRAM_END = 0x40000000, 0x50000000
CANDIDATE_START, CANDIDATE_END = 0x40080000, 0x42000000


def main(source: Path, destination: Path) -> None:
    state = json.loads(source.read_text())
    assert state["package_sha256"] == PACKAGE_SHA256
    assert state["boot0_sha256"] == BOOT0_SHA256
    assert not state["errors"], state["errors"]
    assert len(state["eret"]) == 1 and state["eret"][0]["entry"] == "0x4a000000"
    assert "dram_data_access_trace" in state
    trace = state["dram_data_access_trace"]
    assert state["dram_data_access_count"] == sum(x["count"] for x in trace)

    counts = Counter()
    candidate = []
    by_page = Counter()
    for item in trace:
        kind = item["kind"]
        counts[kind] += item["count"]
        page = int(item["page"], 16)
        by_page[(kind, page)] += item["count"]
        first, last = int(item["first"], 16), int(item["last"], 16)
        if first < CANDIDATE_END and last >= CANDIDATE_START:
            candidate.append(item)

    pages = [
        {"kind": kind, "page": hex(page), "count": count}
        for (kind, page), count in sorted(by_page.items())
    ]
    bl31_start, bl31_end = 0x48000000, 0x49000000
    outside_bl31 = [
        item for item in trace
        if int(item["first"], 16) < bl31_start or int(item["last"], 16) >= bl31_end
    ]
    zero_loop = [
        item for item in trace
        if item["pc"] == "0x4801610c" and item.get("instruction") == "stp xzr, xzr, [x0], #0x10"
    ]
    zero_loop_summary = None
    if zero_loop:
        zero_loop_summary = {
            "instruction_pc": "0x4801610c",
            "instruction": "stp xzr, xzr, [x0], #0x10",
            "access_count": sum(item["count"] for item in zero_loop),
            "first_address": hex(min(int(item["first"], 16) for item in zero_loop)),
            "last_address": hex(max(int(item["last"], 16) for item in zero_loop)),
            "pages": len({item["page"] for item in zero_loop}),
        }
    zero_tail = [
        item for item in trace
        if item["kind"] == "write" and item["pc"] == "0x4801611c"
        and item.get("instruction") == "strb wzr, [x0], #1"
    ]
    zero_segments = []
    for item in sorted(zero_loop + zero_tail, key=lambda x: int(x["first"], 16)):
        first, last = int(item["first"], 16), int(item["last"], 16)
        if zero_segments and first <= zero_segments[-1]["end"] + 1:
            zero_segments[-1]["end"] = max(zero_segments[-1]["end"], last)
            zero_segments[-1]["access_events"] += item["count"]
        else:
            zero_segments.append({"start": first, "end": last, "access_events": item["count"]})
    zero_segments = [
        {"start": hex(item["start"]), "end_exclusive": hex(item["end"] + 1),
         "bytes": item["end"] - item["start"] + 1, "access_events": item["access_events"]}
        for item in zero_segments
    ]
    report = {
        "result": "PASS",
        "evidence_class": "matched BL31 binary executed in Unicorn; data reads/writes only",
        "firmware": {
            "package_sha256": state["package_sha256"],
            "boot0_sha256": state["boot0_sha256"],
            "bl33_eret": state["eret"][0],
        },
        "instrumentation_scope": {
            "phase": "BL31 first entry through first ERET to BL33",
            "data_accesses": ["read", "write"],
            "instruction_fetches_included": False,
            "emulator_dram_mapped": [hex(DRAM_START), hex(DRAM_END)],
            "physical_device_dram": "1 GiB; only the 256 MiB interval mapped by this verifier was traced",
            "candidate_interval": [hex(CANDIDATE_START), hex(CANDIDATE_END)],
            "matched_bl31_reserved_window": [hex(bl31_start), hex(bl31_end)],
        },
        "access_counts": {
            "total": state["dram_data_access_count"],
            "reads": counts["read"],
            "writes": counts["write"],
        },
        "candidate_interval_accesses": candidate,
        "candidate_interval_access_count": sum(x["count"] for x in candidate),
        "matched_bl31_window_access_count": sum(
            item["count"] for item in trace
            if int(item["first"], 16) >= bl31_start and int(item["last"], 16) < bl31_end),
        "outside_matched_bl31_window_accesses": outside_bl31,
        "observed_zero_fill_loop": zero_loop_summary,
        "observed_zero_fill_segments": zero_segments,
        "accessed_4k_pages": pages,
        "limitations": [
            "Unicorn data-access trace is not a physical H700 bus trace",
            "only mapped DRAM 0x40000000..0x4fffffff is instrumented; upper 768 MiB is outside this verifier map",
            "the trace cannot prove absence of DMA, secure-world asynchronous accesses, cache aliases, or hidden monitor state",
            "absence of direct CPU data accesses is not an allocation grant",
        ],
    }
    destination.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("usage: audit-monitor-dram-accesses.py INPUT.json OUTPUT.json")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
