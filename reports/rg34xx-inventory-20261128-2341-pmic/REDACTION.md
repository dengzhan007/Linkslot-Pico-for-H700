# Publication redaction — 2026-11-28 23:41 PMIC inventory

This directory is the **complete** `build/rg34xx-inventory-20261128-234153/` output of
`scripts/run-rg34xx-inventory.ps1` (repo `a623682d`), with all 43 collected files preserved.
Five files were redacted before public upload because they carried the device serial number
and/or a local workstation path. Nothing was added, removed or reinterpreted beyond the
substitutions below.

No MAC address was present: `mac_addr=`, `wifi_mac=` and `bt_mac=` are empty in the boot
arguments. `/sys/class/sunxi_info/sys_info` and `/dev/sunxi_soc_info` were deliberately not
read, so no chipid is present either.

The `kernel-driver-provenance.txt` file contains two classes of third-party identifiers that
are intentionally kept:

- `flower@flower-B85M-D2V` — the **vendor kernel build machine** identity, published upstream
  in `/proc/version`; not a local or owner-identifying value.
- `/proc/kallsyms` **symbol names only**. The collector's own section header states
  `addresses discarded; no symbol execution`, and the published file was verified to contain
  no address column. No full `/proc/kallsyms` dump is included.

## Substitutions

| File | Original | Published |
|---|---|---|
| `cmdline.txt` | device serial in `snum=` and `androidboot.serialno=` (2 occurrences) | both replaced by `XXXXXXXXXXXXXXXXXXX` (same length, 19 bytes) |
| `live-fdt.dtb` | same serial as a string inside `chosen/bootargs` at byte offsets **94984** (`snum=`) and **95105** (`androidboot.serialno=`) | both replaced in place by 19 `X` bytes; size unchanged at **143 936 B**, all other property bytes untouched |
| `live-fdt.json` | serial twice inside `chosen_bootargs`; `file` = local absolute Windows build path | serial masked as above; `file` → `live-fdt.dtb` |
| `env-report.json` | `source` = local absolute Windows build path | `source` → `env-partition.bin` |
| `toc1-extracted/dtb-report.json` | `file` = local absolute Windows build path | `file` → `toc1-extracted\items\dtb.bin` |

JSON files were edited at text level and keep their original key order, indentation and value
formatting; only the substituted strings differ.

## Hashes (device-captured before redaction → published)

| File | SHA-256 before | SHA-256 after |
|---|---|---|
| `cmdline.txt` | `99b96313111a2730b2256c10191f85375f8f7f6f1ad9fda1932966b8c4787a42` | `f597cff02c42289ff72efe4d0437de223420a7bf6bf0853e4a1e8bbe4b084061` |
| `live-fdt.dtb` | `8bae045dfd9c47834906964d79252863b3b1e056dcecbf44085bb1734314fca3` | `bdcf0e5fc0e83ab9fa7bcdb64d9c34cc46804154b5b93f838acfb5749294eba1` |
| `live-fdt.json` | `1ad1fda1d281e38894bda758ea028ebc98874d98ea69f0a298dd299d4f74cb6f` | `dab1578276d101aa9dd7e2d0ee1e83ec0ac21fd2df08653f6ce8e5668a783fb7` |
| `env-report.json` | `1fe1ee5acec640cb6107987a983237c52fa8e12459030c02bd259ad941f35193` | `a815ef317c0663e25826e800133e40c18181c9f8bcf7f5ba362ad15accf81837` |
| `toc1-extracted/dtb-report.json` | `366287bc7b8a13056279e58d94f25037ffa70b6210ba452bc73944157c5c6665` | `dc3e662b7c519b8be6eeaa6e7e96d8038196d672ddac606332d916d896f3f4ce` |

Three of the "after" hashes are identical to earlier publications, which is itself a useful
cross-check:

- `cmdline.txt` → `f597cff0…4061` (same as 2026-11-27 and 23:27 today) — kernel command line
  unchanged across all three captures;
- `env-report.json` → `a815ef31…1837` and `toc1-extracted/dtb-report.json` → `dc3e662b…3f4ce`
  (same as 2026-11-27) — the only difference was the local path, so the redacted content
  reproduces byte-for-byte.

## The live DTB differs from other captures by 28 bytes, and that is expected

Three captures now show the same pattern. The 143 936-byte `live-fdt.dtb` differs from the
previous capture by exactly **28 bytes, always inside the FDT `memreserve` /
reserved-memory region (offsets 95 505–95 634)**:

| Capture | raw SHA-256 |
|---|---|
| 2026-11-27 18:59 | `b761cbcc…45a89` |
| 2026-11-28 23:27 | `ea42d49d…c9873` |
| 2026-11-28 23:41 | `8bae045d…fca3` |

These are per-boot KASLR / reserved-area allocations, not firmware identity and not secret
material. All other boot-chain components and the TOC1-embedded `dtb` (`c28c8738…03a1`) are
byte-identical across captures, so the device is running the same firmware.

## Two files intentionally keep the pre-redaction DTB hash

- `raw-sha256.txt` is a **verbatim** copy of the device-side manifest, so it still lists
  `live-fdt.dtb` as `8bae045d…fca3`.
- `memory-map-report.json` records that same hash in its `fdt_sha256` field, because it was
  generated from the captured DTB before masking.

Both mismatches are expected and are the record of the unredacted capture; they are not
checksum failures of the published `live-fdt.dtb`, which is listed correctly in
`SHA256SUMS.txt`. The unredacted DTB itself was not uploaded and no copy was retained.

`raw-sha256.txt` also contains device-side `/tmp/rg34xx-inventory-20261128-234153/` paths.
Those are transient device paths, not workstation paths, and are kept verbatim so the
manifest remains faithful.

## Verification

After redaction, of the 43 published files:

- 0 occurrences of the 19-byte device serial (byte-level scan, including binaries);
- 0 colon-hex MAC-shaped strings;
- 0 occurrences of the workstation user name, host name or local build path;
- 0 address lines in the `/proc/kallsyms` excerpt (symbol names only).

Structural checks: `live-fdt.dtb` still parses to **573 nodes**, `sun50iw9`, with masked
`snum=` / `androidboot.serialno=`; all 8 JSON files parse as valid UTF-8 JSON.

`SHA256SUMS.txt` covers every published file (including this note) except itself.
`hardware_applied = 0`.
