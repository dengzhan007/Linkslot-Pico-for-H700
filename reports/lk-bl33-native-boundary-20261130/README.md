# LK BL33 / BaseOS native-loader boundary audit — 2026-11-30

## Executive result

**Correction required: do not inject Linkslot's current minimal LK raw into BaseOS `native/build.py`.**

The restored BaseOS workflow proves that the historical BaseOS native/SPL/capsule pipeline is reproducible. It does not prove that its AArch32 Linux handoff loader is an interchangeable container for LK, nor that Linkslot's current minimal LK package is bootable.

## Evidence

### Restored BaseOS stock-only reproduction

- Repository: [dengzhan007/BaseOS-MultiFrontend](https://github.com/dengzhan007/BaseOS-MultiFrontend)
- Audit branch: `audit/rg34xx-native-reproduction-restore-20261130`
- Workflow restoration commit: `aad2d090ce8140179c399d4ac1cae0267a4cff6e`
- Successful run: [#46331498020](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46331498020)
- Artifact: [#15337764650](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46331498020/artifacts/15337764650)
- Artifact ZIP SHA-256: `25a8a7ab5a249caff45c38f2d8fe3dd88c5a8134f00510a44a528517b2426083`

Reproduced values:

| Output | Size | SHA-256 | FNV |
|---|---:|---|---|
| Generation | 32 B | `022f0d8816c861ebbec05f0d0d7f513d6b974d9930661d20fa8ad51b7b4c0fee` | — |
| Linux image | 8,556,544 B | `d71e5bd87b23fb409d7a837cf90d153ae117af518fe6ee330a96d2c7a5f76fc3` | `0x04762a5f` |
| Firmware | 287,232 B | `dc9dc3ae66b30244911e7054ca66136991626cabb0d59c796c4b253a126f28e9` | `0xaf0018cb` |
| Native loader | 32,768 B | `48b2a837ac5d8daad8f524c976f2b3911d26a838f8b68fa695e3283412dd8590` | `0x36686aad` |
| SPL | 49,152 B | `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570` | — |
| Raw capsule | 131,072 B | `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f` | — |

- Native generation, image, firmware and loader SHA values all match pinned expected values.
- Capsule comparison: byte-exact match, 0 differing bytes.
- Capsule host/Unicorn verification: 36/36 passed.
- Entry verification: 2/2 passed.
- SPL protocol manifest: v2, inner `adopt-only`, no primary restore, no resume/journal, no normal media writes.
- `hardware_qualified=false`; `durable_install_eligible=false`.

### Linkslot LK packaging boundary

The current Linkslot workflow `H700 minimal LK link regression` links a 6,252-byte raw candidate and wraps it with the vendor header template. Its own result explicitly sets:

- `bootable=false`
- `installable=false`
- `hardware_validated=false`
- `device_io_performed=false`

It is a link/layout/package regression sample, not a qualified BL33 payload.

### Why the builders must remain separate

BaseOS `experiments/h700-boot-speed/native/build.py` derives the stock Linux image and TOC inputs, compiles a separate AArch32 native loader from `entry32.S`, `loader.c`, `runtime.c` and related FDT/display sources, injects the vendor header material into that loader, and emits monitor/DTBO/DTB/loader firmware extents. This is a Linux handoff path.

Linkslot LK-as-BL33 is a distinct design: LK itself must be the BL33 entry payload. It requires a separate, explicit artifact builder and manifest. A flag that substitutes arbitrary LK bytes into the BaseOS Linux native loader would not establish that architecture.

## Corrected next steps

1. Keep the restored BaseOS workflow as a stock-only regression; do not add LK override to it.
2. Define a separate LK-as-BL33 builder using the confirmed vendor BL33 header/TOC1 input.
3. Specify and statically verify the BL31 → BL33 contract: AArch32 SVC/EL1 mode, entry address, register state, stack, exception vector/VBAR setup, MMU/cache assumptions, alignment, and the 32 KiB BL33 extent.
4. Ensure generation/manifests bind all source inputs and raw LK SHA-256. Preserve a default-off, host-only, NON-INSTALLABLE artifact classification.
5. Only after static contract closure consider an independently authorized, observable first-boot test.

## Safety and scope

No device was accessed. No Boot0, TF, eMMC, TOC1 or firmware write occurred. No payload was executed. The stock host proof does not prove watchdog retention across RMR3, early-refusal recovery, real BROM/media selection or hardware boot.

All project safety gates remain false:

```
H700_MEMORY_LAYOUT_APPROVED=false
candidate_eligible=false
hardware_qualified=false
hardware_applied=0
```
