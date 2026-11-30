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

    # Capture ordered CCU/PIO data accesses during the same matched BL31 run.
    # This is emulator evidence through the first ERET, not silicon readback.
    ccu_pio_accesses = []
    def ccu_pio_read(machine, access, address, size, value, data):
        if 0x03000000 <= address < 0x03020000:
            ccu_pio_accesses.append({
                "operation": "read", "pc": hex(machine.reg_read(a.UC_ARM64_REG_PC)),
                "address": hex(address), "size": size
            })
    m.hook_add(u.UC_HOOK_MEM_READ, ccu_pio_read, begin=0x03000000, end=0x0301ffff)
'''

UART_WRITE_ANCHOR = '''    def write(machine, access, address, size, value, data):
        if address == 0x05000000: console.append(chr(value & 255))
        if address == 0x0700013c: trace.append(value)
        if not 0x03020000 <= address < 0x03040000 and address != 0x05000000:
            mmio_writes[hex(address)] = hex(value)
'''
UART_WRITE_REPLACEMENT = '''    uart_write_trace = []
    uart_lcr = None
    def write(machine, access, address, size, value, data):
        nonlocal uart_lcr
        if 0x03000000 <= address < 0x03020000:
            ccu_pio_accesses.append({
                "operation": "write", "pc": hex(machine.reg_read(a.UC_ARM64_REG_PC)),
                "address": hex(address), "size": size, "value": hex(value)
            })
        if 0x05000000 <= address <= 0x05000010 and address in (
            0x05000000, 0x05000004, 0x05000008, 0x0500000c, 0x05000010
        ):
            if address == 0x05000000:
                register = "DLL" if uart_lcr is not None and uart_lcr & 0x80 else ("THR" if uart_lcr is not None else "DLL-or-THR-ambiguous")
            elif address == 0x05000004:
                register = "DLH" if uart_lcr is not None and uart_lcr & 0x80 else ("IER" if uart_lcr is not None else "DLH-or-IER-ambiguous")
            elif address == 0x05000008:
                register = "FCR"
            elif address == 0x0500000c:
                register = "LCR"
            else:
                register = "MCR"
            uart_write_trace.append({
                "pc": hex(machine.reg_read(a.UC_ARM64_REG_PC)),
                "address": hex(address), "register": register,
                "value": hex(value), "lcr_before": None if uart_lcr is None else hex(uart_lcr),
            })
            if address == 0x0500000c:
                uart_lcr = value
            if address == 0x05000000 and register == "THR":
                console.append(chr(value & 255))
        if address == 0x0700013c: trace.append(value)
        if not 0x03020000 <= address < 0x03040000 and address != 0x05000000:
            mmio_writes[hex(address)] = hex(value)
'''
STATE_ANCHOR = '''    state.update(pc=hex(m.reg_read(a.UC_ARM64_REG_PC)), console="".join(console),
                 el3_registers_modeled=True, system_register_accesses=system.accesses,
                 package_sha256=hashlib.sha256(package).hexdigest(), boot0_sha256=hashlib.sha256(boot0).hexdigest())
'''
VERIFY_SIGNATURE_ANCHOR = "def verify(package_path, boot0_path, output, traced=None, rtc_state=None, native_loader=None):"
VERIFY_SIGNATURE_REPLACEMENT = "def verify(package_path, boot0_path, output, traced=None, rtc_state=None, native_loader=None, candidate_bl33=None):"
CANDIDATE_LOAD_ANCHOR = '    m.mem_write(0x4a000000, (traced / "uboot-traced.bin").read_bytes() if traced else items["u-boot"])'
CANDIDATE_LOAD_REPLACEMENT = CANDIDATE_LOAD_ANCHOR + """
    candidate_blob = None
    if candidate_bl33:
        if native_loader:
            raise ValueError("--candidate-bl33 and --native-loader are mutually exclusive")
        candidate_blob = bytearray(candidate_bl33.read_bytes())
        candidate_file_sha256 = hashlib.sha256(candidate_blob).hexdigest()
        if len(candidate_blob) != 0x8000:
            raise ValueError("candidate BL33 must be exactly 32 KiB")
        candidate_blob[0x30:0xb0] = boot0[0x38:0xb8]
        struct.pack_into("<I", candidate_blob, 0x4f8, struct.unpack_from("<I", boot0, 0x54)[0] >> 16)
        struct.pack_into("<I", candidate_blob, 0xe4, 1)
        candidate_blob[0x4e8:0x4eb] = bytes((0, 1, 0))
        m.mem_write(0x4a000000, bytes(candidate_blob))
"""
STATE_CANDIDATE_ANCHOR = '    state["rtc_trace"] = trace'
STATE_CANDIDATE_REPLACEMENT = STATE_CANDIDATE_ANCHOR + """
    if candidate_blob is not None:
        state["bl33_candidate_sha256"] = candidate_file_sha256
        state["bl33_loaded_sha256_after_spl_header_patch"] = hashlib.sha256(candidate_blob).hexdigest()
        state["bl33_candidate_bytes"] = len(candidate_blob)
"""
CLI_CANDIDATE_ANCHOR = '    parser.add_argument("--native-loader", type=Path)'
CLI_CANDIDATE_REPLACEMENT = CLI_CANDIDATE_ANCHOR + '\n    parser.add_argument("--candidate-bl33", type=Path)'
VERIFY_CALL_ANCHOR = '    verify(args.package, args.boot0, args.output, args.traced, args.rtc_state, args.native_loader)'
VERIFY_CALL_REPLACEMENT = VERIFY_CALL_ANCHOR[:-1] + ", args.candidate_bl33)"

STATE_REPLACEMENT = '''    state.update(pc=hex(m.reg_read(a.UC_ARM64_REG_PC)), console="".join(console),
                 el3_registers_modeled=True, system_register_accesses=system.accesses,
                 package_sha256=hashlib.sha256(package).hexdigest(), boot0_sha256=hashlib.sha256(boot0).hexdigest())
    state["dram_data_access_trace"] = sorted(
        [{**item, "first": hex(item["first"]), "last": hex(item["last"])}
         for item in dram_accesses.values()],
        key=lambda item: (item["kind"], int(item["pc"], 16), int(item["page"], 16)))
    state["dram_data_access_count"] = sum(item["count"] for item in dram_accesses.values())
    if candidate_blob is not None:
        active_bl33_blob = bytes(candidate_blob)
    else:
        active_bl33_blob = (traced / "uboot-traced.bin").read_bytes() if traced else items["u-boot"]
    active_bl33_extent = active_bl33_blob[:0x8000]
    if len(active_bl33_extent) != 0x8000:
        raise ValueError("matched TOC1 BL33 loader extent is shorter than 32 KiB")
    state["bl33_package_item_sha256"] = hashlib.sha256(active_bl33_blob).hexdigest()
    state["bl33_package_item_bytes"] = len(active_bl33_blob)
    state["bl33_active_slot_sha256"] = hashlib.sha256(active_bl33_extent).hexdigest()
    state["bl33_active_slot_bytes"] = len(active_bl33_extent)
    state["ccu_pio_access_trace"] = ccu_pio_accesses
