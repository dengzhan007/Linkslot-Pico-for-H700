# H700 read-only VFS runtime integration audit — 2026-11-29

## Executive result

The repository already contains a substantial **read-only** RG34XX H700 storage/VFS implementation. It is more advanced than the older `docs/linkslot-vfs-v3-integration.md` status paragraph suggests:

`S0/Sd initialization -> CMD17-only block reader -> GPT -> FAT16/FAT32/exFAT read-only mount -> path-contained Libretro VFS v3 backend`

The implementation is host-regression tested with fake card/MMIO state. It is **not** yet linked into the H700 LK target, called from `target_init()`, or supplied through a real `H700RuntimeServicesV1` instance. It has no write/flush/rename semantics, so it cannot persist mGBA battery saves or save states.

## Implemented source and contract

### SD / block layer

- `h700_sunxi_sdc0_readonly_scan.c` performs the bounded SDC0 setup, card identification, CMD17 reader creation and primary GPT scan.
- Its header documents required platform preconditions: PIO/CCU/MMC resources already mapped, APB1/PIO clock access, card power/stability and a board-provided IO callback table.
- The scan configures pin/clock/controller state, but its media protocol is identification plus CMD17 only. It has no SD write/erase or boot-area access path.
- `h700_sunxi_mmc_block_device.c` exports only 512-byte sector reads through CMD17. The block reader has no write, erase, flush or arbitrary-command method.

### FAT / exFAT and VFS provider

- `h700_sunxi_mmc_fat_mount_gpt_partition()` mounts validated GPT partitions through the FAT reader. The source documents FAT16/FAT32/exFAT recognition and explicitly clears the volume write callback. The current end-to-end VFS bootstrap fixture is FAT32; the exFAT source is compiled into the test target, but a full exFAT-to-Libretro VFS fixture is not present in the reviewed tests.
- `h700_fat_vfs_backend.c` owns a process-lifetime provider with fixed tables for 16 file handles and 8 directory handles; it does not allocate in VFS callbacks.
- It validates an absolute mount prefix, rejects traversal/empty components and sibling mount-prefix confusion, and exposes only first-level roots `Games`, `BIOS`, `Saves`, `States`, `System` and `linkSlot`.
- It implements open/read/seek/stat/directory iteration and handle validation. File open accepts read-only mode only.
- `write`, `flush`, `remove`, `rename`, `truncate` and `mkdir` explicitly fail. The provider rejects a volume with a write callback.
- The C backend installs the static callback table through `linkslot_vfs_install()`; the Rust bridge owns the Libretro VFS v3 interface table and forwards calls to this C backend.

### Host verification

