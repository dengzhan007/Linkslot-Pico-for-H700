#!/usr/bin/env python3
"""Decode GNU build-id notes from the read-only RG34XX kernel inventory text."""

from __future__ import annotations

import argparse
import json
import re
import struct
from pathlib import Path
from typing import Any

HEX_BYTES_LINE = re.compile(r"^\s*(?:[0-9a-fA-F]{2}(?:\s+|$))+$")
NOTES_SHA_LINE = re.compile(r"^([0-9a-fA-F]{64})\s+/sys/kernel/notes\s*$")


def extract_notes_bytes(report_text: str) -> bytes:
    """Recover bytes emitted by od under kernel_notes_first_256_bytes_hex."""
    lines = report_text.splitlines()
    try:
        start = lines.index("[kernel_notes_first_256_bytes_hex]") + 1
    except ValueError:
        return b""

    octets: list[str] = []
    for line in lines[start:]:
        if not line.strip():
            if octets:
                continue
            continue
        if HEX_BYTES_LINE.fullmatch(line):
            octets.extend(line.split())
            continue
        if octets:
            break
    try:
        return bytes.fromhex("".join(octets))
    except ValueError:
        return b""


def iter_elf_notes(data: bytes):
    """Yield structurally valid ELF notes from a captured Linux notes prefix."""
    cursor = 0
    while cursor + 12 <= len(data):
        namesz, descsz, note_type = struct.unpack_from("<III", data, cursor)
        if namesz == 0 and descsz == 0 and note_type == 0:
            break
        name_start = cursor + 12
        name_end = name_start + namesz
        desc_start = (name_end + 3) & ~3
        desc_end = desc_start + descsz
        if name_end > len(data) or desc_end > len(data):
            break
        name = data[name_start:name_end].rstrip(b"\0")
        descriptor = data[desc_start:desc_end]
        yield {
            "offset": cursor,
            "name": name.decode("ascii", errors="replace"),
            "type": note_type,
            "type_name": "NT_GNU_BUILD_ID" if name == b"GNU" and note_type == 3 else None,
            "name_size": namesz,
            "descriptor_size": descsz,
            "descriptor_hex": descriptor.hex(),
        }
        cursor = (desc_end + 3) & ~3


def parse_kernel_notes_report(report_text: str) -> dict[str, Any]:
    notes_sha = None
    for line in report_text.splitlines():
        match = NOTES_SHA_LINE.match(line.strip())
        if match:
            notes_sha = match.group(1).lower()
            break

    notes_bytes = extract_notes_bytes(report_text)
    build_note = next(
        (
            note for note in iter_elf_notes(notes_bytes)
            if note["name"] == "GNU" and note["type"] == 3
        ),
        None,
    )
    kernel_release_line = next(
        (line.strip() for line in report_text.splitlines()
         if line.startswith("Linux ") and re.search(r"\\s#[0-9]+\\s", line)),
        None,
    )
    return {
        "schema_version": 1,
        "status": "decoded" if build_note else (
            "notes_unavailable" if not notes_bytes else "gnu_build_id_not_found"
        ),
        "kernel_release_line": kernel_release_line,
        "kernel_notes_sha256": notes_sha,
        "build_id": build_note["descriptor_hex"] if build_note else None,
        "build_id_source": (
            "/sys/kernel/notes: ELF NT_GNU_BUILD_ID note"
            if build_note else None
        ),
        "build_id_note": build_note,
        "captured_note_prefix_bytes": len(notes_bytes),
        "interpretation": (
            "Identifies the running linked kernel build; it does not reveal the "
            "source commit or prove that a matching source tree is available."
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Decode the GNU build ID from kernel-driver-provenance.txt."
    )
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()

    report_text = args.input.read_text(encoding="utf-8", errors="replace")
    result = parse_kernel_notes_report(report_text)
    result["input_file"] = args.input.name
    output = args.output or args.input.with_name("kernel-build-id.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"kernel_build_id_status={result['status']}")
    if result["build_id"]:
        print(f"kernel_build_id={result['build_id']}")
    print(f"output={output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
