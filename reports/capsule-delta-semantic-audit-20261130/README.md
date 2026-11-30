# RG34XX stub-LK capsule delta semantic audit — 2026-11-30

## Result

**All 59 differing bytes across 9 contiguous ranges are mapped to derived or generation-bound fields.** The 64 KiB stock payload is byte-exact between the stock reference and the stub-LK paired capsule. Both outer and embedded SPL eGON checksums validate.

This closes the *host-side capsule delta classification* for this specific pinned pairing. It does **not** make the stub payload bootable, installable, or hardware-qualified.

| Property | Reference | Stub-LK candidate |
|---|---|---|
| Capsule size | 131,072 B | 131,072 B |
| SHA-256 | `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f` | `ec12fd2d759f5e14a0ec17f8a933b331ced2c9d8e289e76d67761757d86e8502` |
| Generation | `022f0d8816c861ebbec05f0d0d7f513d6b974d9930661d20fa8ad51b7b4c0fee` | `e4f81fcae50e05b9f909249c6ae2a88619d792139da3f4f4d9db519238bdbba5` |
| Generation cookie | `0xf7bed1c8` | `0x1b8709aa` |
| Native SPL FNV | `0xa53ccffb` | `0x8cd9b5fe` |
| Firmware FNV | `0xaf0018cb` | `0x93b888df` |
| Outer eGON checksum | `0x9f548d9c` | `0xd85dcc09` |
| Inner SPL eGON checksum | `0x244655c0` | `0x3b186604` |

## Exact changed ranges and semantic mapping

Offsets are byte offsets from the start of the 128 KiB capsule. Hex strings are the exact old/new bytes.

| Offset | Changed bytes | Reference → candidate | Classification |
|---:|---:|---|---|
| `0x0000c` | 4 | `9c8d549f` → `09cc5dd8` | Outer Allwinner eGON additive32 checksum |
| `0x00728` | 4 | `fbcf3ca5` → `feb5d98c` | Capsule A32 `NATIVE_FNV`; equals FNV-1a32 of embedded 48 KiB SPL |
| `0x00730` | 4 | `c8d1bef7` → `aa09871b` | Capsule A32 generation cookie; FNV-1a32 of 32-byte generation |
| `0x1100c` | 4 | `c0554624` → `0466183b` | Embedded SPL eGON additive32 checksum |
| `0x14364` | 3 | `04399a` → `443581` | AArch64 MOVZ low half of generation cookie in `baseos_raw_adopt` |
| `0x1437c` | 3 | `c4f7be` → `e470a3` | AArch64 MOVK high half of generation cookie in `baseos_raw_adopt` |
| `0x15488` | 3 | `621983` → `e21b91` | AArch64 MOVZ low half of `BASEOS_FIRMWARE_FNV` in `baseos_vendor_handoff` |
| `0x1548d` | 2 | `e0b5` → `77b2` | AArch64 MOVK high half of `BASEOS_FIRMWARE_FNV` in `baseos_vendor_handoff` |
| `0x1bb65` | 32 | old generation → new generation | Embedded `baseos_generation[32]` |

The two AArch64 cookie instructions are at SPL link addresses `0x233c4` and `0x233dc`, inside `baseos_raw_adopt` (`0x23358` to `0x233e4)). The firmware-FNV instructions are at `0x244e8` and `0x244ec`, inside `baseos_vendor_handoff` (symbol `0x242a4`, next symbol `baseos_native_cache_on` at `0x24834`). The embedded generation begins at SPL symbol `baseos_generation` at `0x2ab65`, corresponding to capsule offset `0x1bb65` because the SPL image is placed at capsule offset `0x11000` and linked from `0x20000`.

## Invariant and integrity checks

- All 59 differing byte offsets fall inside the nine semantic fields above; no unclassified changed byte remains.
- The 64 KiB stock payload at capsule offset `0x1000` is byte-identical between reference and candidate; its FNV-1a32 remains `0x8fb6d562`.
- Candidate and reference capsule manifests' `native_fnv` values match a fresh FNV-1a32 calculation over their embedded 48 KiB SPL payloads.
- Candidate and reference generation bytes embedded at `0x1bb65` match their respective capsule/native manifests; the A32 capsule cookie and AArch64 SPL MOVZ/MOVK literal pair decode to FNV-1a32 of those generation bytes.
- The AArch64 SPL firmware-FNV MOVZ/MOVK pair decodes to the corresponding native-generation manifest's `firmware_fnv` (`0xaf0018cb` reference; `0x93b888df` candidate).
- Both outer 128 KiB and inner 48 KiB eGON checksums recompute correctly using the Allwinner additive32 seed `0x5f0a6c39`.
- The Linkslot semantic auditor returned `HOST_SEMANTIC_AUDIT_PASS` and `ALL_CHANGES_MAPPED_TO_DERIVED_OR_GENERATION_BOUND_FIELDS`.

## Reproduction and provenance

- BaseOS external host-only fixture workflow run: [#3 / 46338288190](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46338288190)
- External fixture workflow commit: `ca91ac38228c54cc312f64116b5d488331e8f00f`
- Artifact: `15340029722` (includes both capsule binaries, manifests, delta JSON, semantic audit JSON, SPL symbols and build logs)
- Artifact SHA-256: `d513d223179886c8e9130b29237eb39b072bc64342853b97e90f9f2f8841da49`
- BaseOS source pin: `cbe253a43f46cf551cc9a6c79a84015bde3686cf`
- Linkslot integration pin: `636099699f56f402ecfa9e7848f5618b431639bc`
- GammaOS LK pin: `9bf1419a49e0af6dba8b05916df382c9c9c6d0a8`
- Linkslot delta reporter pin: `4a601851b67edc6428b372e4f259e5becdb96c7a`
- Linkslot semantic auditor pin: `5a56030f7fd53b824cd5c158fa93756e61251b32`

The BaseOS change is confined to the dedicated audit branch's host-only evidence workflow. BaseOS `main` and product code were not changed.

## Safety and acceptance boundary

The payload remains a stub-linked LK input. The pairing classification is not a bootability claim.

```text
bootable=false
installable=false
hardware_qualified=false
durable_install_eligible=false
H700_MEMORY_LAYOUT_APPROVED=false
candidate_eligible=false
hardware_applied=0
```

No device I/O, TF write, Boot0/TOC1 write, firmware installation, or payload execution was performed or authorized. Physical WDT retention across inner RMR3, outer early-refusal recovery, ROM/media behavior, and real-device qualification remain open.
