#!/usr/bin/env python3
"""Check the static H700 stage map.

The map aggregates Boot0/SPL/SPL2/BL33/TOC/second-stage extents. It is a
description, not an approval: every stage must carry a source and confidence.
Overlapping loads fail unless both declare the same reuse group, distinct
phases, and non-empty source evidence; unknown ownership or attributes keep
the verdict `incomplete`.
"""

import argparse
import json
import sys

REQUIRED = ("name", "kind", "confidence", "source", "approved",
            "owner", "lifetime", "cacheability", "permissions")
KINDS = {"file", "load", "runtime", "staging", "window", "anchor"}
CONFIDENCE = {"observed-static", "observed-source",
              "observed-host-fixture", "unknown"}
OWNERS = {"bl33-loader", "boot0", "payload", "spl", "unknown"}
LIFETIMES = {"boot", "payload", "persistent"}
ACTORS = {"brom", "bl31", "boot0", "spl", "bl33-loader", "payload", "none", "unknown"}
CACHEABILITY = {"mmu-off", "cached", "device", "unknown"}
PERMISSIONS = {"rwx", "rw", "rx", "r", "unknown"}
PROFILE_EXPECTATIONS = {
    "toc-package": ("shared", True),
    "bl33-slot": ("shared", True),
    "monitor-slot": ("vendor-handoff", False),
    "dtbo-slot": ("vendor-handoff", False),
    "dtb-slot": ("vendor-handoff", False),
    "spl-relocated-gd": ("standard-spl-board-init-r", False),
    "spl-relocated-malloc-simple": ("standard-spl-board-init-r", False),
    "spl2-malloc-simple": ("stock-spl2-clean-cold", False),
    "spl-relocated-stack-top": ("standard-spl-board-init-r", False),
}
REQUIRED += ("writer", "reader", "executor")


def to_int(value, field):
    if isinstance(value, int):
        return value
    if not isinstance(value, str):
        raise ValueError("bad %s: %r" % (field, value))
    return int(value, 0)


