#!/usr/bin/env python3
"""Build the direct-handoff SPL on a plain Linux runner (no Docker).

BaseOS' build-early-mmc.py prepares the U-Boot tree and then runs one shell
command through `docker exec`. This driver keeps the preparation code and
replaces only that execution step with a local shell, so the same source
transformations are used.

The vendor-handoff source is patched first: the monitor copy is removed and
baseos_direct_handoff() is called after the payload has been copied.
"""

import argparse
import shlex
import struct
import hashlib
import json
import importlib.util
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def a64_const_hits(blob, target):
    """Find where a 32-bit constant is materialised by movz/movk pairs.

    AArch64 cannot encode an arbitrary 32-bit FNV value as one immediate;
    reconstruct MOVZ/MOVK pairs and inspect the W-register compare operand.
    """
    hits = []
    state = {}
    for offset in range(0, len(blob) - 3, 4):
        word = int.from_bytes(blob[offset:offset + 4], "little")
        rd = word & 31
        if (word & 0x7F800000) == 0x52800000:      # MOVZ Wd, #imm16, lsl #hw*16
            imm = (word >> 5) & 0xFFFF
            hw = (word >> 21) & 3
            state[rd] = imm << (16 * hw)
        elif (word & 0x7F800000) == 0x72800000:    # MOVK Wd, #imm16, lsl #hw*16
            imm = (word >> 5) & 0xFFFF
            hw = (word >> 21) & 3
            state[rd] = (state.get(rd, 0) & ~(0xFFFF << (16 * hw))) | (imm << (16 * hw))
        else:
            continue
        if state.get(rd) == target:
            hits.append(offset)
    return hits


DEFINE_FNV = re.compile(r"-DBASEOS_TOC_FNV=(0x[0-9a-fA-F]+)")

OUTPUT_DIR = None

def fnv1a32(data):
    value = 2166136261
    for byte in data:
        value = ((value ^ byte) * 16777619) & 0xFFFFFFFF
    return value

def fnv_preimage_constant(value, prime=16777619):
    """Return x such that (x * prime) mod 2^32 == value."""
    modulus = 1 << 32
    return (value * pow(prime, -1, modulus)) & 0xFFFFFFFF
FALLBACK_INSN = re.compile(
    r"^\s*([0-9a-fA-F]+):\s+(?:[0-9a-fA-F]{8}\s+)?([a-z][a-z0-9.]*)\s*(.*)$")


def command_blocks(text):
    """Split build-commands.txt into the commands that were actually run."""
    blocks = []
    current = []
    for line in text.splitlines():
        if line.strip() == "---":
            blocks.append("\n".join(current))
            current = []
        else:
            current.append(line)
    if current and any(current):
        blocks.append("\n".join(current))
    return blocks


def instruction_lines(text):
    """Yield (offset, mnemonic, operands, raw) from GNU or LLVM objdump output."""
    for line in text.splitlines():
        raw = line.rstrip()
        # objdump appends the decoded value or symbol as a comment. Strip it
        # before splitting operands, otherwise `mov w2, #0x89ec // #35212`
        # yields an immediate of "0x89ec // #35212" and the low half of the
        # constant is silently dropped.
        line = line.split("//")[0].split(";")[0]
        fields = line.split("\t")
        if len(fields) >= 3 and fields[0].strip().endswith(":"):
            try:
                offset = int(fields[0].strip()[:-1], 16)
            except ValueError:
                pass
            else:
                mnemonic = fields[2].strip().split()[0] if fields[2].strip() else ""
                operands = "\t".join(fields[3:]).strip()
                if not operands and len(fields[2].split()) > 1:
                    operands = " ".join(fields[2].split()[1:])
                yield offset, mnemonic, operands, raw
                continue
        match = FALLBACK_INSN.match(line)
        if match:
            yield (int(match.group(1), 16), match.group(2),
                   match.group(3).strip(), raw)


