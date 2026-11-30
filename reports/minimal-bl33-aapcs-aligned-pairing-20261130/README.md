# RG34XX H700 AAPCS-aligned minimal BL33 pairing and capsule audit

**Date:** 2026-11-30  
**Linkslot code / test commit:** `7def27e3d73b5071964bde8e45eaf3ef4b17db43`  
**Linkslot stack + control-flow regression:** [run #46346077675](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46346077675)  
**External native/SPL/capsule fixture:** [run #46346224098](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46346224098)  
**Final provenance-corrected rerun:** [run #46346670420](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46346670420)  
**Artifact:** [#15344845895](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46346670420/artifacts/15344845895)

## AAPCS stack and control-flow result

**HOST_UNICORN_MINIMAL_ENTRY_PASS**

- Raw: 6,252 B, SHA-256 `40c6ad62d8058a17ce975dd7f1a25754efd2a350b5dd1a0a20e2d6553b08a491`.
- Linked runtime end: `0x4a003894`; span from `0x4a000000`: 14,484 B.
- Early exception/SVC stack: `[0x4a001870, 0x4a003870)`, 8,192 B.
- Observed SP range at public C entry points: `0x4a003860..0x4a003870`.
- `kmain`, `h700_minimal_boot`, `_dputs`, and `platform_halt`: each entered once; each SP was inside the linked stack and 8-byte aligned.
- External memory/MMIO accesses: 0.
- All code/BSS/stack remains inside the active 32 KiB loader extent.

The first instrumentation run exposed that the pinned GammaOS LK `crt0.S` declares the 8 KiB abort/initial stack with `.align 2`, which guarantees only 4-byte alignment and yielded SVC stack top `0x4a00386c`. The Linkslot overlay now narrowly patches that exact stack declaration to `.align 3`; the test linker also aligns BSS to 8 bytes and asserts the stack-top alignment. This source-level correction changes embedded address literals; all pairing evidence here uses the resulting raw SHA above.

## Native/SPL/capsule pairing

| Component | Size | SHA-256 |
|---|---:|---|
| Linkslot raw | 6,252 B | `40c6ad62d8058a17ce975dd7f1a25754efd2a350b5dd1a0a20e2d6553b08a491` |
| Final loader | 32,768 B | `695189f54c1acb41febbcd9b076ff3075def437f7ad15933661f4b75ceed9e88` |
| Firmware | 287,232 B | `845b601993717c4e2c4b9602d4be1492f0f2d02280adda8ad73d3cbfbc257ded` |
| SPL | 49,152 B | `b9ffa2396b6b5153e3e37a38311dc3eb1cec953c98ef3c506b12296e42cf0c69` |
| Capsule | 131,072 B | `55c62e4f469b578dcfb73937809dee51c620ba359e66d4028810940f26deb569` |

Generation: `7f27078b518cd6ec7853b6c3715fe9d8bf7e9d1ca8d5e3d4d59722b52b51c3d7`.

Vendor header and 32 KiB loader extent were preserved. Capsule host verification: 36/36; entry verification: 2/2.

## Exact capsule delta

Stock reference capsule SHA-256: `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`.

Candidate capsule SHA-256: `55c62e4f469b578dcfb73937809dee51c620ba359e66d4028810940f26deb569`.

**59 changed bytes across 9 contiguous ranges.** The semantic auditor returned `HOST_SEMANTIC_AUDIT_PASS`; all changed offsets map to the reviewed fields, and the 64 KiB stock payload is byte-exact.

| Offset | Field | Changed bytes | Class |
|---:|---|---:|---|
| `0x00c` | Outer eGON checksum | 4/4 | Derived checksum |
| `0x728` | Capsule native FNV | 4/4 | Derived payload integrity |
| `0x730` | Capsule generation cookie | 4/4 | Generation-derived |
| `0x1100c` | Embedded SPL eGON checksum | 4/4 | Derived checksum |
| `0x14364` | SPL raw-adopt cookie MOVZ | 3/4 | Generation-derived instruction |
| `0x1437c` | SPL raw-adopt cookie MOVK | 3/4 | Generation-derived instruction |
| `0x15488` | SPL firmware-FNV MOVZ | 2/4 | Derived integrity instruction |
| `0x1548c` | SPL firmware-FNV MOVK | 3/4 | Derived integrity instruction |
| `0x1bb65` | Embedded generation identity | 32/32 | Generation identity |

## Limits

This is host-side control-flow, stack-layout and binary-pairing evidence only. Unicorn does not execute BL31 ERET or model physical cache/MMU, DMA, SPC/fuse, clocks, pads, UART/PI12, or silicon exception behavior. The default debug backend remains silent. BL31 runtime memory ownership and external marker delivery are not qualified.

The provenance-corrected fixture artifact confirms `unicorn_entry_run` points to the AAPCS stack-verified Linkslot run #46346077675. The external fixture reports `bootable=false`, `installable=false`, `hardware_qualified=false`, `device_io_performed=false`, `payload_execution_performed=false`, `external_observation_qualified=false`, and `physical_wdt_retention_proven=false`.

No BaseOS `main` changes, device I/O, TF/Boot0/TOC1 writes, firmware installation, or target payload execution occurred.