def check_bl33_runtime_layout(stage, errors):
    layout = stage.get("runtime_layout")
    if not isinstance(layout, dict):
        errors.append("bl33-slot: runtime_layout must be an object")
        return False

    def number(obj, field, label):
        if field not in obj:
            errors.append("%s: missing %s" % (label, field))
            return None
        try:
            return to_int(obj[field], label + "." + field)
        except ValueError as exc:
            errors.append(str(exc))
            return None

    def digest(obj, label):
        value = obj.get("sha256")
        if (not isinstance(value, str) or len(value) != 64
                or any(char not in "0123456789abcdefABCDEF" for char in value)):
            errors.append("%s: missing or invalid SHA-256" % label)

    artifact = layout.get("artifact")
    if not isinstance(artifact, dict):
        errors.append("bl33-slot: runtime artifact provenance is missing")
        return False
    for field in ("run_id", "artifact_id"):
        if not isinstance(artifact.get(field), int) or artifact[field] <= 0:
            errors.append("bl33-slot: artifact %s is invalid" % field)
    for field in ("linkslot_commit", "pinned_lk_commit"):
        value = artifact.get(field)
        if not isinstance(value, str) or len(value) != 40:
            errors.append("bl33-slot: artifact %s is not a full commit" % field)
    if artifact.get("sha256sums_verified") is not True:
        errors.append("bl33-slot: artifact SHA256SUMS must be verified")

    for field in ("raw", "elf", "map"):
        item = artifact.get(field)
        if not isinstance(item, dict):
            errors.append("bl33-slot: artifact %s metadata is missing" % field)
            continue
        size = item.get("bytes")
        if not isinstance(size, int) or size <= 0:
            errors.append("bl33-slot: artifact %s byte count is invalid" % field)
        digest(item, "bl33-slot artifact " + field)

    base = to_int(stage["base"], "bl33-slot.base")
    slot_bytes = to_int(stage["bytes"], "bl33-slot.bytes")
    layout_base = number(layout, "base", "bl33-slot.runtime_layout")
    layout_bytes = number(layout, "slot_bytes", "bl33-slot.runtime_layout")
    slot_end = number(layout, "slot_end", "bl33-slot.runtime_layout")
    entry = number(layout, "entry", "bl33-slot.runtime_layout")
    raw_end = number(layout, "raw_end", "bl33-slot.runtime_layout")
    end = number(layout, "end", "bl33-slot.runtime_layout")
    headroom = number(layout, "headroom", "bl33-slot.runtime_layout")
    raw = artifact.get("raw") or {}
    raw_bytes = raw.get("bytes") if isinstance(raw, dict) else None
    if not isinstance(raw_bytes, int) or raw_bytes <= 0:
        errors.append("bl33-slot: raw byte count is invalid")
        raw_bytes = None

    if layout_base is not None and layout_base != base:
        errors.append("bl33-slot: runtime base differs from stage base")
    if layout_bytes is not None and layout_bytes != slot_bytes:
        errors.append("bl33-slot: runtime slot size differs from stage size")
    expected_slot_end = base + slot_bytes
    if slot_end is not None and slot_end != expected_slot_end:
        errors.append("bl33-slot: slot_end does not match base + bytes")
    if entry is not None and entry != base:
        errors.append("bl33-slot: minimal LK entry must equal slot base")
    if raw_end is not None and raw_bytes is not None and raw_end != base + raw_bytes:
        errors.append("bl33-slot: raw_end does not match raw file length")
    if raw_end is not None and number(layout.get("bss") or {}, "base", "bl33-slot.bss") != raw_end:
        errors.append("bl33-slot: BSS must begin at the raw image end")

    bss = layout.get("bss") or {}
    bss_base = number(bss, "base", "bl33-slot.bss")
    bss_bytes = number(bss, "bytes", "bl33-slot.bss")
    stack = layout.get("stack") or {}
    stack_base = number(stack, "base", "bl33-slot.stack")
    stack_bytes = number(stack, "bytes", "bl33-slot.stack")
    stack_top = number(stack, "top", "bl33-slot.stack")
    if None not in (bss_base, bss_bytes, end) and bss_base + bss_bytes != end:
        errors.append("bl33-slot: BSS extent does not terminate at _end")
    if None not in (stack_base, stack_bytes, stack_top):
        if stack_base + stack_bytes != stack_top:
            errors.append("bl33-slot: stack top does not match base + bytes")
        if (bss_base is None or bss_bytes is None
                or stack_base < bss_base
                or stack_top > bss_base + bss_bytes):
            errors.append("bl33-slot: stack is outside BSS")
    if end is not None and end > expected_slot_end:
        errors.append("bl33-slot: runtime _end exceeds the 32 KiB slot")
    if None not in (headroom, end) and headroom != expected_slot_end - end:
        errors.append("bl33-slot: declared slot headroom is incorrect")

    vectors = layout.get("vectors") or {}
    vector_base = number(vectors, "base", "bl33-slot.vectors")
    vector_bytes = number(vectors, "bytes", "bl33-slot.vectors")
    if None not in (vector_base, vector_bytes, raw_end):
        if vector_base < base or vector_base + vector_bytes > raw_end:
            errors.append("bl33-slot: vector table is outside raw image")
    for field in ("boot_args_scratch", "entry_wrapper"):
        address = number(layout, field, "bl33-slot.runtime_layout")
        if address is not None and not (base <= address < (raw_end or base)):
            errors.append("bl33-slot: %s is outside raw image" % field)

    if layout.get("cacheability") not in CACHEABILITY:
        errors.append("bl33-slot: runtime cacheability is invalid")
    if layout.get("permissions") not in PERMISSIONS:
        errors.append("bl33-slot: runtime permissions are invalid")
    if layout.get("owner_approved") is not False:
        errors.append("bl33-slot: owner_approved must stay false")
    if layout.get("silicon_qualified") is not False:
        errors.append("bl33-slot: silicon_qualified must stay false")
    features = layout.get("features") or {}
    for field in ("heap", "page_table", "framebuffer", "dma"):
        if features.get(field) is not False:
            errors.append("bl33-slot: minimal profile must not claim %s" % field)

    diagnostic = layout.get("diagnostic_profile") or {}
    diagnostic_end = number(diagnostic, "runtime_end", "bl33-slot.diagnostic_profile")
    table = diagnostic.get("translation_table") or {}
    table_base = number(table, "base", "bl33-slot.diagnostic_profile.translation_table")
    table_bytes = number(table, "bytes", "bl33-slot.diagnostic_profile.translation_table")
    table_end = number(table, "end", "bl33-slot.diagnostic_profile.translation_table")
    if diagnostic.get("deployable") is not False or diagnostic.get("fits_bl33_slot") is not False:
        errors.append("bl33-slot: expanded diagnostic profile must remain non-deployable")
    if diagnostic_end is not None and diagnostic_end <= expected_slot_end:
        errors.append("bl33-slot: expanded diagnostic profile must exceed the 32 KiB slot")
    if None not in (table_base, table_bytes, table_end):
        if table_base < expected_slot_end or table_base + table_bytes != table_end:
            errors.append("bl33-slot: diagnostic translation table boundary is invalid")
        if diagnostic_end is not None and table_end > diagnostic_end:
            errors.append("bl33-slot: diagnostic translation table exceeds runtime end")

    return (layout.get("cacheability") == "unknown"
            or layout.get("permissions") == "unknown")



