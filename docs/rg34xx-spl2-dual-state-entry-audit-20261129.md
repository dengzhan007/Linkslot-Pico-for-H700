# RG34XX SPL2 dual-state entry and A32→A64 reset handoff — 2026-11-29

## Scope and pinned component

This is a host-only static audit of the exact SPL2 component embedded in the primary 128 KiB outer image:

- Outer capture SHA-256: `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`
- SPL2 file offset: `0x11000`
- SPL2 size: `0x0c000` (48 KiB)
- SPL2 load VMA: `0x20000`
- SPL2 eGON branch target: `0x20060`
- SPL2 FNV-1a: `0xa53ccffb`

The outer selector chooses SPL2 only on its clean cold path: resume bit 16 clear, GP14/GP15 both zero, both payload hashes valid, watchdog mode inactive, watchdog arm/readback successful, and attempt-pair commit successful. The live selector values at the inventory boot were not captured. This audit therefore describes the SPL2 candidate conditionally, not as a claim that the inventory boot executed it.

## 1. One address, two instruction states

The same entry address `0x20060` has two valid interpretations:

| Context | Bytes / instruction | Meaning |
|---|---|---|
| BROM eGON transfer (AArch32) | `0xea00001f` | ARM branch to `0x200e4` |
| RMR reset vector (AArch64) | `0xea00001f` | `TST X0, X0` |
| RMR reset vector (AArch64) | `0x14000049` at `0x20064` | branch to `0x20188` |

This is a deliberately polyglot entry. The initial eGON path is AArch32; after the RMR request, the reset vector is interpreted as AArch64 and branches into the A64 entry sequence at `0x20188`.

## 2. AArch32 reset preparation

The A32 eGON branch at `0x20060` reaches `0x200e4`. The bounded sequence:

1. Derives a context address and saves SP, LR, CPSR, IRQ SP, SCTLR and RMR-related state.
2. Reads `SYSCRL + 0x24` at `0x03000024`.
3. Tests the low eight bits.
4. If the low byte is zero, selects RVBAR low address `0x09010040`; otherwise selects `0x08100040`.
5. Writes `0x00020060` to the selected RVBAR low word.
6. Executes DSB and ISB.
7. Reads RMR, ORs in `3`, writes RMR, and executes ISB.
8. Enters a WFI loop at `0x2014c` if the reset request does not take effect.

| Component offset | VMA | Instruction / data |
|---:|---:|---|
| `0x60` | `0x20060` | A32 branch to `0x200e4`; A64 `TST X0, X0` |
| `0x64` | `0x20064` | A64 branch to `0x20188` |
| `0xe4` | `0x200e4` | A32 context/setup entry |
| `0x120` | `0x20120` | Read `0x03000024` |
| `0x124` | `0x20124` | Test low 8 bits |
| `0x130` | `0x20130` | Write `0x20060` to selected RVBAR low |
| `0x134/0x138` | `0x20134/0x20138` | DSB / ISB |
| `0x13c/0x144` | `0x2013c/0x20144` | Read / write RMR |
| `0x148` | `0x20148` | ISB |
| `0x14c/0x150` | `0x2014c/0x20150` | WFI / branch back |
| `0x154` | `0x20154` | `0x09010040` |
| `0x158` | `0x20158` | `0x03000000` |
| `0x15c` | `0x2015c` | `0x08100040` |
| `0x160` | `0x20160` | `0x00020060` |

The host replay exercises the isolated A32 selector/RMR function for selectors `0`, `1`, `2`, `0x100`, and `0x102`, confirming low-byte alias selection and an RMR write of `3` under a modeled initial RMR value of zero. It does not emulate the reset itself.

## 3. AArch64 post-reset entry

At `0x20060`, the A64 interpretation is `TST X0, X0` followed by `B 0x20188`. The A64 entry at `0x20188` then:

- Reads `CurrentEL`.
- Performs conditional EL3 setup (`SCR_EL3`, `CPTR_EL3`), EL2 setup (`HCR_EL2`, `CPTR_EL2`), or EL1 setup (`CPACR_EL1`).
- Handles `CNTFRQ_EL0` where feature checks require it.
- Executes ISB, selects the SP_ELx stack, and continues into the main SPL2 routine at `0x24ad8`.

This confirms an A32-to-A64 reset-mode handoff is encoded in SPL2. It does **not** by itself establish that the selected RVBAR alias targets the currently executing CPU, nor does it demonstrate CPU2/CPU3 power-up or release.

## 4. What this does and does not establish

Established from exact captured bytes and static disassembly:

