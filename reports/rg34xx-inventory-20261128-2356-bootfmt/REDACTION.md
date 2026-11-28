# Publication redaction — 2026-11-28 23:56 boot-partition inventory

This directory is the **complete** `build/rg34xx-inventory-20261128-235630/` output of
`scripts/run-rg34xx-inventory.ps1` (repo `e712477a`), with all 44 collected files preserved.
Five files were redacted before public upload because they carried the device serial number
and/or a local workstation path. Nothing was added, removed or reinterpreted beyond the
substitutions below.

No MAC address was present: `mac_addr=`, `wifi_mac=` and `bt_mac=` are empty in the boot
arguments. `/sys/class/sunxi_info/sys_info` and `/dev/sunxi_soc_info` were deliberately not
read, so no chipid is present either.

## Values checked and deliberately kept

- **No partition UUID anywhere.** The new `boot-partition-metadata.txt` uses `blkid -p`, and
  this busybox build reports only `LABEL` and `TYPE` — no `UUID=` / `PARTUUID=` fields. The
  file therefore contains no device-fingerprinting value.
- **`gpt-fdisk.txt` disk GUID** `ab6f3888-569a-4926-9668-80941dcb40bc` is the **image-level**
  GPT disk identifier. It is fixed by the firmware image (identical on every device carrying
  this firmware), and the file is byte-identical across all three 2026-11-28 captures. It is
  not device-unique and was already published in the two earlier reports.
- **`kernel-driver-provenance.txt`** keeps `flower@flower-B85M-D2V` (vendor kernel build
  machine, published upstream in `/proc/version`) and `/proc/kallsyms` **symbol names only**;
  the file was verified to contain no address column.

## Substitutions

| File | Original | Published |
|---|---|---|
| `cmdline.txt` | device serial in `snum=` and `androidboot.serialno=` (2 occurrences) | both replaced by `XXXXXXXXXXXXXXXXXXX` (same length, 19 bytes) |
| `live-fdt.dtb` | same serial inside `chosen/bootargs` at byte offsets **94984** (`snum=`) and **95105** (`androidboot.serialno=`) | both replaced in place by 19 `X` bytes; size unchanged at **143 936 B** |
| `live-fdt.json` | serial twice inside `chosen_bootargs`; `file` = local absolute Windows build path | serial masked as above; `file` → `live-fdt.dtb` |
| `env-report.json` | `source` = local absolute Windows build path | `source` → `env-partition.bin` |
| `toc1-extracted/dtb-report.json` | `file` = local absolute Windows build path | `file` → `toc1-extracted\items\dtb.bin` |

## Hashes (device-captured before redaction → published)

| File | SHA-256 before | SHA-256 after |
|---|---|---|
| `cmdline.txt` | `99b96313111a2730b2256c10191f85375f8f7f6f1ad9fda1932966b8c4787a42` | `f597cff02c42289ff72efe4d0437de223420a7bf6bf0853e4a1e8bbe4b084061` |
| `live-fdt.dtb` | `d0690adf23d940f0fd82c8487290671873859024971f996dd375c43e7448635b` | `5128d62ff44a94df871e2f5a84d9a24e8ce2d6c24c57cf4883041d1cb7b19b37` |
| `live-fdt.json` | `c307f5d817e41ec6493c9e246c0bb44b47ba965eaa9626b4772e974131f49dd4` | `98daa64b2d3c7db025b72a70d048d027fb87e07b39f89fd388be7641e5baa930` |
| `env-report.json` | `9a5e167b99a1d5c8b793ff2ea49e209a324872e5c76028feb77256971b1cbe5c` | `a815ef317c0663e25826e800133e40c18181c9f8bcf7f5ba362ad15accf81837` |
| `toc1-extracted/dtb-report.json` | `fd6ce4c24fc055e4a1898c28bd1145076066c4ce854e5a194e999f4102b45b7e` | `dc3e662b7c519b8be6eeaa6e7e96d8038196d672ddac606332d916d896f3f4ce` |

`cmdline.txt` redacts to `f597cff0…4061` and the two path-only files to `a815ef31…1837` /
`dc3e662b…3f4ce` — identical to the 2026-11-27 and earlier 2026-11-28 publications, which is
an independent confirmation that only the paths differed.

## The live DTB keeps differing by 28 bytes, and that is expected

Four captures now show the same invariant. The 143 936-byte `live-fdt.dtb` differs from the
previous capture by exactly **28 bytes, always at offsets 95 505–95 634**, inside the FDT
`memreserve` / reserved-memory region:

| Capture | raw SHA-256 |
|---|---|
| 2026-11-27 18:59 | `b761cbcc…45a89` |
| 2026-11-28 23:27 | `ea42d49d…c9873` |
| 2026-11-28 23:41 | `8bae045d…fca3` |
| 2026-11-28 23:56 | `d0690adf…8635b` |

Per-boot KASLR / reserved-area allocation, not firmware identity, not secret material. All
other boot-chain components and the TOC1-embedded `dtb` (`c28c8738…03a1`) are byte-identical
across captures.

## Two files intentionally keep the pre-redaction DTB hash

- `raw-sha256.txt` is a **verbatim** copy of the device-side manifest, so it still lists
  `live-fdt.dtb` as `d0690adf…8635b`.
- `memory-map-report.json` records that same hash in its `fdt_sha256` field, because it was
  generated from the captured DTB before masking.

Both mismatches are expected; they are the record of the unredacted capture, not checksum
failures of the published `live-fdt.dtb`, which is listed correctly in `SHA256SUMS.txt`. The
unredacted DTB itself was not uploaded and no copy was retained.

`raw-sha256.txt` also contains device-side `/tmp/rg34xx-inventory-20261128-235630/` paths,
kept verbatim so the manifest stays faithful; they are transient device paths, not
workstation paths.

## Verification

After redaction, of the 44 published files:

- 0 occurrences of the 19-byte device serial (byte-level scan, including binaries);
- 0 colon-hex MAC-shaped strings;
- 0 occurrences of the workstation user name, host name or local build path;
- 0 `UUID=` / `PARTUUID=` fields (only the image-level GPT disk GUID remains, documented above).

Structural checks: `live-fdt.dtb` still parses to **573 nodes**, `sun50iw9`, with masked
`snum=` / `androidboot.serialno=`; all 8 JSON files parse as valid UTF-8 JSON.

`SHA256SUMS.txt` covers every published file (including this note) except itself.
`hardware_applied = 0`.