def check_bl33_p4_shim_layout(stage, errors):
    """Validate the exact BL33 shim linked into the active direct-SPL TOC item."""
    layout = stage.get("p4_shim_layout")
    if not isinstance(layout, dict):
        errors.append("bl33-slot: p4_shim_layout is required for the active TOC image")
        return False

    def number(obj, field, label):
        if field not in obj:
            errors.append("%s: missing %s" % (label, field))
            return None
        try:
            return to_int(obj[field], label + "." + field)
        except ValueError as exc:
            errors.append(str(exc))
            return None

    def digest(obj, label):
        value = obj.get("sha256")
        if (not isinstance(value, str) or len(value) != 64
                or any(char not in "0123456789abcdefABCDEF" for char in value)):
            errors.append("%s: missing or invalid SHA-256" % label)

    if layout.get("profile") != "p4-bl33-shim":
        errors.append("bl33-slot: p4_shim_layout profile must be p4-bl33-shim")
    artifact = layout.get("artifact")
    if not isinstance(artifact, dict):
        errors.append("bl33-slot: P4 shim artifact provenance is missing")
        return False
    for field in ("run_id", "artifact_id"):
        if not isinstance(artifact.get(field), int) or artifact[field] <= 0:
            errors.append("bl33-slot: P4 artifact %s is invalid" % field)
    for field in ("linkslot_commit", "upstream_linkslot_commit"):
        value = artifact.get(field)
        if not isinstance(value, str) or len(value) != 40:
            errors.append("bl33-slot: P4 artifact %s is not a full commit" % field)
    if artifact.get("sha256sums_verified") is not True:
        errors.append("bl33-slot: P4 shim SHA256SUMS must be verified")
    for field in ("raw", "unpadded_raw", "elf", "map"):
        item = artifact.get(field)
        if not isinstance(item, dict):
            errors.append("bl33-slot: P4 artifact %s metadata is missing" % field)
            continue
        if not isinstance(item.get("bytes"), int) or item["bytes"] <= 0:
            errors.append("bl33-slot: P4 artifact %s byte count is invalid" % field)
        digest(item, "bl33-slot P4 artifact " + field)

    base = to_int(stage["base"], "bl33-slot.base")
    slot_bytes = to_int(stage["bytes"], "bl33-slot.bytes")
    layout_base = number(layout, "base", "bl33-slot.p4_shim_layout")
    slot_size = number(layout, "slot_bytes", "bl33-slot.p4_shim_layout")
    slot_end = number(layout, "slot_end", "bl33-slot.p4_shim_layout")
    entry = number(layout, "entry", "bl33-slot.p4_shim_layout")
    raw_end = number(layout, "raw_end", "bl33-slot.p4_shim_layout")
    end = number(layout, "end", "bl33-slot.p4_shim_layout")
    headroom = number(layout, "headroom", "bl33-slot.p4_shim_layout")
    raw = artifact.get("raw") or {}
    unpadded = artifact.get("unpadded_raw") or {}
    raw_bytes = raw.get("bytes")
    unpadded_bytes = unpadded.get("bytes")
    if layout_base is not None and layout_base != base:
        errors.append("bl33-slot: P4 runtime base differs from stage base")
    if slot_size is not None and slot_size != slot_bytes:
        errors.append("bl33-slot: P4 runtime slot size differs from stage size")
    expected_slot_end = base + slot_bytes
    if slot_end is not None and slot_end != expected_slot_end:
        errors.append("bl33-slot: P4 slot_end does not match base + bytes")
    if entry is not None and entry != base:
        errors.append("bl33-slot: P4 shim entry must equal slot base")
    if raw_bytes != slot_bytes:
        errors.append("bl33-slot: P4 padded raw must occupy exactly the 32 KiB slot")
    if (raw_end is not None and isinstance(unpadded_bytes, int)
            and raw_end != base + unpadded_bytes):
        errors.append("bl33-slot: P4 raw_end does not match unpadded ELF load image")

    bss = layout.get("bss") or {}
    bss_base = number(bss, "base", "bl33-slot.p4.bss")
    bss_bytes = number(bss, "bytes", "bl33-slot.p4.bss")
    section_base = number(bss, "section_base", "bl33-slot.p4.bss")
    section_bytes = number(bss, "section_bytes", "bl33-slot.p4.bss")
    stack = layout.get("stack") or {}
    stack_base = number(stack, "base", "bl33-slot.p4.stack")
    stack_bytes = number(stack, "bytes", "bl33-slot.p4.stack")
    stack_top = number(stack, "top", "bl33-slot.p4.stack")
    if None not in (raw_end, bss_base) and bss_base != raw_end:
        errors.append("bl33-slot: P4 BSS clear range must begin at raw_end")
    if None not in (section_base, section_bytes, bss_base, bss_bytes):
        if section_base < bss_base or section_base - bss_base > 7:
            errors.append("bl33-slot: P4 BSS section alignment gap is invalid")
        if section_base + section_bytes != bss_base + bss_bytes:
            errors.append("bl33-slot: P4 BSS section does not match clear-range end")
    if None not in (bss_base, bss_bytes, stack_base) and bss_base + bss_bytes != stack_base:
        errors.append("bl33-slot: P4 stack must begin at the BSS clear-range end")
    if None not in (stack_base, stack_bytes, stack_top, end):
        if stack_base + stack_bytes != stack_top or stack_top != end:
            errors.append("bl33-slot: P4 stack extent/top does not match _end")
    if end is not None and end > expected_slot_end:
        errors.append("bl33-slot: P4 shim _end exceeds the 32 KiB slot")
    if None not in (headroom, end) and headroom != expected_slot_end - end:
        errors.append("bl33-slot: P4 declared headroom is incorrect")

    vectors = layout.get("vectors") or {}
    vector_base = number(vectors, "base", "bl33-slot.p4.vectors")
    vector_bytes = number(vectors, "bytes", "bl33-slot.p4.vectors")
    header = layout.get("header_window") or {}
    header_base = number(header, "base", "bl33-slot.p4.header_window")
    header_bytes = number(header, "bytes", "bl33-slot.p4.header_window")
    if header.get("zero_in_file") is not True:
        errors.append("bl33-slot: P4 vendor header window must remain zero in the image")
    if None not in (header_base, header_bytes, vector_base):
        if header_base != base + 4 or header_base + header_bytes != vector_base:
            errors.append("bl33-slot: P4 vendor header window does not end at vectors")
    if None not in (vector_base, vector_bytes, raw_end):
        if vector_base != base + 0x1000 or vector_base + vector_bytes > raw_end:
            errors.append("bl33-slot: P4 vector table is outside the raw image")

    for field in ("cacheability", "permissions"):
        allowed = CACHEABILITY if field == "cacheability" else PERMISSIONS
        if layout.get(field) not in allowed:
            errors.append("bl33-slot: P4 runtime %s is invalid" % field)
    if layout.get("owner_approved") is not False:
        errors.append("bl33-slot: P4 owner_approved must stay false")
    if layout.get("silicon_qualified") is not False:
        errors.append("bl33-slot: P4 silicon_qualified must stay false")
    return (layout.get("cacheability") == "unknown"
            or layout.get("permissions") == "unknown")


