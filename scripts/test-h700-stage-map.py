#!/usr/bin/env python3
"""Mutation tests for the static H700 stage map."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHECK = ROOT / "tools/check-h700-stage-map.py"
MAP = ROOT / "config/h700-stage-map.json"


def run(manifest):
    fd, name = tempfile.mkstemp(prefix="stage-map-", suffix=".json")
    os.close(fd)
    path = Path(name)
    path.write_text(json.dumps(manifest))
    result = subprocess.run(
        [sys.executable, str(CHECK), "--manifest", str(path)],
        capture_output=True, text=True)
    path.unlink()
    return result


def main():
    base = json.loads(MAP.read_text())
    failures = []

    def expect(name, condition, detail=""):
        if condition:
            print("PASS: %s" % name)
        else:
            print("FAIL: %s %s" % (name, detail))
            failures.append(name)

    result = run(base)
    expect("unknown confidence is incomplete", result.returncode == 5,
           result.stderr)

    spl_stage = next(s for s in base["stages"] if s["name"] == "spl")
    spl_bss = next(s for s in base["stages"] if s["name"] == "spl-bss")
    early_stack = next(s for s in base["stages"]
                       if s["name"] == "spl-early-stack-top")
    bss_end = int(spl_bss["base"], 0) + int(spl_bss["bytes"], 0)
    stack_top = int(early_stack["base"], 0)
    expect("SPL BSS is explicit and matches final SPL ELF metadata",
           spl_bss["kind"] == "runtime"
           and spl_bss["base"] == spl_stage["bss_base"]
           and spl_bss["bytes"] == spl_stage["bss_bytes"]
           and run(base).returncode == 5)
    expect("early stack anchor records downward growth beyond consumed trampoline",
           early_stack.get("growth") == "down"
           and early_stack.get("extent") == "unknown"
           and stack_top > bss_end
           and stack_top - bss_end == 0x20200)

    relocated_names = ("spl-relocated-gd", "spl-relocated-malloc-simple",
                       "spl-relocated-stack-top")
    relocated = [next(s for s in base["stages"] if s["name"] == name)
                 for name in relocated_names]
    expect("post-DRAM relocated SPL allocations are inactive in direct-SPL",
           all(s.get("profile") == "standard-spl-board-init-r"
               and s.get("active_in_direct_spl") is False for s in relocated)
           and run(base).returncode == 5)

    spl2_malloc = next(s for s in base["stages"]
                       if s["name"] == "spl2-malloc-simple")
    project_malloc = next(s for s in base["stages"]
                          if s["name"] == "spl-relocated-malloc-simple")
    expect("stock SPL2 allocator is separately recorded and phase-disjoint from project SPL fallback",
           spl2_malloc["base"] == project_malloc["base"] == "0x4fd00000"
           and spl2_malloc["bytes"] == project_malloc["bytes"] == "0x100000"
           and spl2_malloc["profile"] == "stock-spl2-clean-cold"
           and spl2_malloc["active_in_direct_spl"] is False
           and spl2_malloc["reuse_group"] == project_malloc["reuse_group"]
           and spl2_malloc["phase"] != project_malloc["phase"]
           and bool(spl2_malloc.get("reuse_evidence"))
           and bool(project_malloc.get("reuse_evidence"))
           and run(base).returncode == 5)
    missing_spl2_reuse = json.loads(json.dumps(base))
    next(s for s in missing_spl2_reuse["stages"]
         if s["name"] == "spl2-malloc-simple").pop("reuse_evidence")
    expect("stock SPL2 allocator overlap without reuse evidence is rejected",
           run(missing_spl2_reuse).returncode == 3)
    active_relocated = json.loads(json.dumps(base))
    next(s for s in active_relocated["stages"]
         if s["name"] == "spl-relocated-stack-top")["active_in_direct_spl"] = True
    expect("relocated SPL stack cannot be marked active in direct-SPL",
           run(active_relocated).returncode == 3)

    missing_spl_bss = json.loads(json.dumps(base))
    missing_spl_bss["stages"] = [
        s for s in missing_spl_bss["stages"] if s["name"] != "spl-bss"]
    expect("SPL BSS cannot be omitted from runtime map",
           run(missing_spl_bss).returncode == 3)

    mismatched_spl_bss = json.loads(json.dumps(base))
    next(s for s in mismatched_spl_bss["stages"]
         if s["name"] == "spl-bss")["bytes"] = "0x6c8"
    expect("SPL BSS range must match ELF metadata",
           run(mismatched_spl_bss).returncode == 3)

    early_malloc = next(s for s in base["stages"]
                        if s["name"] == "spl-early-malloc-f")
    saved_state = next(s for s in base["stages"]
                       if s["name"] == "boot0-saved-state")
    expect("SPL early malloc reuses Boot0 saved-state only across declared phases",
           early_malloc["reuse_group"] == saved_state["reuse_group"]
           and early_malloc["phase"] != saved_state["phase"]
           and run(base).returncode == 5)

    missing_spl_reuse = json.loads(json.dumps(base))
    next(s for s in missing_spl_reuse["stages"]
         if s["name"] == "spl-early-malloc-f").pop("reuse_evidence")
    expect("SPL early malloc overlap without reuse evidence is rejected",
           run(missing_spl_reuse).returncode == 3)

    spl_malloc_overlap = json.loads(json.dumps(base))
    next(s for s in spl_malloc_overlap["stages"]
         if s["name"] == "spl-relocated-malloc-simple")["base"] = "0x4ff80000"
    expect("SPL relocated malloc cannot overlap second-stage window",
           run(spl_malloc_overlap).returncode == 3)

    known = json.loads(json.dumps(base))
    known["stages"] = [s for s in known["stages"]
                        if s["name"] != "boot0-code" and s["kind"] != "anchor"]
    for stage in known["stages"]:
        if stage.get("owner") == "unknown":
            stage["owner"] = "payload" if stage["name"] == "second-stage" else "spl"
        stage["cacheability"] = "cached" if stage["kind"] == "window" else "device"
        stage["permissions"] = "rx"
        for field in ("writer", "reader", "executor"):
            if stage.get(field) in (None, "unknown"):
                stage[field] = "spl" if field != "executor" else "none"
    bl33_known = next(s for s in known["stages"] if s["name"] == "bl33-slot")
    bl33_known["runtime_layout"]["cacheability"] = "cached"
    bl33_known["runtime_layout"]["permissions"] = "rx"
    bl33_known["p4_shim_layout"]["cacheability"] = "mmu-off"
    bl33_known["p4_shim_layout"]["permissions"] = "rx"
    result = run(known)
    expect("fully observed map with declared stage reuse passes",
           result.returncode == 0, result.stderr)

    bad_stack = json.loads(json.dumps(base))
    next(s for s in bad_stack["stages"] if s["name"] == "bl33-slot")["runtime_layout"]["stack"]["top"] = "0x4a008001"
    expect("BL33 stack outside BSS is rejected", run(bad_stack).returncode == 3)

    bad_raw_end = json.loads(json.dumps(base))
    next(s for s in bad_raw_end["stages"] if s["name"] == "bl33-slot")["runtime_layout"]["raw_end"] = "0x4a001ed9"
    expect("BL33 raw end must match the hash-pinned raw length", run(bad_raw_end).returncode == 3)

    bad_p4_end = json.loads(json.dumps(base))
    next(s for s in bad_p4_end["stages"] if s["name"] == "bl33-slot")["p4_shim_layout"]["end"] = "0x4a008001"
    expect("active P4 shim _end beyond 32 KiB is rejected", run(bad_p4_end).returncode == 3)

    bad_p4_headroom = json.loads(json.dumps(base))
    next(s for s in bad_p4_headroom["stages"] if s["name"] == "bl33-slot")["p4_shim_layout"]["headroom"] = "0x79"
    expect("active P4 shim headroom must match its _end", run(bad_p4_headroom).returncode == 3)

    bad_p4_header = json.loads(json.dumps(base))
    next(s for s in bad_p4_header["stages"] if s["name"] == "bl33-slot")["p4_shim_layout"]["header_window"]["zero_in_file"] = False
    expect("active P4 shim reserved vendor header window must be zero", run(bad_p4_header).returncode == 3)

    bad_p4_raw = json.loads(json.dumps(base))
    next(s for s in bad_p4_raw["stages"] if s["name"] == "bl33-slot")["p4_shim_layout"]["artifact"]["unpadded_raw"]["bytes"] = 21755
    expect("active P4 shim raw_end must match unpadded ELF image", run(bad_p4_raw).returncode == 3)

    approved_p4 = json.loads(json.dumps(base))
    next(s for s in approved_p4["stages"] if s["name"] == "bl33-slot")["p4_shim_layout"]["silicon_qualified"] = True
    expect("host P4 shim layout cannot claim silicon qualification", run(approved_p4).returncode == 3)

    bad_runtime_end = json.loads(json.dumps(base))
    next(s for s in bad_runtime_end["stages"] if s["name"] == "bl33-slot")["runtime_layout"]["end"] = "0x4a008001"
    expect("BL33 runtime end beyond 32 KiB is rejected", run(bad_runtime_end).returncode == 3)

    promoted_diagnostic = json.loads(json.dumps(base))
    next(s for s in promoted_diagnostic["stages"] if s["name"] == "bl33-slot")["runtime_layout"]["diagnostic_profile"]["deployable"] = True
    expect("expanded diagnostic profile cannot be promoted", run(promoted_diagnostic).returncode == 3)

    approved_runtime = json.loads(json.dumps(base))
    next(s for s in approved_runtime["stages"] if s["name"] == "bl33-slot")["runtime_layout"]["owner_approved"] = True
    expect("host artifact cannot approve silicon memory ownership", run(approved_runtime).returncode == 3)

    payload_phase = json.loads(json.dumps(base))
    loader = next(s for s in payload_phase["stages"] if s["name"] == "second-stage")
    runtime = next(s for s in payload_phase["stages"] if s["name"] == "second-stage-runtime")
    expect("second-stage loader and payload have explicit sequential phases",
           loader["reuse_group"] == runtime["reuse_group"]
           and loader["phase"] != runtime["phase"]
           and bool(loader.get("reuse_evidence"))
           and bool(runtime.get("reuse_evidence"))
           and run(payload_phase).returncode == 5)

    payload_reader = json.loads(json.dumps(base))
    toc = next(s for s in payload_reader["stages"] if s["name"] == "toc-package")
    toc["additional_readers"] = ["payload"]
    toc["additional_reader_condition"] = "Only when the optional UART MEM_READ command is received."
    expect("conditional payload readers are represented without replacing the SPL reader",
           toc["reader"] == "spl" and run(payload_reader).returncode == 5)

    bad_additional_reader = json.loads(json.dumps(base))
    toc = next(s for s in bad_additional_reader["stages"] if s["name"] == "toc-package")
    toc["additional_readers"] = ["invented-actor"]
    toc["additional_reader_condition"] = "test"
    expect("unknown additional reader actor is rejected",
           run(bad_additional_reader).returncode == 3)

    missing_reader_condition = json.loads(json.dumps(base))
    toc = next(s for s in missing_reader_condition["stages"] if s["name"] == "toc-package")
    toc["additional_readers"] = ["payload"]
    toc.pop("additional_reader_condition", None)
    expect("conditional additional reader needs an explicit condition",
           run(missing_reader_condition).returncode == 3)

    payload_same_phase = json.loads(json.dumps(base))
    loader = next(s for s in payload_same_phase["stages"] if s["name"] == "second-stage")
    runtime = next(s for s in payload_same_phase["stages"] if s["name"] == "second-stage-runtime")
    runtime["phase"] = loader["phase"]
    expect("second-stage phases cannot overlap concurrently",
           run(payload_same_phase).returncode == 3)

    payload_missing_evidence = json.loads(json.dumps(base))
    runtime = next(s for s in payload_missing_evidence["stages"] if s["name"] == "second-stage-runtime")
    runtime.pop("reuse_evidence")
    expect("second-stage phase reuse requires source evidence",
           run(payload_missing_evidence).returncode == 3)

    same_phase = json.loads(json.dumps(base))
    for stage in same_phase["stages"]:
        if stage["name"] == "spl":
            stage["phase"] = "stock-spl2"
    expect("overlapping stages in the same phase are rejected",
           run(same_phase).returncode == 3)

    missing_reuse_evidence = json.loads(json.dumps(base))
    for stage in missing_reuse_evidence["stages"]:
        if stage["name"] == "spl":
            stage.pop("reuse_evidence")
    expect("overlap without reuse evidence is rejected",
           run(missing_reuse_evidence).returncode == 3)

    approved = json.loads(json.dumps(base))
    approved["stages"][0]["approved"] = True
    expect("approved stage is rejected", run(approved).returncode == 3)

    overlap = json.loads(json.dumps(base))
    for stage in overlap["stages"]:
        if stage["name"] == "bl33-slot":
            stage["base"] = "0x20060"
    expect("overlapping loads are rejected", run(overlap).returncode == 3)

    entry = json.loads(json.dumps(base))
    for stage in entry["stages"]:
        if stage["name"] == "spl":
            stage["entry"] = "0x1000"
    expect("entry outside stage is rejected", run(entry).returncode == 3)

    missing = json.loads(json.dumps(base))
    missing["stages"][0].pop("source")
    expect("missing source is rejected", run(missing).returncode == 3)

    badconf = json.loads(json.dumps(base))
    badconf["stages"][0]["confidence"] = "measured"
    expect("unknown confidence label is rejected", run(badconf).returncode == 3)

    filestage = json.loads(json.dumps(base))
    filestage["stages"][0].pop("file_offset")
    expect("file stage without offset is rejected", run(filestage).returncode == 3)

    oversized = json.loads(json.dumps(base))
    oversized["payload_target_status"] = "supported"
    expect("a 4 MiB target cannot be called supported",
           run(oversized).returncode == 3)

    no_reason = json.loads(json.dumps(base))
    no_reason["payload_target_blocker"] = ""
    expect("a blocked target needs a reason",
           run(no_reason).returncode == 3)

    fake_runtime = json.loads(json.dumps(base))
    for stage in fake_runtime["stages"]:
        if stage["name"] == "outer-boot0-file":
            stage["base"] = "0x20000"
    expect("a file stage cannot claim a runtime range",
           run(fake_runtime).returncode == 3)

    window_drift = json.loads(json.dumps(base))
    window_drift["payload_window"]["bytes"] = "0x400000"
    expect("the window must match its stage",
           run(window_drift).returncode == 3)
    bad_writer = json.loads(json.dumps(base))
    for stage in bad_writer["stages"]:
        if stage["name"] == "bl33-slot":
            stage["writer"] = "somebody"
    expect("an invented writer is rejected", run(bad_writer).returncode == 3)

    anchor_extent = json.loads(json.dumps(base))
    for stage in anchor_extent["stages"]:
        if stage["name"] == "dtb-slot":
            stage["kind"] = "anchor"
    expect("an anchor must not claim an extent",
           run(anchor_extent).returncode == 3)
    profile_mismatch = json.loads(json.dumps(base))
    for stage in profile_mismatch["stages"]:
        if stage["name"] == "monitor-slot":
            stage["active_in_direct_spl"] = True
    expect("vendor-handoff monitor range is inactive in direct-SPL",
           run(profile_mismatch).returncode == 3)
    if failures:
        print("FAILED: %s" % ", ".join(failures))
        return 1
    print("PASS: H700 stage map mutations")
    return 0


if __name__ == "__main__":
    sys.exit(main())