- `scripts/test-h700-fat-vfs-backend.sh` builds the real storage/VFS C translation units against synthetic FAT media and fake CMD17/MMC registers; it includes optional ASan/UBSan.
- `scripts/test-h700-sdc0-fat-vfs-bootstrap.sh` builds and exercises the complete pin/clock/card-identification/GPT/mount/backend chain against fake PIO/CCU/MMC state; it includes optional ASan/UBSan.
- Both tests assert that write-like VFS calls fail and that no SD write command is issued.
- The latest relevant H700 AArch32/AArch64 compile workflow run is [#46216726267](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/46216726267), success on source SHA `948285aa02f313a0beed5c7945619aaf3450768e`. Comparing that SHA to the current project HEAD shows no changes to the storage backend, storage tests, or their workflow definitions since the tested snapshot; later commits in that comparison were docs/other build-guard changes.
- This is host-side validation. It does not prove SDC0 pins, APB1 clock, card power, PIO/MMC MMIO permissions, or real card reads on RG34XX.

## Integration gaps found

1. **Not in the target link graph.** `platform/h700/rules.mk` does not list the storage backend, MMC/GPT/FAT objects or `linkslot_vfs.rs` bridge. The host script compiles the C storage units independently; it does not link them into LK.
2. **No target startup call site.** `target/rg34xx_h700/init.c::target_init()` currently marks the heap-ready phase only. It does not create SDC0 IO callbacks, invoke `h700_fat_vfs_scan_partition_and_install()`, or assemble runtime services.
3. **Runtime descriptor is only a contract.** `runtime_services.h` and Rust `H700RuntimeServicesV1` contain time, input and VFS services. `slot-lk-runtime::bootstrap()` validates these, constructs its event loop, invokes the VFS installer, and only then opens the static core. No RG34XX target-owned descriptor factory/call site currently supplies these services.
4. **Newlib installation is separate and not ordered into bootstrap.** `h700_newlib_install_lk_bindings()` is not called by `target_init()` and is not a member of `H700RuntimeServicesV1`. The mGBA C archive needs its allocator/syscall adapter installed before `retro_init()`; the current Rust bootstrap only orders VFS before core open.
5. **VFS installer retry contract now has a host-tested adapter, but is not target-wired.** Added `h700_fat_vfs_install_service(void *)`, matching the Rust `H700VfsInstallFn` ABI. It accepts one immutable process-lifetime install-context object, performs the read-only scan/mount/install on first call, returns true without rescanning when called again with that exact same context, and rejects a different context. The underlying low-level mount/install remains one-shot. The host bootstrap regression now checks same-context retry, no extra card commands, and rejection of a different context. A board-owned static context and `H700RuntimeServicesV1` descriptor still need to be assembled by the target startup path.
6. **No concurrency protection.** The backend header explicitly assumes serialized frontend callbacks and says it adds no SMP lock around the shared MMC FIFO. The file/dir handle tables and provider state are not safe for concurrent callers. Keep it CPU0/single-thread only until serialization is enforced or locking is added.
7. **Read-only only; no persistent save support.** mGBA may read ROM/BIOS through this VFS, but its battery-save and save-state writes cannot succeed through the current backend. The allowed `Saves`/`States` root names do not imply write support.

## Required implementation sequence

1. Keep the current CMD17-only path as the safe read-only baseline; do not add CMD24 or FAT metadata writes as part of this audit.
2. Define a board-owned, process-lifetime SDC0 IO provider and runtime service descriptor only after the PIO/APB1/MMC access and memory prerequisites are qualified.
3. Add an idempotent VFS installer wrapper with explicit provider identity/lifetime and serialized callback contract.
4. Add a distinct newlib-install service/step before static mGBA core initialization; require heap-ready and single-core gates first.
5. Build a combined host bootstrap test that composes heap-ready/newlib, time/input, read-only VFS installation and static-core open ordering.
6. Separately design persistent save writes: block CMD24 support, FAT/exFAT mutation, allocation/free-chain consistency, flush/barrier behavior, atomic replacement and power-loss recovery. Test those semantics on synthetic media before any future hardware write authorization.

## Safety boundary

No physical SD/MMC, PIO, CCU, PMIC or GIC access was performed for this audit. No target code was executed. The host tests use fake hardware and synthetic media. This document does not authorize controller MMIO, SD writes, firmware writes, payload execution or device testing.


## 2026-11-29 follow-up: exFAT end-to-end bootstrap now passes

The earlier host-verification paragraph above predates the exFAT image-fixture extension and is superseded as follows:

- H700 AArch32/AArch64 run #724 (46226133030), source SHA `56ed034bbb7532f961284f7653456b24aa18f36f`, passed both workflow jobs.
- The test script creates a real exFAT image with `mkfs.exfat`, inserts the expected nested GBA ROM and BIOS files, and supplies that image to the SDC0→CMD17→GPT p7→exFAT→Libretro VFS v3 host bootstrap.
- The job log explicitly reports PASS for both FAT32 and exFAT read-only VFS bootstrap. It also runs FAT32 under ASan/UBSan and separate FAT/exFAT image regressions at 4 KiB and 128 KiB cluster sizes.
- The earlier statement that a full exFAT-to-Libretro VFS fixture was absent is superseded. exFAT now has end-to-end **host fixture** coverage. This does not establish physical SDC0/TF-card operation or target startup integration.
- Remaining target integration gaps are unchanged: no target-owned runtime descriptor, no `target_init()` storage/newlib installation path, no target link-graph inclusion, and no SMP/concurrency qualification. The backend remains read-only and is unsuitable for battery-save/state persistence.