def check(manifest):
    errors = []
    unknown = False
    entries = []
    for stage in manifest.get("stages") or []:
        name = stage.get("name") or "<unnamed>"
        if name in PROFILE_EXPECTATIONS:
            expected_profile, expected_active = PROFILE_EXPECTATIONS[name]
            if stage.get("profile") != expected_profile:
                errors.append("%s: profile must be %s" % (name, expected_profile))
            if stage.get("active_in_direct_spl") is not expected_active:
                errors.append("%s: active_in_direct_spl must be %s"
                              % (name, expected_active))
        for field in REQUIRED:
            if field not in stage:
                errors.append("%s: missing %s" % (name, field))
        if stage.get("approved") is not False:
            errors.append("%s: approved must stay false" % name)
        if stage.get("kind") not in KINDS:
            errors.append("%s: bad kind %r" % (name, stage.get("kind")))
        if stage.get("confidence") not in CONFIDENCE:
            errors.append("%s: bad confidence %r" % (name, stage.get("confidence")))
        if stage.get("confidence") == "unknown":
            unknown = True
        if not stage.get("source"):
            errors.append("%s: empty source" % name)

        if stage.get("owner") not in OWNERS:
            errors.append("%s: bad owner %r" % (name, stage.get("owner")))
        if stage.get("owner") == "unknown":
            unknown = True
        if stage.get("lifetime") not in LIFETIMES:
            errors.append("%s: bad lifetime %r" % (name, stage.get("lifetime")))
        if stage.get("cacheability") not in CACHEABILITY:
            errors.append("%s: bad cacheability %r" % (name, stage.get("cacheability")))
        if stage.get("cacheability") == "unknown":
            unknown = True
        if stage.get("permissions") not in PERMISSIONS:
            errors.append("%s: bad permissions %r" % (name, stage.get("permissions")))
        if stage.get("permissions") == "unknown":
            unknown = True
        for field in ("writer", "reader", "executor"):
            value = stage.get(field)
            if value not in ACTORS:
                errors.append("%s: bad %s %r" % (name, field, value))
            elif value == "unknown":
                unknown = True
        additional_readers = stage.get("additional_readers", [])
        if (not isinstance(additional_readers, list)
                or any(actor not in ACTORS - {"none"} for actor in additional_readers)
                or len(set(additional_readers)) != len(additional_readers)):
            errors.append("%s: additional_readers must be a unique list of real actors" % name)
        if additional_readers and not (
                isinstance(stage.get("additional_reader_condition"), str)
                and stage["additional_reader_condition"].strip()):
            errors.append("%s: conditional additional_readers need an explicit condition" % name)
        if "additional_reader_condition" in stage and not additional_readers:
            errors.append("%s: additional_reader_condition without additional_readers" % name)
        if "unknown" in additional_readers:
            unknown = True

        if name == "bl33-slot":
            if "runtime_layout" not in stage:
                errors.append("bl33-slot: runtime_layout evidence is required")
            elif check_bl33_runtime_layout(stage, errors):
                unknown = True
            if check_bl33_p4_shim_layout(stage, errors):
                unknown = True

        reuse_fields = ("reuse_group", "phase", "reuse_evidence")
        reuse_present = [field in stage for field in reuse_fields]
        if any(reuse_present):
            if not all(reuse_present):
                errors.append("%s: reuse_group, phase and reuse_evidence must appear together" % name)
            elif (stage.get("kind") not in ("load", "runtime")
                  or not all(isinstance(stage.get(field), str) and stage[field].strip()
                             for field in reuse_fields)):
                errors.append("%s: reuse metadata is valid only on load/runtime ranges and must be non-empty" % name)

        if stage.get("kind") == "anchor":
            if "base" not in stage:
                errors.append("%s: anchor needs base" % name)
            else:
                to_int(stage["base"], name + ".base")
            if "bytes" in stage:
                errors.append("%s: an anchor must not claim an extent yet" % name)
            unknown = True
            continue
        if stage.get("kind") == "file":
            if "file_offset" not in stage:
                errors.append("%s: file stage needs file_offset" % name)
            for banned in ("base", "bytes", "entry"):
                if banned in stage:
                    errors.append(
                        "%s: a file stage cannot declare runtime %s" % (name, banned))
            continue

        if "base" not in stage or "bytes" not in stage:
            errors.append("%s: range needs base and bytes" % name)
            continue
        base = to_int(stage["base"], name + ".base")
        size = to_int(stage["bytes"], name + ".bytes")
        if size <= 0:
            errors.append("%s: empty range" % name)
        if "entry" in stage:
            entry = to_int(stage["entry"], name + ".entry")
            if entry & 3:
                errors.append("%s: entry is not 4-byte aligned" % name)
            if not (base <= entry < base + size):
                errors.append("%s: entry is outside the stage" % name)
        if "bss_base" in stage:
            bss = to_int(stage["bss_base"], name + ".bss_base")
            if bss & 7:
                errors.append("%s: BSS base is not 8-byte aligned" % name)
            if "bss_bytes" not in stage:
                errors.append("%s: bss_base without bss_bytes" % name)
        entries.append({"name": name, "kind": stage["kind"],
                        "base": base, "bytes": size})

    # The SPL linker map exposes BSS separately from the load image. Keep it
    # as an explicit runtime range so stack-growth and overlap reviews can see it.
    named_stages = {
        stage.get("name"): stage
        for stage in (manifest.get("stages") or [])
        if isinstance(stage, dict)
    }
    spl_stage = named_stages.get("spl")
    spl_bss = named_stages.get("spl-bss")
    if not isinstance(spl_stage, dict):
        errors.append("spl-bss: parent SPL load stage is missing")
    elif not isinstance(spl_bss, dict):
        errors.append("spl-bss: explicit SPL BSS runtime range is required")
    else:
        try:
            expected_base = to_int(spl_stage.get("bss_base"), "spl.bss_base")
            expected_bytes = to_int(spl_stage.get("bss_bytes"), "spl.bss_bytes")
            actual_base = to_int(spl_bss.get("base"), "spl-bss.base")
            actual_bytes = to_int(spl_bss.get("bytes"), "spl-bss.bytes")
            if (actual_base, actual_bytes) != (expected_base, expected_bytes):
                errors.append("spl-bss: runtime range must match the SPL ELF BSS metadata")
            if (spl_bss.get("kind") != "runtime"
                    or spl_bss.get("owner") != "spl"
                    or spl_bss.get("writer") != "spl"
                    or spl_bss.get("reader") != "spl"
                    or spl_bss.get("executor") != "none"):
                errors.append("spl-bss: actor/kind contract must describe SPL-owned BSS")
            if (spl_bss.get("reuse_group") != spl_stage.get("reuse_group")
                    or spl_bss.get("phase") != spl_stage.get("phase")
                    or not spl_bss.get("reuse_evidence")):
                errors.append("spl-bss: low-memory Boot0 phase reuse evidence is required")
        except ValueError as exc:
            errors.append(str(exc))

    memory_ranges = sorted(
        (e for e in entries if e["kind"] in ("load", "runtime")),
        key=lambda e: e["base"])
    for index, earlier in enumerate(memory_ranges):
        earlier_end = earlier["base"] + earlier["bytes"]
        for later in memory_ranges[index + 1:]:
            if earlier_end <= later["base"]:
                continue
            a = next(
                item for item in manifest.get("stages") or []
                if item.get("name") == earlier["name"])
            b = next(
                item for item in manifest.get("stages") or []
                if item.get("name") == later["name"])
            declared_reuse = (
                a.get("reuse_group")
                and a.get("reuse_group") == b.get("reuse_group")
                and a.get("phase") and b.get("phase")
                and a.get("phase") != b.get("phase")
                and a.get("reuse_evidence") and b.get("reuse_evidence"))
            if not declared_reuse:
                errors.append("%s overlaps %s without a proven reuse declaration"
                              % (earlier["name"], later["name"]))

    window = manifest.get("payload_window")
    if not isinstance(window, dict):
        errors.append("missing payload_window")
    else:
        wbase = to_int(window.get("base"), "payload_window.base")
        wbytes = to_int(window.get("bytes"), "payload_window.bytes")
        wstage = window.get("stage")
        match = [s for s in (manifest.get("stages") or [])
                 if s.get("name") == wstage]
        if not match:
            errors.append("payload_window.stage %r is not a stage" % wstage)
        elif (to_int(match[0].get("base"), wstage + ".base") != wbase
              or to_int(match[0].get("bytes"), wstage + ".bytes") != wbytes):
            errors.append("payload_window disagrees with stage %r" % wstage)
        target = manifest.get("payload_target_bytes")
        if target is None:
            errors.append("missing payload_target_bytes")
        else:
            want = to_int(target, "payload_target_bytes")
            status = manifest.get("payload_target_status")
            if status not in ("supported", "blocked"):
                errors.append("bad payload_target_status %r" % status)
            elif want > wbytes and status != "blocked":
                errors.append(
                    "a %d-byte target exceeds the %d-byte window and is not blocked"
                    % (want, wbytes))
            elif status == "blocked" and not manifest.get("payload_target_blocker"):
                errors.append("a blocked payload target needs a blocker reason")

    if manifest.get("memory_layout_approved") is not False:
        errors.append("memory_layout_approved must stay false")
    return errors, unknown


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True)
    parser.add_argument("--json-out")
    args = parser.parse_args(argv)

    try:
        manifest = json.load(open(args.manifest, encoding="utf-8"))
        errors, unknown = check(manifest)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print("FAIL: %s" % exc, file=sys.stderr)
        return 2

    report = {
        "schema": "h700-stage-map-report/v1",
        "verdict": "incomplete" if unknown else "checked",
        "stages": len(manifest.get("stages") or []),
        "errors": errors,
        "memory_layout_approved": False,
    }
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2, sort_keys=True)
            handle.write("\n")

    for message in errors:
        print("FAIL: %s" % message, file=sys.stderr)
    if errors:
        return 3
    if unknown:
        print("INCOMPLETE: a stage has unknown confidence")
        return 5
    print("PASS: static stage map is complete and disjoint")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
