# RG34XX matched BL31 → candidate BL33 memory-access audit

**Date:** 2026-11-30  
**External host-only fixture:** [run #46348323115](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46348323115)  
**Artifact:** [#15345655180](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46348323115/artifacts/15345655180)  
**Linkslot audit tools pin:** `bcc70afeda40a22facf0b7f90fdf3e825c438ddc`

## Result

**HOST_BL31_NO_WRITES_TO_BL33_SLOT_BEFORE_ERET**

The matched vendor BL31 binary was executed in Unicorn from its first entry through its first ERET, with the exact final 32 KiB Linkslot loader preloaded at the active BL33 address and with the same Boot0 header fields applied before execution.

| Input / result | Value |
|---|---|
| TOC1 package SHA-256 | `e6c20e3a54c51b9336c798e3a4fa1ca6c45b28c6f70456e2db9c252aa4ba4604` |
| Boot0 input SHA-256 | `b6edbf39af0bf1f35a7e2fd991c8966b04d061e247c81985d2516f695464049b` |
| BL33 slot | `[0x4a000000, 0x4a008000)` |
| Candidate loader file | 32,768 B |
| Candidate loader file SHA-256 | `695189f54c1acb41febbcd9b076ff3075def437f7ad15933661f4b75ceed9e88` |
| Candidate bytes after SPL header patch SHA-256 | `9557a65a83d36256e664d46b5b6848a2f2c8b9680b4e4823e38dfcf2a35cb480` |
| BL31 ERET | PC `0x4a000000`, SPSR `0x1d3` |
| DRAM data-access events | 47,799 (22,513 reads; 25,286 writes) |
| Grouped trace records | 442 |
| Reads overlapping BL33 slot | **0** |
| Writes overlapping BL33 slot | **0** |

The trace includes data accesses only (not instruction fetches), from matched BL31 entry through the ERET hook. The candidate loader is preloaded before the memory hooks are installed, so its setup writes are not counted as BL31 writes.

## Interpretation

For this exact package, Boot0 input, monitor binary and emulator model, BL31 performed no CPU data reads or writes overlapping the candidate's active 32 KiB BL33 loader slot before transferring control to `0x4a000000`. This is stronger than merely checking that the slot lies inside the loader extent: it is a binary-executed, address-filtered observation of the matched monitor path.

It does **not** prove physical H700 memory ownership or absence of:
- DMA or other bus masters,
- secure-world asynchronous activity outside the emulated monitor path,
- cache-line fills/prefetches not represented as Unicorn data accesses,
- hidden monitor state or accesses outside the emulator's mapped DRAM interval,
- physical silicon differences from the matched firmware inputs.

The trace stops at BL31's first ERET. The candidate BL33 is **not executed**.

## Safety classification

The external fixture continues to report `bootable=false`, `installable=false`, `hardware_qualified=false`, `device_io_performed=false`, `payload_execution_performed=false`, and `external_observation_qualified=false`.

No BaseOS `main` changes, device I/O, TF/Boot0/TOC1 writes, firmware installation or target payload execution occurred. BaseOS was used only as pinned external host-only test infrastructure.