def compared_constants(disasm, both_sides=False):
    """Decode a 32-bit compare constant; object mode keeps the original W0-left shape."""
    state = {}
    out = []
    for offset, mnemonic, operands, raw in instruction_lines(disasm):
        parts = [part.strip() for part in operands.split(",")]
        if mnemonic in ("mov", "movz", "movk") and len(parts) >= 2:
            register = parts[0].lower()
            # X-register values are address/range checks; never truncate them to W.
            if not register.startswith("w"):
                state.pop(register, None)
                continue
            immediate_text = parts[1].lstrip("#")
            try:
                immediate = int(immediate_text, 0)
            except ValueError:
                state.pop(register, None)
                continue
            shift = 0
            if len(parts) >= 3:
                shift_match = re.search(r"lsl\s*#?(\d+)", parts[2], re.IGNORECASE)
                if shift_match:
                    shift = int(shift_match.group(1))
            if mnemonic == "movk":
                previous = state.get(register, {"value": 0, "sources": []})
                mask = (0xFFFF << shift) & 0xFFFFFFFF
                value = ((previous["value"] & ~mask)
                         | ((immediate & 0xFFFF) << shift))
                sources = previous["sources"] + [raw]
            else:
                value = (immediate << shift) & 0xFFFFFFFF
                sources = [raw]
            state[register] = {"value": value, "sources": sources}
        elif mnemonic == "cmp" and len(parts) == 2:
            left, right = parts[0].lower(), parts[1].lower()
            if not (left.startswith("w") and right.startswith("w")):
                continue
            if not both_sides:
                if left != "w0" or right not in state:
                    continue
                constant_register, compared_register = right, left
            elif left in state and right not in state:
                constant_register, compared_register = left, right
            elif right in state and left not in state:
                constant_register, compared_register = right, left
            else:
                continue
            value = state[constant_register]["value"] & 0xFFFFFFFF
            # The package FNV guard is a full-width 32-bit constant. This excludes
            # small loop bounds and keeps pointer compares out of the report.
            if value <= 0xFFFF:
                continue
            out.append({
                "register": constant_register,
                "compared_register": compared_register,
                "value": value,
                "offset": offset,
                "sources": state[constant_register]["sources"],
            })
    return out


def preprocess_defines(cmd_text, cwd):
    """Run the object's own compiler line with -E -dM to read final macros.

    The .cmd file proves which -D reached the compiler; preprocessing proves
    what the macro actually expands to after every forced include. If the two
    disagree, a header redefines BASEOS_TOC_FNV.
    """
    line = next((l for l in cmd_text.splitlines() if l.startswith("cmd_")), "")
    if ":=" not in line:
        return None
    try:
        args = shlex.split(line.split(":=", 1)[1].strip())
    except ValueError:
        return None
    kept = []
    index = 0
    while index < len(args):
        arg = args[index]
        if arg == "-c":
            index += 1
            continue
        if arg == "-o":
            index += 2
            continue
        if arg in ("-MMD", "-MP", "-MD"):
            index += 1
            continue
        if arg == "-MF":
            index += 2
            continue
        if arg.startswith("-Wp,-MMD"):
            index += 1
            continue
        kept.append(arg)
        index += 1
    if not kept:
        return None
    command = kept[:-1] + ["-E", "-dM", kept[-1]]
    try:
        result = subprocess.run(command, capture_output=True, text=True,
                                cwd=str(cwd))
    except OSError as exc:
        return {"command": command, "error": str(exc)}
    return {"command": command,
            "macros": [l for l in result.stdout.splitlines()
                       if l.startswith("#define BASEOS")],
            "stderr": result.stderr[-1500:]}