'''
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--seed-uart0-inherited", action="store_true")
    args = parser.parse_args()
    source = args.source.read_text()
    for anchor in (VERIFY_SIGNATURE_ANCHOR, CANDIDATE_LOAD_ANCHOR, STATE_CANDIDATE_ANCHOR, CLI_CANDIDATE_ANCHOR, VERIFY_CALL_ANCHOR):
        if source.count(anchor) != 1:
            raise SystemExit("pinned verifier candidate-BL33 anchor missing or ambiguous: " + anchor)
    source = source.replace(VERIFY_SIGNATURE_ANCHOR, VERIFY_SIGNATURE_REPLACEMENT)
    source = source.replace(CANDIDATE_LOAD_ANCHOR, CANDIDATE_LOAD_REPLACEMENT)
    source = source.replace(STATE_CANDIDATE_ANCHOR, STATE_CANDIDATE_REPLACEMENT)
    source = source.replace(CLI_CANDIDATE_ANCHOR, CLI_CANDIDATE_REPLACEMENT)
    source = source.replace(VERIFY_CALL_ANCHOR, VERIFY_CALL_REPLACEMENT)
    if source.count(ANCHOR) != 1:
        raise SystemExit("pinned verifier hook anchor missing or ambiguous")
    if source.count(STATE_ANCHOR) != 1:
        raise SystemExit("pinned verifier state anchor missing or ambiguous")
    if source.count(UART_WRITE_ANCHOR) != 1:
        raise SystemExit("pinned verifier UART write hook missing or ambiguous")
    patched = source.replace(ANCHOR, INJECTION).replace(STATE_ANCHOR, STATE_REPLACEMENT)
    patched = patched.replace(UART_WRITE_ANCHOR, UART_WRITE_REPLACEMENT)
    if args.seed_uart0_inherited:
        seed_anchor = '    m.mem_write(0x03021004, struct.pack("<I", 4))  # 160 GIC interrupts'
        if patched.count(seed_anchor) != 1:
            raise SystemExit("pinned verifier CCU/UART seed anchor missing or ambiguous")
        seed = seed_anchor + """
    # Synthetic SPL-inherited UART0 state, derived from pinned H700 SPL sources.
    # CCU APB2 gate bit 0 + reset-deassert bit 16; UART0 divisor 13/0, LCR 8N1.
    m.mem_write(0x0300190c, struct.pack("<I", 0x00010001))
    m.mem_write(0x05000000, struct.pack("<I", 13))
    m.mem_write(0x05000004, struct.pack("<I", 0))
    m.mem_write(0x0500000c, struct.pack("<I", 0x03))
"""
        patched = patched.replace(seed_anchor, seed)
        if patched.count("    uart_lcr = None") != 1:
            raise SystemExit("UART LCR tracker seed anchor missing or ambiguous")
        patched = patched.replace("    uart_lcr = None", "    uart_lcr = 0x03")
    state_line = '    state["dram_data_access_count"] = sum(item["count"] for item in dram_accesses.values())'
    if patched.count(state_line) != 1:
        raise SystemExit("instrumented verifier DRAM state anchor missing or ambiguous")
    patched = patched.replace(state_line, state_line + '\n    state["uart_write_trace"] = uart_write_trace')
    if args.seed_uart0_inherited:
        patched = patched.replace(
            '    state["uart_write_trace"] = uart_write_trace',
            '    state["uart_write_trace"] = uart_write_trace\n'
            '    state["uart0_seed"] = {"ccu_gate_reset": "0x00010001", "dll": 13, "dlh": 0, "lcr": "0x03", "input_clock_hz": 24000000, "baud": 115200, "kind": "synthetic U-Boot SPL-derived model input, not a silicon readback"}'
        )
    if "dram_data_access_trace" not in patched or 'dram_hook("read")' not in patched:
        raise SystemExit("DRAM trace instrumentation patch incomplete")
    args.destination.write_text(patched)
    print(f"instrumented pinned verifier: {args.destination}")
if __name__ == "__main__":
    main()
