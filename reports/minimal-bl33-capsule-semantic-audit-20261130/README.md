> **Superseded for the current candidate:** this report audits the pre-AAPCS-alignment raw (SHA `7fcbfd76…c7feb3`). The current raw is `40c6ad62…3b08a491`; see [AAPCS-aligned pairing audit](../minimal-bl33-aapcs-aligned-pairing-20261130/README.md). The 58-byte result below remains valid only for the earlier generation.

# RG34XX H700 minimal BL33 capsule semantic audit — generation 86fe8be8

**Date:** 2026-11-30  
**Linkslot branch:** `porting/linkslot-1.0.45-feasibility`  
**External host-only fixture:** [run #46345145361](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46345145361)  
**Artifact:** [#15343788209](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46345145361/artifacts/15343788209)  
**Pinned Linkslot auditor:** `430ef0f61d29155460b2f9dc2f2de17fb011d9c8`

## Result

**HOST_SEMANTIC_AUDIT_PASS**

| Property | Stock reference | Linkslot candidate |
|---|---|---|
| Capsule bytes | 131,072 | 131,072 |
| SHA-256 | `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f` | `2b27827eeeabf24d14776d648a7eece8ff0463ecb1e0535a8d0486041c17ff5d` |
| Generation | `022f0d8816c861ebbec05f0d0d7f513d6b974d9930661d20fa8ad51b7b4c0fee` | `86fe8be885d81d3c43fc54486be67e926c8575fa0d30af3ab4aa017808e9c235` |
| Generation cookie | `4156477896` | `1457909245` |
| Firmware FNV-1a | `2936019147` | `1558394801` |

**58 changed bytes across 9 contiguous ranges.** Every changed offset is covered by one of the explicitly reviewed derived/generation-bound fields. The stock 64 KiB payload is byte-exact. Outer and embedded SPL eGON checksums, capsule/native FNVs, stock FNV, generation bytes, generation-cookie literals, and AArch64 MOVZ/MOVK constants all validate.

## Changed ranges

| Offset | Field | Bytes changed | Classification |
|---:|---|---:|---|
| `0x00c` | Outer eGON checksum | 4/4 | Derived checksum |
| `0x728` | Capsule native FNV | 4/4 | Derived payload integrity |
| `0x730` | Capsule generation cookie | 4/4 | Generation-derived |
| `0x1100c` | Embedded SPL eGON checksum word | 2/4 | Derived checksum |
| `0x14364` | SPL raw-adopt cookie MOVZ | 3/4 | Generation-derived instruction |
| `0x1437c` | SPL raw-adopt cookie MOVK | 3/4 | Generation-derived instruction |
| `0x15488` | SPL vendor-handoff firmware FNV MOVZ | 3/4 | Derived integrity instruction |
| `0x1548c` | SPL vendor-handoff firmware FNV MOVK | 3/4 | Derived integrity instruction |
| `0x1bb65` | Embedded 32-byte generation identity | 32/32 | Generation identity |

The inner checksum word is at capsule offset `0x1100c`; only two of its four bytes differ in this generation. This explains why the previous 59-byte fixed expectation was too strict.

## Host pairing context

- Linkslot raw: 6,252 B, SHA-256 `7fcbfd7630595122dbaccc2b0dfb83c35763b64c24684d2ac5f5825927c6feb3`.
- Native generation: `86fe8be885d81d3c43fc54486be67e926c8575fa0d30af3ab4aa017808e9c235`.
- Loader: 32,768 B, SHA-256 `5861cffdcf56f68fe9a35d1a76861e7f3c09587d34c8332112608c3088dbaf68`; vendor header and 32 KiB extent preserved.
- Firmware: 287,232 B, SHA-256 `9cdba42d217835d1440decc3d5a12ac8abdf0d8d9b651246f7abb35662218ec2`.
- SPL: 49,152 B, SHA-256 `1502668d570149dca6b9925ab71b4917a38e0c2076e7b64152e8e2f36a540303`.
- Capsule host verification: 36/36; entry verification: 2/2.

## Scope and limits

This closes only the byte-level and semantic capsule pairing audit. It does **not** prove that the image boots on H700 silicon or that its memory layout, cache/MMU, DMA, clocks, pads, SPC/fuse access, UART/PI12 observation, WDT retention, or recovery behavior is qualified.

The fixture explicitly reports:
- `bootable=false`
- `installable=false`
- `hardware_qualified=false`
- `device_io_performed=false`
- `payload_execution_performed=false`
- `external_observation_qualified=false`
- `physical_wdt_retention_proven=false`

No BaseOS `main` changes, device I/O, TF/Boot0/TOC1 writes, firmware installation, or target payload execution occurred. BaseOS was used only as pinned external host-only build infrastructure.