- SPL2 has a dual-state entry at `0x20060`.
- Its A32 path programs one of two RVBAR low aliases based on `SYSCRL+0x24[7:0]`.
- It requests an RMR reset with bits `[1:0]` set.
- The A64 reset interpretation branches to `0x20188` and performs exception-level setup before the main SPL2 routine.
- The normal cold outer-selector policy can choose this SPL2 path, subject to the selector conditions documented in the outer-selector audit.

Not established:

- The live `SYSCRL+0x24` value on the user's device.
- Which alias (`0x09010040` or `0x08100040`) is the H700 RVBAR for the executing CPU.
- Whether the RMR request resets the same core or has any cross-core effect on this silicon.
- The actual outer-selector branch taken during the inventory boot.
- Any CPU2/CPU3 startup or release from this SPL2 path.

Do not conflate this A32→A64 reset transition with the separate CPU2/CPU3 helper in inner Boot0 at `0x221e0`. The latter remains a distinct conditional path with unresolved H700 alias semantics.

## 5. Regression and safety boundary

The host audit now pins the dual-state entry words, the A32 selector/RMR instructions, both RVBAR literals, and the A64 branch target. The machine-readable `boot0-final-handoff.json` records the path and explicitly limits the emulator to the isolated A32 function.

No target MMIO, SID/eFuse read, RMR/PSCI/SMC invocation, payload execution, firmware/media write, or hardware application was performed. All existing gates remain closed:

`H700_MEMORY_LAYOUT_APPROVED=false`,
`candidate_eligible=false`,
`hardware_qualified=false`,
`hardware_applied=0`.


## 6. Final AArch64 SPL2 → vendor BL31 warm-reset handoff

The A64 SPL2 main path contains a second, distinct RMR warm reset. This is the final handoff to the vendor monitor/BL31, not the earlier A32→A64 transition at `0x20060`.

The captured SPL2 disassembly at VMA `0x24794`–`0x24800` shows:

1. Read `SYSCRL+0x24` at `0x03000024`.
2. Mask bits `[2:0]` and compare against `2`.
3. If equal to 2, select RVBAR low `0x08100040`; otherwise select `0x09010040`.
4. Write `0x48000000` (vendor monitor/BL31) to the selected low word.
5. Write zero to the selected high word.
6. Execute DSB/ISB.
7. Prepare the warm-reset handoff registers: `x0=0x48000000`, `x1=0x08100044` (alternative RVBAR high), `x2=3`, and `x3=selected_rvbar_low+4`.
8. Write `RMR_EL3=3`, execute ISB, and WFI-loop.

This machine-code sequence matches the pinned [BaseOS-MultiFrontend vendor-handoff.c](https://github.com/dengzhan007/BaseOS-MultiFrontend/blob/cbe253a43f46cf551cc9a6c79a84015bde3686cf/experiments/h700-boot-speed/spl/vendor-handoff.c) and [native-boot.c](https://github.com/dengzhan007/BaseOS-MultiFrontend/blob/cbe253a43f46cf551cc9a6c79a84015bde3686cf/experiments/h700-boot-speed/spl/native-boot.c). The source's handoff precondition checks `CurrentEL == EL3` and the expected TOC result before loading the monitor, U-Boot, DTB and DTBO. The vendor monitor is placed at `0x48000000`; U-Boot is prepared at `0x4a000000`.

The selector predicate here is **low three bits equal to 2**, matching the pinned native SPL source and the inner Boot0 Thumb RVBAR helper. It is distinct from the earlier SPL2 A32 shim's low-byte-nonzero predicate. The live selector value remains unknown.

### Updated conditional cold-boot chain

`BROM LBA16` → primary 128 KiB outer selector → clean-cold branch selects SPL2 → A32 eGON entry at `0x20060` → A32-to-A64 RMR reset → A64 SPL2 main at `0x24ad8` → load vendor monitor/TOC1 and U-Boot payloads → final RVBAR/RMR3 warm reset to `0x48000000` (vendor BL31).

Resume or a nonzero GP14/GP15 attempt pair selects the separate inner stock Boot0 path instead. The inventory capture does not contain the live RTC/attempt-pair values, so the actual branch taken at capture time is still unknown.

### Limits

- This establishes the static normal-cold SPL2-to-BL31 handoff sequence and its register arguments; it does not execute either RMR reset.
- The exact H700 decode of the `0x08100040` alternate RVBAR window remains family/source corroborated, not device-read back.
- A separate RMR=2 sequence exists elsewhere in SPL2 at `0x24a80`; its caller/role is not classified in this audit and must not be conflated with the RMR3 BL31 handoff.
- No CPU2/CPU3 power-up or release is demonstrated by this final handoff sequence.

The host handoff audit now pins the final BL31 handoff instruction words and emits `spl2_vendor_bl31_handoff` in `boot0-final-handoff.json`. No target MMIO or reset was performed.

