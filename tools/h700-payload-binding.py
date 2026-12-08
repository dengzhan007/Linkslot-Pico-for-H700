#!/usr/bin/env python3
"""Check that a TOC item is bound to the project BL33 payload.

Host-only contract check. It verifies, for one raw payload and one TOC-like
package:

  * raw size is exactly the 32 KiB slot and its SHA-256 is recorded;
  * the ELF entry and the entry/vector symbols match the binding contract;
  * the AArch32 vector table at VBAR contains branch/ldr-pc slots;
  * the package carries exactly one named item, with the declared offset and
    size, and that item's bytes are the same payload;
  * the second-stage window starts outside the 32 KiB slot.

It never approves memory, never writes a card and never claims installability.
"""

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path

from parse_h700_toc1 import TOC1_MAGIC, Toc1Error, parse_toc1

ITEM_BYTES = 368
NAME_BYTES = 64
SHT_SYMTAB = 2
EHDR32 = struct.Struct("<16sHHIIIIIHHHHHH")
SHDR32 = struct.Struct("<IIIIIIIIII")
SYM32 = struct.Struct("<IIIBBH")


class CheckError(Exception):
    pass


def parse_elf32(path):
    data = Path(path).read_bytes()
    if len(data) < EHDR32.size or data[:4] != b"\x7fELF":
        raise CheckError("not an ELF file: %s" % path)
    if data[4] != 1 or data[5] != 1:
        raise CheckError("expected 32-bit little-endian ELF: %s" % path)
    fields = EHDR32.unpack_from(data, 0)
    shoff, shentsize, shnum, shstrndx = (fields[6], fields[11],
                                         fields[12], fields[13])
    if shentsize != SHDR32.size or not shnum or not shoff:
        raise CheckError("no usable section table: %s" % path)
    headers = [SHDR32.unpack_from(data, shoff + i * shentsize)
               for i in range(shnum)]
    if shstrndx >= shnum:
        raise CheckError("bad section-name index: %s" % path)
    names = data[headers[shstrndx][4]:headers[shstrndx][4] + headers[shstrndx][5]]

    def cstr(table, offset):
        end = table.find(b"\x00", offset)
        return table[offset:end if end >= 0 else len(table)].decode(
            "utf-8", "replace")

    symbols = {}
    for header in headers:
        if header[1] != SHT_SYMTAB or header[9] != SYM32.size:
            continue
        strtab = headers[header[6]]
        strings = data[strtab[4]:strtab[4] + strtab[5]]
        for index in range(header[5] // SYM32.size):
            sym = SYM32.unpack_from(data, header[4] + index * SYM32.size)
            name = cstr(strings, sym[0])
            if name:
                symbols[name] = sym[1]
    return {"entry": fields[4], "symbols": symbols}


def is_vector_opcode(word):
    if word & 0x0F000000 == 0x0A000000:
        return True
    return word & 0xFFFFF000 in (0xE59FF000, 0xE51FF000)


def parse_package(data):
    if len(data) < 64:
        raise CheckError("package is shorter than its header")
    count, total = struct.unpack_from("<II", data, 0x20)
    if not 1 <= count <= 64:
        raise CheckError("package item count %d is out of range" % count)
    if total != len(data):
        raise CheckError("package declares %d bytes, found %d"
                         % (total, len(data)))
    items = []
    for index in range(count):
        base = 64 + index * ITEM_BYTES
        if base + ITEM_BYTES > len(data):
            raise CheckError("item %d header is outside the package" % index)
        name = data[base:base + NAME_BYTES].split(b"\x00", 1)[0].decode(
            "utf-8", "replace")
        offset, size = struct.unpack_from("<II", data, base + 64)
        if offset > len(data) or size > len(data) - offset:
            raise CheckError("item %d extent is outside the package" % index)
        items.append({"name": name, "offset": offset, "size": size})
    for index, item in enumerate(items):
        for other in items[index + 1:]:
            if item["offset"] < other["offset"] + other["size"] \
                    and other["offset"] < item["offset"] + item["size"]:
                raise CheckError("items %s and %s overlap"
                                 % (item["name"], other["name"]))
    return items


def compare_toc1_to_stage_map(stage_map_path, package, parsed_toc1):
    stage_map = json.loads(Path(stage_map_path).read_text(encoding="utf-8"))
    stages = {stage["name"]: stage for stage in stage_map.get("stages", [])}
    toc_stage = stages.get("toc-package")
    if toc_stage is None:
        raise CheckError("stage map has no toc-package staging range")

    def number(value, label):
        try:
            return int(value, 0) if isinstance(value, str) else int(value)
        except (TypeError, ValueError):
            raise CheckError("%s is not an integer" % label)

    if number(toc_stage.get("bytes"), "toc-package.bytes") != len(package):
        raise CheckError("TOC package size differs from stage-map staging range")
    if toc_stage.get("profile") != "shared" or toc_stage.get("active_in_direct_spl") is not True:
        raise CheckError("toc-package must be marked shared and active in direct-SPL")

    mapping = {
        "u-boot": ("bl33-slot", 0x4A000000, "shared", True),
        "monitor": ("monitor-slot", 0x48000000, "vendor-handoff", False),
        "dtbo": ("dtbo-slot", 0x4A100000, "vendor-handoff", False),
        "dtb": ("dtb-slot", 0x4A200000, "vendor-handoff", False),
    }
    items = {item["name"]: item for item in parsed_toc1["items"]}
    result = []
    for item_name, (stage_name, expected_base, expected_profile, expected_active) in mapping.items():
        item = items.get(item_name)
        stage = stages.get(stage_name)
        if item is None:
            raise CheckError("validated TOC1 has no %s item" % item_name)
        if stage is None:
            raise CheckError("stage map has no %s range" % stage_name)
        package_offset = number(stage.get("package_offset"),
                                stage_name + ".package_offset")
        stage_bytes = number(stage.get("bytes"), stage_name + ".bytes")
        stage_base = number(stage.get("base"), stage_name + ".base")
        if package_offset != item["offset"]:
            raise CheckError("%s package offset differs from TOC1 header"
                             % stage_name)
        if stage_bytes != item["size"]:
            raise CheckError("%s size differs from TOC1 item header"
                             % stage_name)
        if stage_base != expected_base:
            raise CheckError("%s runtime base differs from vendor TOC mapping"
                             % stage_name)
        if stage.get("profile") != expected_profile:
            raise CheckError("%s execution profile differs from expected TOC path"
                             % stage_name)
        if stage.get("active_in_direct_spl") is not expected_active:
            raise CheckError("%s direct-SPL activity flag is incorrect"
                             % stage_name)
        result.append({
            "item": item_name,
            "stage": stage_name,
            "profile": expected_profile,
            "active_in_direct_spl": expected_active,
            "package_offset": item["offset"],
            "bytes": item["size"],
            "runtime_base": "0x%08x" % stage_base,
            "sha256": item["sha256"],
        })
    return {"schema": stage_map.get("schema"), "items": result}


def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", default="config/h700-payload-binding.json")
    parser.add_argument("--raw", required=True)
    parser.add_argument("--package", required=True)
    parser.add_argument("--elf")
    parser.add_argument("--pin-file")
    parser.add_argument("--json-out")
    parser.add_argument("--stage-map")
    args = parser.parse_args(argv)

    errors = []
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))
    payload = cfg["payload"]
    slot_base = int(payload["slot_base"], 0)
    slot_bytes = int(payload["slot_bytes"])
    entry = int(payload["entry"], 0)
    vbar = int(payload["vbar"], 0)
    vector_bytes = int(payload["vector_bytes"])
    item_name = cfg["toc"]["item"]
    package_bytes = int(cfg["toc"]["package_bytes"])
    alignment = int(cfg["toc"]["item_offset_alignment"])
    stage_base = int(cfg["second_stage"]["base"], 0)

    raw = Path(args.raw).read_bytes()
    package = Path(args.package).read_bytes()
    raw_sha = hashlib.sha256(raw).hexdigest()
    package_sha = hashlib.sha256(package).hexdigest()
    toc1_info = None
    parsed_toc1 = None
    toc1_stage_map = None
    if package[:16] == TOC1_MAGIC:
        try:
            parsed_toc1 = parse_toc1(package)
            toc1_info = {
                "validated": True,
                "stored_checksum": parsed_toc1["stored_checksum"],
                "item_count": parsed_toc1["declared_item_count"],
            }
        except Toc1Error as exc:
            errors.append("Allwinner TOC1 validation failed: %s" % exc)

    if args.stage_map:
        if parsed_toc1 is None:
            errors.append("stage-map extent binding requires a valid Allwinner TOC1")
        else:
            try:
                toc1_stage_map = compare_toc1_to_stage_map(
                    args.stage_map, package, parsed_toc1)
                toc1_info["stage_map_checked"] = True
                toc1_info["stage_map_schema"] = toc1_stage_map["schema"]
            except (CheckError, OSError, json.JSONDecodeError) as exc:
                errors.append("TOC1/stage-map extent mismatch: %s" % exc)

    if len(raw) != slot_bytes:
        errors.append("raw is %d bytes, expected %d" % (len(raw), slot_bytes))
    if len(package) != package_bytes:
        errors.append("package is %d bytes, expected %d"
                      % (len(package), package_bytes))
    if stage_base < slot_base + slot_bytes:
        errors.append("second-stage base %#x overlaps the 32 KiB slot"
                      % stage_base)

    vector_offset = vbar - slot_base
    if vector_offset < 0 or vector_offset + vector_bytes > len(raw):
        errors.append("vector base %#x is outside the payload" % vbar)
    else:
        for index in range(vector_bytes // 4):
            word = struct.unpack_from("<I", raw, vector_offset + index * 4)[0]
            if not is_vector_opcode(word):
                errors.append("vector slot %d is not a branch: %#010x"
                              % (index, word))

    entry_symbol = payload.get("entry_symbol")
    vbar_symbol = payload.get("vbar_symbol")
    if args.elf:
        elf = parse_elf32(args.elf)
        if elf["entry"] != entry:
            errors.append("ELF entry %#x is not %#x" % (elf["entry"], entry))
        if entry_symbol and elf["symbols"].get(entry_symbol) != entry:
            errors.append("%s is not at %#x" % (entry_symbol, entry))
        if vbar_symbol and elf["symbols"].get(vbar_symbol) != vbar:
            errors.append("%s is not at %#x" % (vbar_symbol, vbar))

    pin_sha = None
    pin_path = args.pin_file or cfg.get("pin_file")
    if pin_path:
        pin_sha = Path(pin_path).read_text(encoding="utf-8").strip()
        if len(pin_sha) != 40:
            errors.append("baseline pin is not a 40-character SHA")

    item = None
    try:
        items = parse_package(package)
        matches = [i for i in items if i["name"] == item_name]
        if len(matches) != 1:
            errors.append("expected one %r item, found %d"
                          % (item_name, len(matches)))
        else:
            item = matches[0]
            if item["offset"] % alignment:
                errors.append("item offset %#x is not %d-byte aligned"
                              % (item["offset"], alignment))
            if item["size"] != len(raw):
                errors.append("item size %d is not the payload size %d"
                              % (item["size"], len(raw)))
            if item["offset"] + item["size"] > len(package):
                errors.append("item extent exceeds the package")
            else:
                item_sha = hashlib.sha256(
                    package[item["offset"]:item["offset"] + item["size"]]
                ).hexdigest()
                if item_sha != raw_sha:
                    errors.append("item bytes do not match the payload SHA")
    except CheckError as exc:
        errors.append(str(exc))

    manifest = {
        "schema": "h700-payload-binding/v1",
        "payload": {
            "kind": payload["kind"],
            "raw_bytes": len(raw),
            "sha256": raw_sha,
            "slot_base": payload["slot_base"],
            "slot_bytes": slot_bytes,
            "entry": payload["entry"],
            "vbar": payload["vbar"],
        },
        "toc1": toc1_info,
        "toc1_stage_map": toc1_stage_map,
        "toc": {
            "item": item_name,
            "package_bytes": len(package),
            "sha256": package_sha,
            "item_offset": None if item is None else item["offset"],
            "item_size": None if item is None else item["size"],
        },
        "second_stage": cfg["second_stage"],
        "pin": None if pin_sha is None else {"sha": pin_sha},
        "errors": errors,
        "memory_layout_approved": False,
        "installable": False,
        "produces_image": False,
    }

    if args.json_out:
        Path(args.json_out).write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n",
            encoding="utf-8")
    print(json.dumps(manifest, sort_keys=True))

    if errors:
        return 5 if any("item" in e or "package" in e for e in errors) else 4
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
