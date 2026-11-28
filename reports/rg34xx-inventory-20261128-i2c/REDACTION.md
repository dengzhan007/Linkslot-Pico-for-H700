# Publication redaction — 2026-11-28 I2C/PMIC inventory

This directory is the **complete** `build/rg34xx-inventory-20261128-232707/` output of
`scripts/run-rg34xx-inventory.ps1` (repo `0df36565`), with all 43 collected files preserved.
Five files were redacted before public upload because they carried the device serial number
and/or a local workstation path. Nothing was added, removed or reinterpreted beyond the
substitutions below.

No MAC address was present: `mac_addr=`, `wifi_mac=` and `bt_mac=` are empty in the boot
arguments. `/sys/class/sunxi_info/sys_info` and `/dev/sunxi_soc_info` were deliberately not
read, so no chipid is present either. The string `flower@flower-B85M-D2V` in
`kernel-driver-provenance.txt` is the **vendor kernel build machine** identity, published
upstream in `/proc/version`; it is not a local or owner-identifying value and is kept as
provenance evidence.

## Substitutions

| File | Original | Published |
|---|---|---|
| `cmdline.txt` | device serial in `snum=` and `androidboot.serialno=` (2 occurrences) | both replaced by `XXXXXXXXXXXXXXXXXXX` (same length, 19 bytes) |
| `live-fdt.dtb` | same serial as a string inside `chosen/bootargs` at byte offsets **94984** (`snum=`) and **95105** (`androidboot.serialno=`) | both replaced in place by 19 `X` bytes; size unchanged at **143 936 B**, DTB structure and all other property bytes untouched |
| `live-fdt.json` | serial twice inside `chosen_bootargs`; `file` = local absolute Windows build path | serial masked as above; `file` → `live-fdt.dtb` |
| `env-report.json` | `source` = local absolute Windows build path | `source` → `env-partition.bin` |
| `toc1-extracted/dtb-report.json` | `file` = local absolute Windows build path | `file` → `toc1-extracted\items\dtb.bin` |

The JSON files were edited at text level and keep their original key order, indentation and
value formatting; only the substituted strings and the resulting byte counts differ.

## Hashes (device-captured before redaction → published)

| File | SHA-256 before | SHA-256 after |
|---|---|---|
| `cmdline.txt` | `99b96313111a2730b2256c10191f85375f8f7f6f1ad9fda1932966b8c4787a42` | `f597cff02c42289ff72efe4d0437de223420a7bf6bf0853e4a1e8bbe4b084061` |
| `live-fdt.dtb` | `ea42d49d0fe45e23a0b8f5434b744861530b64c1253e2895eceab66f5abc9873` | `2aed0028c0ea58c7789db3e943912308cfbf76b49ed08accf90c39093a794dbb` |
| `live-fdt.json` | `78c22071e328df46cbb226b759c58878a28732dd507bab1330af8bb8baada6f4` | `c09648b3bd9ce7975a462fa1c9e1ac82094d9aff11f365c7779fcf13d75fb9fe` |
| `env-report.json` | `1e44569e4ec4d6782cdd11847543db421267d1babd7887b3d928349e2ffd925b` | `a815ef317c0663e25826e800133e40c18181c9f8bcf7f5ba362ad15accf81837` |
| `toc1-extracted/dtb-report.json` | `c0e8fe12327b22b028cccce469544c1efa9aff854b2bf175fd30fe2e6345a3e8` | `dc3e662b7c519b8be6eeaa6e7e96d8038196d672ddac606332d916d896f3f4ce` |

`cmdline.txt` redacts to exactly the same hash as the 2026-11-27 publication
(`f597cff0…4061`), which independently confirms the kernel command line did not change
between the two captures.

## The live DTB differs from 2026-11-27 by 28 bytes, and that is expected

The 2026-11-27 capture's `live-fdt.dtb` hashed to `b761cbcc…45a89`; this one hashed to
`ea42d49d…abc9873` **before** redaction. A byte-wise diff of the two 143 936-byte files shows
exactly **28 differing bytes, all inside the FDT `memreserve` / reserved-memory region
(offsets 95 505–95 634)**. These are per-boot KASLR / reserved-area allocations, not firmware
identity and not secret material. The other 143 908 bytes are identical, the TOC1-embedded
`dtb` is byte-identical (`c28c8738…03a1`), and every other boot-chain component matches
2026-11-27 exactly — so the device is running the same firmware.

## Two files intentionally keep the pre-redaction DTB hash

- `raw-sha256.txt` is a **verbatim** copy of the device-side manifest, so it still lists
  `live-fdt.dtb` as `ea42d49d…abc9873`.
- `memory-map-report.json` records that same hash in its `fdt_sha256` field, because it was
  generated from the captured DTB before masking.

Both mismatches are expected and are the record of the unredacted capture; they are not
checksum failures of the published `live-fdt.dtb`, which is listed correctly in
`SHA256SUMS.txt`. The unredacted DTB itself was not uploaded and no copy was retained.

`raw-sha256.txt` also contains device-side `/tmp/rg34xx-inventory-20261128-232707/` paths.
Those are transient paths on the device, not workstation paths, and are kept verbatim so the
manifest remains a faithful record.

## Verification

After redaction, of the 43 published files:

- 0 occurrences of the 19-byte device serial (byte-level scan, including binaries);
- 0 colon-hex MAC-shaped strings;
- 0 occurrences of the workstation user name, host name or local build path.

Structural checks on the redacted files:

- `live-fdt.dtb` still parses to **573 nodes**, `sun50iw9`, 5 interrupt controllers,
  2 timer nodes, and its `chosen_bootargs` shows the masked `snum=` / `androidboot.serialno=`;
- all 8 published JSON files parse as valid UTF-8 JSON.

`SHA256SUMS.txt` covers every published file (including this note) except itself.
`hardware_applied = 0`.
