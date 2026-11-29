#!/usr/bin/env python3
"""Add bounded DRAM data-access instrumentation to the pinned monitor verifier.

This patches only the checked-out verifier in the CI workspace. It records
read/write data accesses made by the emulated BL31 before its first ERET.
Instruction fetches are not included. The emulator maps DRAM only through
0x4fffffff, so this trace is explicitly not a whole-1-GiB silicon audit.
"""
import argparse
from pathlib import Path

ANCHOR = '''    code_hook = m.hook_add(u.UC_HOOK_CODE, code)
    m.hook_add(u.UC_HOOK_MEM_READ, read, begin=0x05000000, end=0x480000f8)
    m.hook_add(u.UC_HOOK_MEM_WRITE, write, begin=0x01000000, end=0x0a000000)
'''
INJECTION = '''    # Capture data accesses to the emulator-mapped DRAM during BL31 execution.
    # The first ERET stops this phase, so the trace excludes the later A32 loader.
    dram_accesses = {}
    def dram_hook(kind):
        def capture(machine, access, address, size, value, data):
            if 0x40000000 <= address < 0x50000000:
                pc = machine.reg_read(a.UC_ARM64_REG_PC)
                page = address & ~0xfff
                key = (kind, pc, page)
                ins = next(md.disasm(bytes(machine.mem_read(pc, 4)), pc), None)
                instruction = (ins.mnemonic + " " + ins.op_str) if ins else "undecodable"
                item = dram_accesses.setdefault(key, {
                    "kind": kind, "pc": hex(pc), "instruction": instruction,
                    "page": hex(page), "first": address, "last": address,
                    "count": 0, "max_size": 0})
                item["first"] = min(item["first"], address)
                item["last"] = max(item["last"], address + size - 1)
                item["count"] += 1
                item["max_size"] = max(item["max_size"], size)
        return capture
    code_hook = m.hook_add(u.UC_HOOK_CODE, code)
    m.hook_add(u.UC_HOOK_MEM_READ, read, begin=0x05000000, end=0x480000f8)
    m.hook_add(u.UC_HOOK_MEM_WRITE, write, begin=0x01000000, end=0x0a000000)
    m.hook_add(u.UC_HOOK_MEM_READ, dram_hook("read"), begin=0x40000000, end=0x4fffffff)
    m.hook_add(u.UC_HOOK_MEM_WRITE, dram_hook("write"), begin=0x40000000, end=0x4fffffff)
'''
STATE_ANCHOR = '''    state.update(pc=hex(m.reg_read(a.UC_ARM64_REG_PC)), console="".join(console),
                 el3_registers_modeled=True, system_register_accesses=system.accesses,
                 package_sha256=hashlib.sha256(package).hexdigest(), boot0_sha256=hashlib.sha256(boot0).hexdigest())
'''
STATE_REPLACEMENT = '''    state.update(pc=hex(m.reg_read(a.UC_ARM64_REG_PC)), console="".join(console),
                 el3_registers_modeled=True, system_register_accesses=system.accesses,
                 package_sha256=hashlib.sha256(package).hexdigest(), boot0_sha256=hashlib.sha256(boot0).hexdigest())
    state["dram_data_access_trace"] = sorted(
        [{**item, "first": hex(item["first"]), "last": hex(item["last"])}
         for item in dram_accesses.values()],
        key=lambda item: (item["kind"], int(item["pc"], 16), int(item["page"], 16)))
    state["dram_data_access_count"] = sum(item["count"] for item in dram_accesses.values())
'''
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    source = args.source.read_text()
    if source.count(ANCHOR) != 1:
        raise SystemExit("pinned verifier hook anchor missing or ambiguous")
    if source.count(STATE_ANCHOR) != 1:
        raise SystemExit("pinned verifier state anchor missing or ambiguous")
    patched = source.replace(ANCHOR, INJECTION).replace(STATE_ANCHOR, STATE_REPLACEMENT)
    if "dram_data_access_trace" not in patched or 'dram_hook("read")' not in patched:
        raise SystemExit("DRAM trace instrumentation patch incomplete")
    args.destination.write_text(patched)
    print(f"instrumented pinned verifier: {args.destination}")
if __name__ == "__main__":
    main()
