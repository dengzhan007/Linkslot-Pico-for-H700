# LK BL33 / BaseOS native-loader boundary audit — 2026-11-30

## Executive result

**The existing controlled override path should be used; do not substitute LK bytes by an ad-hoc edit.**

The restored BaseOS workflow proves that the historical BaseOS native/SPL/capsule pipeline is reproducible. Linkslot also contains a narrow, reversible patcher that uses the BaseOS native builder as a pinned firmware/generation/SPL packaging pipeline while replacing the final loader payload with an independently validated LK raw image. This is not an ad-hoc substitution: it preserves the vendor header and 32 KiB extent and binds the raw input into generation/source hashes. The patcher mechanics have passed host tests, but the full LK-raw → native → SPL → capsule build has not yet run.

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

### Why the override must be controlled

The current branch includes `scripts/patch-baseos-native-lk-override.py` and `scripts/test-baseos-native-lk-override.py`. The patcher pins BaseOS at `cbe253a43f46cf551cc9a6c79a84015bde3686cf`, validates A32 entry/vector branches and the reserved vendor-header window, appends the LK raw to generation/source inputs, replaces only the final loader bytes after the native template map check, preserves the active 32 KiB extent, and records that the template ELF/map do not describe the final LK loader. It supports guarded apply/check/restore.

The patcher host test and BaseOS apply/check/restore steps passed in Linkslot LK Rust feasibility #1211 / run [#46328368467](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46328368467). This is implementation-mechanics evidence, not an end-to-end pairing build.

## Why the builders must remain separate

BaseOS `experiments/h700-boot-speed/native/build.py` derives the stock Linux image and TOC inputs, compiles a separate AArch32 native loader from `entry32.S`, `loader.c`, `runtime.c` and related FDT/display sources, injects the vendor header material into that loader, and emits monitor/DTBO/DTB/loader firmware extents. This is a Linux handoff path.

Linkslot LK-as-BL33 is a distinct design: LK itself must be the BL33 entry payload. It requires a separate, explicit artifact builder and manifest. The controlled patcher does provide the intended LK-as-BL33 substitution route: it retains BaseOS's pinned firmware/SPL packaging and source-provenance machinery while ensuring the final 32 KiB loader bytes are LK raw plus the vendor header. The native Linux loader ELF/map remain template artifacts only. This route still requires an actual paired build and must not be confused with the ordinary BaseOS Linux boot path.

## Corrected next steps

1. Keep the restored BaseOS stock-only reproduction as the byte-exact baseline.
2. Add a separate BaseOS-side host-only workflow that regenerates the current 6,252 B stub-linked LK raw, applies the existing patcher, and builds native → SPL → capsule.
3. Verify BL31 → BL33 contract fields, raw/header/entry/vector hashes, 32 KiB extent, generation/source hash binding, firmware FNV, and SPL/capsule generation linkage.
4. Mark the resulting artifact `bootable=false`, `installable=false`, `hardware_qualified=false`; it is only a pairing regression because the current raw is stub-linked.
5. Only after the payload and static contract are upgraded should an independently authorized, observable first-boot test be considered.

## Safety and scope

No device was accessed. No Boot0, TF, eMMC, TOC1 or firmware write occurred. No payload was executed. The stock host proof does not prove watchdog retention across RMR3, early-refusal recovery, real BROM/media selection or hardware boot.

All project safety gates remain false:

```
H700_MEMORY_LAYOUT_APPROVED=false
candidate_eligible=false
hardware_qualified=false
hardware_applied=0
```