def emit_build_inputs(package, boot0, out, argv, started, both_sides=False,
                      allow_unmatched_toc_fnv=False):
    """Record what this build actually consumed, in verifiable form.

    BASEOS_TOC_FNV is a -D flag computed as fnv1a32(package bytes); the same
    value must be reachable in the produced ELF, so it is searched there too.
    """
    pkg = package.read_bytes()
    fnv = fnv1a32(pkg)
    fnv_prime = 16777619
    preimage = fnv_preimage_constant(fnv, fnv_prime)
    elf = out / "u-boot-2026.10/spl/u-boot-spl"
    blob = elf.read_bytes() if elf.exists() else b""
    compare_constants = sorted({fnv, preimage})
    offsets = []
    for compare_constant in compare_constants:
        needle = struct.pack("<I", compare_constant)
        cursor = 0
        while len(offsets) < 16:
            index = blob.find(needle, cursor)
            if index < 0:
                break
            offsets.append(index)
            cursor = index + 4
    # AArch64 materialises 32-bit constants as movz/movk pairs, so a byte scan
    # alone can miss the value; rebuild immediates when capstone is present.
    try:
        import capstone
        md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
        md.skipdata = True
        pending = {}
        for insn in md.disasm(blob, 0):
            if insn.mnemonic not in ("movz", "movk"):
                continue
            parts = insn.op_str.split(",")
            if len(parts) < 2:
                continue
            reg = parts[0].strip()
            try:
                imm = int(parts[1].strip().lstrip("#"), 0)
            except ValueError:
                continue
            shift = 0
            if len(parts) > 2 and "lsl" in parts[2]:
                try:
                    shift = int(parts[2].split("#")[1], 0)
                except (IndexError, ValueError):
                    shift = 0
            if insn.mnemonic == "movz":
                pending[reg] = (imm & 0xFFFF) << shift
            else:
                pending[reg] = pending.get(reg, 0) | ((imm & 0xFFFF) << shift)
            if pending.get(reg) in compare_constants:
                offsets.append(-insn.address)
    except ImportError:
        pass

    commands = ""
    cmd_file = out.parent / "build-commands.txt"
    if cmd_file.exists():
        commands = cmd_file.read_text(errors="replace")
    defines = sorted(set(re.findall(
        r"-DBASEOS_[A-Z0-9_]+=0x[0-9a-fA-F]+", commands)))
    define_values = []
    seen = set()
    for index, block in enumerate(command_blocks(commands), 1):
        for match in DEFINE_FNV.finditer(block):
            value = int(match.group(1), 16)
            if (index, value) in seen:
                continue
            seen.add((index, value))
            define_values.append({"value": value, "command_index": index})
    toc_define = define_values[-1]["value"] if define_values else None
    candidates = sorted(out.glob("**/baseos_vendor_handoff.o"))
    obj = candidates[0] if candidates else out / "missing-baseos_vendor_handoff.o"
    obj_blob = obj.read_bytes() if obj.exists() else b""
    obj_word_hits = a64_const_hits(obj_blob, fnv)
    elf_word_hits = a64_const_hits(blob, fnv)
    obj_hits = obj_blob.count(needle) + len(obj_word_hits)
    if elf_word_hits:
        offsets.extend(elf_word_hits)
    disasm_note = None
    disasm_text = None
    symbols = []
    if obj.exists():
        for tool, extra in (("aarch64-linux-gnu-objdump", ["-d"]),
                            ("llvm-objdump", ["-d"])):
            try:
                out_text = subprocess.run([tool, *extra, str(obj)],
                                          capture_output=True, text=True).stdout
            except OSError:
                continue
            if out_text:
                (out / "handoff.disasm.txt").write_text(
                    out_text, encoding="utf-8")
                disasm_text = out_text
                disasm_note = "handoff.disasm.txt (%d bytes)" % len(out_text)
                halves = (fnv & 0xFFFF, (fnv >> 16) & 0xFFFF)
                counts = ["%04x=%d" % (half, out_text.lower().count("%04x" % half))
                          for half in halves]
                print("disasm package FNV halves: %s" % ", ".join(counts))
                break
        for tool in ("aarch64-linux-gnu-nm", "llvm-nm"):
            try:
                sym = subprocess.run([tool, str(obj)],
                                     capture_output=True, text=True).stdout
            except OSError:
                continue
            if sym:
                symbols = [line.split()[-1] for line in sym.splitlines()
                           if line.strip()]
                break
    compared = compared_constants(disasm_text or "", both_sides=both_sides)
    compared_values = [entry["value"] for entry in compared]
    elf_disasm_text = None
    elf_compared = []
    if elf.exists():
        for tool in ("aarch64-linux-gnu-objdump", "llvm-objdump"):
            try:
                elf_text = subprocess.run(
                    [tool, "-d", str(elf)], capture_output=True,
                    text=True).stdout
            except OSError:
                continue
            if elf_text:
                elf_disasm_text = elf_text
                elf_compared = compared_constants(elf_text, both_sides=both_sides)
                break
    elf_compared_values = [entry["value"] for entry in elf_compared]
    # U-Boot's kbuild records the exact compiler invocation in a .cmd file.
    # If that file names a different -DBASEOS_TOC_FNV than build-commands.txt,
    # the flag was rewritten between the shell line and the compiler.
    obj_cmd = obj.with_name("." + obj.name + ".cmd")
    obj_cmd_record = None
    obj_cmd_text = ""
    macro_probe = None
    if obj_cmd.exists():
        obj_cmd_text = obj_cmd.read_text(errors="replace")
        (out / "handoff.o.cmd").write_text(obj_cmd_text, encoding="utf-8")
        obj_cmd_record = {
            "path": str(obj_cmd),
            "define_flags": sorted(set(re.findall(
                r"-DBASEOS_[A-Z0-9_]+=[^ \t\\'\"]+", obj_cmd_text))),
        }
        macro_probe = preprocess_defines(
            obj_cmd_text, out / "u-boot-2026.10")
    obj_mtime = obj.stat().st_mtime if obj.exists() else None
    stale = obj_mtime is not None and obj_mtime < started - 120.0
    source = (out / "u-boot-2026.10/arch/arm/mach-sunxi"
              / "baseos_vendor_handoff.c")
    source_text = source.read_text(errors="replace") if source.exists() else ""
    source_fnv_proof = (
        "static u32 fnv(" in source_text
        and "16777619u" in source_text
        and "fnv(package," in source_text
        and "!= BASEOS_TOC_FNV" in source_text)
    direct_match = fnv in compared_values
    inverse_match = preimage in compared_values
    object_match = direct_match or (
        inverse_match and source_fnv_proof
        and ((preimage * fnv_prime) & 0xFFFFFFFF) == fnv)
    elf_direct_match = fnv in elf_compared_values
    elf_inverse_match = preimage in elf_compared_values
    elf_match = elf_direct_match or (
        elf_inverse_match and source_fnv_proof
        and ((preimage * fnv_prime) & 0xFFFFFFFF) == fnv)
    match = object_match and elf_match
    comparison_mode = (
        "direct-post-multiply" if direct_match else
        "pre-multiply-modular-inverse" if object_match else "unmatched")
    # build-early-mmc copies the package it will hash into the build output.
    # If that staged copy differs from the file this audit read, the build did
    # not consume the package the manifest describes.
    staged = out / "handoff-package.bin"
    staged_blob = staged.read_bytes() if staged.exists() else b""
    staged_fnv = fnv1a32(staged_blob) if staged_blob else None
    verification = {
        "package_fnv": fnv,
        "match": match,
        "comparison_mode": comparison_mode,
        "expected_object_compare_constants": [
            "0x%08x" % fnv, "0x%08x" % preimage],
        "fnv_prime": fnv_prime,
        "fnv_prime_inverse_mod_2_32": pow(fnv_prime, -1, 1 << 32),
        "preimage": preimage,
        "preimage_roundtrip": (preimage * fnv_prime) & 0xFFFFFFFF,
        "source_fnv_u32_multiply_proof": source_fnv_proof,
        "object_match": object_match,
        "elf_match": elf_match,
        "elf_compared": elf_compared,
        "object_compared": compared,
        "object_constant_count": len(compared),
        "elf_constant_count": len(elf_compared),
        "object_candidates": [str(path) for path in candidates],
        "stale_object": stale,
        "object_mtime": obj_mtime,
        "build_started": started,
        "staged_package_fnv": staged_fnv,
        "staged_matches_package": staged_blob == pkg,
    }
    record = {
        "schema": "h700-spl-build-inputs/v1",
        "argv": list(argv),
        "package": {
            "path": str(package),
            "bytes": len(pkg),
            "sha256": hashlib.sha256(pkg).hexdigest(),
            "fnv1a32": fnv,
        },
        "boot0": {
            "path": str(boot0),
            "bytes": boot0.stat().st_size,
            "sha256": hashlib.sha256(boot0.read_bytes()).hexdigest(),
        },
        "defines": defines,
        "toc_fnv_define": toc_define,
        "toc_define_values": define_values,
        "object": {"path": str(obj), "bytes": len(obj_blob),
                   "constant_hits": obj_hits, "symbols": symbols,
                   "compared_constants": compared,
                   "elf_compared_constants": elf_compared,
                   "cmd": obj_cmd_record,
                   "macro_probe": macro_probe,
                   "disasm": disasm_note},
        "verification": verification,
        "fnv_note": "byte-wise fnv1a32; the optimized object may compare the pre-multiply value against the modular-inverse preimage of the expected post-multiply FNV constant",
        "elf": {
            "path": str(elf),
            "sha256": hashlib.sha256(blob).hexdigest() if blob else None,
            "constant_offsets": offsets,
        },
    }
    if not match and allow_unmatched_toc_fnv:
        verification["match"] = None
        verification["toc_fnv_audit"] = "not-applicable-before-package-read"
        verification["toc_read_performed"] = False
        verification["reason"] = (
            "snapshot-halt parks after DRAM init and before TOC package read; "
            "the TOC FNV guard is intentionally preprocessed out")
        record["verification"] = verification
        record["diagnostic_mode"] = "halt-before-toc-read"
        (out / "build-inputs.json").write_text(
            json.dumps(record, indent=2, sort_keys=True), encoding="utf-8")
        print("::notice::TOC FNV audit is not applicable: snapshot-halt exits before TOC read")
        return
    (out / "build-inputs.json").write_text(
        json.dumps(record, indent=2, sort_keys=True), encoding="utf-8")
    print("build-inputs: package fnv 0x%08x, compared %s, elf hits %d, "
          "obj hits %d, symbols %d"
          % (fnv,
             ",".join("0x%08x" % value for value in compared_values) or "none",
             len(offsets), obj_hits, len(symbols)))
    if not match:
        observed = (", ".join("0x%08x" % value for value in compared_values)
                    or "none")
        recorded = (", ".join("0x%08x@cmd%d" % (entry["value"],
                                                entry["command_index"])
                              for entry in define_values) or "none")
        print("::error::TOC FNV constant mismatch: the package is 0x%08x but "
              "the object compares %s" % (fnv, observed))
        print("::error::recorded -DBASEOS_TOC_FNV values: %s" % recorded)
        print("::error::object mtime %s, build started %.3f, stale %s"
              % ("missing" if obj_mtime is None else "%.3f" % obj_mtime,
                 started, stale))
        print("::error::staged package fnv %s, staged==recorded %s, "
              "object candidates %d"
              % ("missing" if staged_fnv is None else "0x%08x" % staged_fnv,
                 staged_blob == pkg, len(candidates)))
        print("::error::object %s" % obj)
        if obj_cmd_record is None:
            print("::error::kbuild .cmd file for the object was not found")
        else:
            print("::error::kbuild .cmd defines: %s"
                  % (", ".join(obj_cmd_record["define_flags"]) or "none"))
        if macro_probe is not None:
            if macro_probe.get("error"):
                print("::error::macro probe failed: %s"
                      % macro_probe["error"])
            else:
                print("::error::final BASEOS macros: %s"
                      % ("; ".join(macro_probe.get("macros") or [])
                         or "none"))
                if macro_probe.get("stderr"):
                    print("::error::macro probe stderr: %s"
                          % macro_probe["stderr"].replace("\n", " ")[-500:])
        # Re-run the recorded compile into a side object. If the repro encodes
        # the right value, the audited object was not produced by this exact
        # command/source pair.
        source = (out / "u-boot-2026.10/arch/arm/mach-sunxi"
                  / "baseos_vendor_handoff.c")
        repro_info = {}
        if source.exists():
            source_text = source.read_text(errors="replace")
            source_copy = out / "handoff-source.c"
            source_copy.write_text(source_text, encoding="utf-8")
            repro_info["source_path"] = str(source.relative_to(out))
            repro_info["source_sha256"] = hashlib.sha256(
                source.read_bytes()).hexdigest()

            diagnostic_values = {fnv}
            if toc_define is not None:
                diagnostic_values.add(toc_define)
            diagnostic_values.update(entry["value"] for entry in compared)
            needles = set()
            for value in diagnostic_values:
                needles.add("0x%08x" % value)
                needles.add(str(value))
                needles.add("%04x" % (value & 0xFFFF))
                needles.add("%04x" % ((value >> 16) & 0xFFFF))
            needles = {needle.lower() for needle in needles}
            repro_info["diagnostic_values"] = [
                "0x%08x" % value for value in sorted(diagnostic_values)]
            repro_info["toc_source_lines"] = [
                "%d: %s" % (number, line.strip())
                for number, line in enumerate(source_text.splitlines(), 1)
                if ("BASEOS_TOC_FNV" in line
                    or "fnv(package" in line
                    or any(needle in line.lower() for needle in needles))]

        if obj_cmd.exists() and source.exists() and ":=" in obj_cmd_text:
            cmd_line = next((line for line in obj_cmd_text.splitlines()
                             if line.startswith("cmd_")), "")
            if cmd_line:
                args = shlex.split(cmd_line.split(":=", 1)[1].strip())
                repro = out / "handoff-repro.o"
                if "-o" in args:
                    args[args.index("-o") + 1] = str(repro)
                try:
                    built = subprocess.run(
                        args, cwd=str(out / "u-boot-2026.10"),
                        capture_output=True, text=True)
                    repro_info["repro_returncode"] = built.returncode
                    if built.returncode:
                        repro_info["repro_error"] = (built.stderr or "")[-1200:]

                    cleaned = []
                    index = 0
                    while index < len(args):
                        arg = args[index]
                        if arg == "-c":
                            index += 1
                            continue
                        if arg == "-o":
                            index += 2
                            continue
                        if arg in ("-MMD", "-MP", "-MD"):
                            index += 1
                            continue
                        if arg == "-MF":
                            index += 2
                            continue
                        if arg.startswith("-Wp,-MMD"):
                            index += 1
                            continue
                        cleaned.append(arg)
                        index += 1

                    if cleaned:
                        asm = out / "handoff.s"
                        asm_command = cleaned[:-1] + ["-S", "-o", str(asm), cleaned[-1]]
                        repro_info["asm_command"] = asm_command
                        asm_result = subprocess.run(
                            asm_command, cwd=str(out / "u-boot-2026.10"),
                            capture_output=True, text=True)
                        repro_info["asm_returncode"] = asm_result.returncode
                        if asm_result.returncode:
                            repro_info["asm_error"] = (asm_result.stderr or "")[-1200:]
                        if asm.exists():
                            asm_text = asm.read_text(errors="replace")
                            asm_needles = needles
                            repro_info["asm_literals"] = [
                                line.strip() for line in asm_text.splitlines()
                                if ("cmp" in line.lower()
                                    or any(needle in line.lower()
                                           for needle in asm_needles))][:32]

                        o0_asm = out / "handoff-O0.s"
                        o0_base = [
                            arg for arg in cleaned[:-1]
                            if not (arg == "-O" or (arg.startswith("-O") and len(arg) > 2))
                        ]
                        o0_command = o0_base + [
                            "-O0", "-S", "-o", str(o0_asm), cleaned[-1]
                        ]
                        repro_info["o0_command"] = o0_command
                        o0_result = subprocess.run(
                            o0_command, cwd=str(out / "u-boot-2026.10"),
                            capture_output=True, text=True)
                        repro_info["o0_returncode"] = o0_result.returncode
                        if o0_result.returncode:
                            repro_info["o0_error"] = (o0_result.stderr or "")[-1200:]
                        if o0_asm.exists():
                            o0_text = o0_asm.read_text(errors="replace")
                            repro_info["o0_compared"] = [
                                "0x%08x" % entry["value"]
                                for entry in compared_constants(o0_text, both_sides=True)
                                if entry["value"] in (fnv, preimage)]
                            repro_info["o0_assembly_sha256"] = hashlib.sha256(
                                o0_asm.read_bytes()).hexdigest()

                        original_dump = out / "handoff.original"
                        optimized_dump = out / "handoff.optimized"
                        dump_object = out / "handoff-dump.o"
                        dump_command = cleaned[:-1] + [
                            "-fdump-tree-all",
                            "-fdump-tree-original=" + str(original_dump),
                            "-fdump-tree-optimized=" + str(optimized_dump),
                            "-c", "-o", str(dump_object), cleaned[-1]
                        ]
                        repro_info["tree_dump_command"] = dump_command
                        dump_result = subprocess.run(
                            dump_command, cwd=str(out / "u-boot-2026.10"),
                            capture_output=True, text=True)
                        repro_info["tree_dump_returncode"] = dump_result.returncode
                        if dump_result.returncode:
                            repro_info["tree_dump_error"] = (dump_result.stderr or "")[-1200:]
                        dump_needles = {
                            "baseos_toc_fnv", "fnv(package",
                            "0x%08x" % fnv, str(fnv),
                        }
                        for entry in compared:
                            dump_needles.add("0x%08x" % entry["value"])
                            dump_needles.add(str(entry["value"]))
                        for dump_name, dump_path in (
                                ("original", original_dump),
                                ("optimized", optimized_dump)):
                            if dump_path.exists():
                                dump_lines = dump_path.read_text(
                                    errors="replace").splitlines()
                                repro_info.setdefault("tree_dump_lines", {})[dump_name] = [
                                    "%d: %s" % (number, line.strip())
                                    for number, line in enumerate(dump_lines, 1)
                                    if any(needle in line.lower()
                                           for needle in dump_needles)][:60]

                        pass_dump_dir = out / "tree-passes"
                        pass_dump_summary = []
                        for pass_path in sorted(out.rglob("*")):
                            if not pass_path.is_file() or not re.search(r"\.\d+t\.", pass_path.name):
                                continue
                            if pass_dump_dir in pass_path.parents:
                                continue
                            pass_text = pass_path.read_text(errors="replace")
                            matching = [
                                "%d: %s" % (number, line.strip())
                                for number, line in enumerate(pass_text.splitlines(), 1)
                                if any(needle in line.lower() for needle in dump_needles)
                            ]
                            if not matching:
                                continue
                            pass_dump_dir.mkdir(parents=True, exist_ok=True)
                            destination = pass_dump_dir / pass_path.name
                            destination.write_bytes(pass_path.read_bytes())
                            has_expected = any(
                                str(fnv) in line or ("0x%08x" % fnv) in line.lower()
                                for line in matching)
                            has_wrong = any(
                                str(entry["value"]) in line
                                or ("0x%08x" % entry["value"]) in line.lower()
                                for entry in compared for line in matching
                                if entry["value"] != fnv)
                            pass_dump_summary.append({
                                "file": str(pass_path.relative_to(out)),
                                "expected_constant": has_expected,
                                "object_compare_constant": has_wrong,
                                "matching_lines": matching[:8],
                            })
                        repro_info["tree_pass_summary"] = pass_dump_summary
                        repro_info["first_pass_with_object_constant"] = next(
                            (entry["file"] for entry in pass_dump_summary
                             if entry["object_compare_constant"]), None)
                        pre = out / "handoff.i"
                        pre_command = cleaned[:-1] + ["-E", "-dD", "-o", str(pre), cleaned[-1]]
                        repro_info["preprocess_command"] = pre_command
                        pre_result = subprocess.run(
                            pre_command, cwd=str(out / "u-boot-2026.10"),
                            capture_output=True, text=True)
                        repro_info["preprocess_returncode"] = pre_result.returncode
                        if pre_result.returncode:
                            repro_info["preprocess_error"] = (pre_result.stderr or "")[-1200:]
                        if pre.exists():
                            pre_text = pre.read_text(errors="replace")
                            pre_needles = {"BASEOS_TOC_FNV", "fnv(package"}
                            pre_needles.update(
                                "0x%08x" % value for value in diagnostic_values)
                            keep = [
                                "%d: %s" % (number, line.strip())
                                for number, line in enumerate(pre_text.splitlines(), 1)
                                if any(needle.lower() in line.lower()
                                       for needle in pre_needles)][:80]
                            (out / "handoff-pre.txt").write_text(
                                "\n".join(keep) + "\n", encoding="utf-8")
                            repro_info["pre_lines"] = keep

                    if repro.exists():
                        dis = subprocess.run(
                            ["aarch64-linux-gnu-objdump", "-d", str(repro)],
                            capture_output=True, text=True).stdout
                        (out / "handoff-repro.disasm.txt").write_text(
                            dis, encoding="utf-8")
                        repro_info["repro_sha256"] = hashlib.sha256(
                            repro.read_bytes()).hexdigest()
                        repro_info["repro_compared"] = [
                            "0x%08x" % entry["value"]
                            for entry in compared_constants(dis)]
                        repro_info["repro_matches_object"] = (
                            repro.read_bytes() == obj_blob)
                except OSError as exc:
                    repro_info["repro_error"] = str(exc)

        for line in repro_info.get("toc_source_lines", []):
            print("::error::source %s" % line)
        if "source_sha256" in repro_info:
            print("::error::source sha256 %s" % repro_info["source_sha256"])
        for line in repro_info.get("pre_lines", []):
            print("::error::preprocessed %s" % line)
        for line in repro_info.get("asm_literals", []):
            print("::error::asm %s" % line)
        if "repro_compared" in repro_info:
            print("::error::recompiled constant %s (same object %s)"
                  % (", ".join(repro_info["repro_compared"]) or "none",
                     repro_info["repro_matches_object"]))
        elif "repro_error" in repro_info:
            print("::error::recompile failed: %s"
                  % repro_info["repro_error"].replace("\n", " ")[-500:])
        record["diagnostics"] = repro_info
        (out / "build-inputs.json").write_text(
            json.dumps(record, indent=2) + "\n", encoding="utf-8")
        # Show which instructions the decoder combined into each comparison.
        # This distinguishes "the object really encodes a different constant"
        # from "the decoder glued unrelated movz/movk into a false value".
        for entry in compared:
            print("::error::cmp %s at +0x%x decoded 0x%08x"
                  % (entry["register"], entry["offset"], entry["value"]))
            for source in entry["sources"]:
                print("::error::  from: %s" % source)
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        if summary and disasm_text:
            related = []
            for offset, mnemonic, operands, raw in instruction_lines(disasm_text):
                if mnemonic in ("mov", "movz", "movk", "cmp"):
                    related.append(raw.strip())
            with open(summary, "a", encoding="utf-8") as handle:
                handle.write("### TOC FNV decode (package 0x%08x)\n" % fnv)
                handle.write("```\n")
                handle.write("\n".join(related[:400]))
                handle.write("\n```\n")
        if toc_define is not None and toc_define != fnv:
            print("::error::the recorded -DBASEOS_TOC_FNV=0x%08x differs from "
                  "the package fnv" % toc_define)
        raise SystemExit(3)
    if stale:
        print("::error::baseos_vendor_handoff.o predates this build "
              "(mtime %.3f < start %.3f); a stale object was reused"
              % (obj_mtime, started))
        raise SystemExit(3)

def main(argv):
    parser = argparse.ArgumentParser()
    parser.add_argument("--baseos", required=True)
    parser.add_argument("--archive", required=True)
    parser.add_argument("--boot0", required=True)
    parser.add_argument("--package", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--entry-snapshot-diagnostic", action="store_true",
                        help="build a separate non-installable SPL with the pre-ERET EL1 snapshot logger")
    parser.add_argument("--entry-snapshot-halt", action="store_true",
                        help="build a diagnostic SPL that logs EL1 state then parks in EL3 without handoff")
    parser.add_argument("--stack-usage", action="store_true",
                        help="emit GCC -fstack-usage records for this exact build variant")
    args = parser.parse_args(argv)
    if args.entry_snapshot_halt:
        args.entry_snapshot_diagnostic = True

    baseos = Path(args.baseos).resolve()
    spl_dir = baseos / "experiments/h700-boot-speed/spl"
    archive = Path(args.archive).resolve()
    global OUTPUT_DIR
    out = Path(args.out).resolve()
    OUTPUT_DIR = out
    if out.exists():
        raise SystemExit("output directory must be fresh")

    # Patch vendor-handoff.c in place so build-early-mmc copies the direct path.
    work = out.parent / (out.name + "-patch")
    arch = work / "arch/arm/mach-sunxi"
    arch.mkdir(parents=True)
    (arch / "Makefile").write_text("# synthetic\n", encoding="utf-8")
    source = arch / "baseos_vendor_handoff.c"
    source.write_bytes((spl_dir / "vendor-handoff.c").read_bytes())
    patch_command = [sys.executable, str(REPO / "scripts/patch-h700-spl-direct.py"),
                     "--uboot", str(work), "--repo", str(REPO)]
    if args.entry_snapshot_diagnostic:
        patch_command.append("--snapshot-diagnostic")
    if args.entry_snapshot_halt:
        patch_command.append("--snapshot-halt")
    subprocess.run(patch_command, check=True)
    patched = source.read_text(encoding="utf-8")
    if ("(found & 1) != 1" not in patched
            or "baseos_direct_handoff(0x4a000000ul" not in patched):
        raise SystemExit("unsupported handoff path: TOC vendor anchor not patched")
    (spl_dir / "vendor-handoff.c").write_text(
        "#define BASEOS_DIRECT_HANDOFF 1\n" + patched, encoding="utf-8")
    extra_sources = ["h700_direct_handoff.c", "h700_direct_entry.S"]
    if args.entry_snapshot_diagnostic:
        extra_sources.append("h700_entry_snapshot_printf.c")
    for extra in extra_sources:
        shutil.copyfile(arch / extra, spl_dir / extra)

    builder = load("spl_build", spl_dir / "build-early-mmc.py")
    builder.PARENT = out.parent
    original = subprocess.run
    original_copy = builder.shutil.copyfile

    def copy(src, dst):
        original_copy(src, dst)
        dst = Path(dst)
        if dst.name == "baseos_vendor_handoff.c":
            for extra in extra_sources:
                original_copy(spl_dir / extra, dst.with_name(extra))
            makefile = dst.with_name("Makefile")
            body = makefile.read_text(encoding="utf-8")
            objects = ["h700_direct_handoff.o", "h700_direct_entry.o"]
            if args.entry_snapshot_diagnostic:
                objects.append("h700_entry_snapshot_printf.o")
            missing = [obj for obj in objects if obj not in body]
            if missing:
                makefile.write_text(
                    body + "\nifdef CONFIG_XPL_BUILD\n"
                    + "obj-y += " + " ".join(missing) + "\n"
                    + "endif\n", encoding="utf-8")


    def run(command, **kwargs):
        if isinstance(command, list) and command[:3] == [
                "docker", "exec", "baseos-h700-mainline"]:
            payload = command[3:]
            if payload[0] == "aarch64-linux-gnu-nm":
                return original(["aarch64-linux-gnu-nm", *payload[1:]], **kwargs)
            shell_command = payload[2]
            if args.stack_usage or args.entry_snapshot_diagnostic:
                flag_anchor = "KCFLAGS='"
                if shell_command.count(flag_anchor) != 1:
                    raise RuntimeError("could not add -fstack-usage to the SPL compile")
                shell_command = shell_command.replace(
                    flag_anchor, flag_anchor + "-fstack-usage ", 1)
                build_script = out / "build.sh"
                if build_script.is_file():
                    recorded = build_script.read_text(encoding="utf-8")
                    if recorded.count(flag_anchor) == 1:
                        build_script.write_text(
                            recorded.replace(flag_anchor, flag_anchor + "-fstack-usage ", 1),
                            encoding="utf-8")
            try:
                with open(out.parent / "build-commands.txt", "a",
                          encoding="utf-8") as handle:
                    handle.write(shell_command + "\n---\n")
            except OSError:
                pass
            return original(["bash", "-euc", shell_command], **kwargs)
        return original(command, **kwargs)

    builder.subprocess.run = run
    builder.shutil.copyfile = copy
    started = time.time()
    builder.main(out, Path(args.boot0), True, Path(args.package), False, None)

    emit_build_inputs(Path(args.package), Path(args.boot0), out,
                      sys.argv[1:], started,
                      both_sides=args.entry_snapshot_halt,
                      allow_unmatched_toc_fnv=args.entry_snapshot_halt)
    elf = out / "u-boot-2026.10/spl/u-boot-spl"
    mapping = out / "u-boot-2026.10/spl/u-boot-spl.map"
    print("elf=%s map=%s" % (elf, mapping))
    if args.entry_snapshot_halt:
        print("mode=read-only-snapshot-halt (non-installable; parks in EL3; no payload handoff)")
    elif args.entry_snapshot_diagnostic:
        print("mode=diagnostic-only (non-installable; no hardware execution)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except SystemExit:
        raise
    except Exception as exc:
        import traceback
        lines = traceback.format_exc().splitlines()
        traceback.print_exc()
        frames = traceback.extract_tb(exc.__traceback__)
        if frames:
            last = frames[-1]
            print("::error::at %s:%d in %s" %
                  (last.filename, last.lineno, last.name))
        out_dir = OUTPUT_DIR or Path.cwd()
        for log in (out_dir.parent / "build.log",
                    out_dir.parent / "configure.log",
                    out_dir / "build.log",
                    out_dir / "configure.log"):
            if log.exists():
                log_lines = log.read_text(errors="replace").splitlines()
                hits = [line for line in log_lines
                        if "error" in line.lower()
                        or "undefined" in line.lower()]
                for line in (hits or log_lines)[-8:]:
                    print("::error::" + line)
        summary = os.environ.get("GITHUB_STEP_SUMMARY")
        built = (out_dir / "u-boot-2026.10/arch/arm/mach-sunxi"
                 / "baseos_vendor_handoff.c")
        if built.exists():
            for number, line in enumerate(
                    built.read_text(errors="replace").splitlines()[24:40], 25):
                print("::error::SRC%d: %s" % (number, line))
        if summary:
            log = out_dir / "build.log"
            tail = (log.read_text(errors="replace").splitlines()[-40:]
                    if log.exists() else ["build.log missing"])
            fence = chr(96) * 3
            with open(summary, "a", encoding="utf-8") as handle:
                handle.write("### build log tail\n%s\n" % fence)
                handle.write("\n".join(tail))
                handle.write("\n%s\n" % fence)
        for line in lines[-12:]:
            print("::error::" + line)
        print("::error::direct SPL build failed: %s" % exc)
        sys.exit(1)
