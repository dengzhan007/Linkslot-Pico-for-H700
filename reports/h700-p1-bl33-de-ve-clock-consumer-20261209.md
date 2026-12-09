# H700 BL33 — DE/VE BGR clock-gating path (read-only static audit)

**Date:** 2026-12-09
**Input:** `reports/rg34xx-inventory-20261128-2356-bootfmt/toc1-extracted/items/u-boot.bin`
**SHA-256:** `4d60a22ff13eac00dba89e0ee7df52a49852c0d9d856bec545ce40126191d127` (verified before analysis)
**Branch:** `reports` only. No source, workflow, device, TF card, MMIO or payload was touched.

**Bottom line:** BL33 contains DE and VE descriptor entries whose BGR fields are exactly `0x60c`
and `0x69c`, but **no static consumer of those entries could be closed**. The one table that does
contain `0x60c` and has a proven consumer is an **IRQ-mute** table, not a clock table. Therefore
this report does **not** claim that either BGR register is written, gated or configured by BL33 on
a cold boot. Evidence levels are stated per claim; the largest gap is the missing link between the
descriptor array and the clock core.

---

## 1. Image format, load address, instruction set

| Property | Value | Evidence |
|---|---|---|
| Size | 1 048 576 B | file |
| Load address | `0x4a000000` | image header word at file offset `0x28` = `00 00 00 4a`; header magic `"uboot"` at `0x04` |
| Version banner | `U-Boot 2018.05 (May 26 2026 - 13:55:09 +0800) Allwinner Tech` at file `0x9c2de` | string, instruction-independent |
| Instruction set | **AArch32**, mixed ARM/Thumb-2, **not AArch64** | first word `0xea00018e` = ARM `b`; ARM exception vector table at `0x4a000640` (`ldr pc,[pc,#0x14]` ×7); zero occurrences of ARM64 prologues (`fd 7b bf a9`, `fd 03 00 91`, `1f 20 03 d5`) in the whole image |

The AArch32 finding matters: an AArch64 disassembly of this file produces plausible-looking garbage
(e.g. the reset branch decodes as `ands x14,x12,x0`). All addresses below are `0x4a000000 + file_offset`
and were obtained with Capstone in ARM/Thumb mode, cross-checked by decoding each site in both modes
and keeping the one whose control flow is coherent.

## 2. Table T1 at `0x4a073f08` — contains `0x60c`, but is **IRQ-mute**, not clock

Layout: 12-byte records, `{u32 id; u32 off_a; u32 off_b}`:

| id | off_a | off_b |
|---|---|---|
| 1 | `0x400` | `0x600` |
| 2 | `0x404` | `0x604` |
| 3 | `0x408` | `0x608` |
| **4** | **`0x40c`** | **`0x60c`** |
| 5 | `0x410` | `0x610` |
| … | … | … |
| 10 | `0x424` | `0x624` |

`0x60c` is the DE BGR offset (`0x03001000 + 0x60c = 0x0300160c`), so this table is an easy false
positive. It is **not** the clock table:

- Its only code reference in the entire image is the literal at `0x4a035984`, loaded at `0x4a035920`.
- The function at `0x4a035920` scans the table with a 12-byte stride (`movs r0,#0xc; mul r2,r0,r4`),
  compares `[entry+0]` against the requested id, and on a match calls `0x4a0316b4` with
  `r1 = [entry+8]` (**the `0x6xx` value**) and `r2 = 0xff`.
- Its logging literal at `0x4a03598c` is `0x4a0798f9`, whose string is **`irq_mute_source`**
  (neighbouring literals are `[HDMI-%s] line:%d: IRQ source [%d] is not supported` and
  `... IRQ write mute: irq[%d] mask[%d]`).

So T1 maps an **IRQ source id** to a pair of mute registers and writes an 8-bit mask `0xff`.
The `0x60c` value is arithmetic coincidence with the CCU DE BGR offset, not evidence of clock gating.
**Evidence level: instruction-level** for table layout, consumer address, stride, the `0xff`
argument, and the `irq_mute_source` string.

## 3. Table T2 at `0x4a0a0afc` — 110 clock-like descriptors, DE #27 / VE #109

`0x4a0a0afc` starts an array of **110 records × `0x48` bytes**. Every record's first word is the
same pointer `0x4a0ed29c`; the records are contiguous (`0xa0afc`, `0xa0b44`, `0xa0b8c`, … ) and the
last record is VE at `0xa29a4`, so the array spans `0xa0afc`–`0xa29eb`.

The two records of interest are the only ones whose BGR field equals the requested offsets:

**DE — record #27, base `0x4a0a1294`**

| off | value | off | value |
|---|---|---|---|
| `+0x00` | `4a0ed29c` | `+0x24` | `00000600` |
| `+0x04` | `00000600` | `+0x28` | `00000400` |
| `+0x08` | `00000118` | `+0x2c` | `00000000` |
| `+0x0c` | `00000000` | `+0x30` | `00000000` |
| `+0x10` | `00000600` | `+0x34` | `00000000` |
| `+0x14` | **`0000060c`** | `+0x38` | `00000000` |
| `+0x18` | **`0000060c`** | `+0x3c` | `00000000` |
| `+0x1c` | `00000000` | `+0x40` | `00000000` |
| `+0x20` | `0000101f` | `+0x44` | `00000000` |

**VE — record #109, base `0x4a0a29a4`**

| off | value | off | value |
|---|---|---|---|
| `+0x00` | `4a0ed29c` | `+0x24` | `00000690` |
| `+0x04` | `00000690` | `+0x28` | `00000300` |
| `+0x08` | `00000118` | `+0x2c` | `00000000` |
| `+0x0c` | `00000000` | `+0x30` | `00000000` |
| `+0x10` | `00000690` | `+0x34` | `00000000` |
| `+0x14` | **`0000069c`** | `+0x38` | `00000000` |
| `+0x18` | **`0000069c`** | `+0x3c` | `4a09404f` |
| `+0x1c` | `00000804` | `+0x40` | `4a0a0848` |
| `+0x20` | `0100101f` | `+0x44` | `00000001` |

Observations that are directly readable from the bytes (descriptor level, no semantics assumed):

- DE and VE are structurally symmetric: gate offset (`0x600` / `0x690`), the same BGR offset twice
  (`0x60c` / `0x69c`), the same bit-config word `0x118`, a reset-like offset (`0x400` / `0x300`),
  and a differing flag/mask word (`0x101f` vs `0x0100101f`, `0x0` vs `0x804`).
- `0x600 + 0x0c = 0x60c` and `0x690 + 0x0c = 0x69c`: the BGR register is exactly 12 bytes after the
  gate register in both cases, consistent with one clock having a gate block and a BGR block 0xc apart.
- If the base is the CCU at `0x03001000`, the BGR fields resolve to **`0x0300160c`** and
  **`0x0300169c`**, i.e. exactly the two registers under audit.

**Evidence level: descriptor-only.** The bytes and the arithmetic are certain; that any code uses
these two records is *not* established (see §5).

## 4. Clock core that exists in this BL33 (documented for contrast)

A clock framework is present and does compute `CCU base + descriptor offset`:

- **Clock init, `0x4a0175e4`**: loads literal `0x03001000` and stores it into global `0x4a0ed2f8`;
  also stores `0x07010000` into `0x4a0ed2fc`. It then walks two tables — `0x4a0a29e0` with stride
  `0x48` for `0x3a8` bytes (13 records), clearing `[record+0x40]`, and `0x4a0a2e78` with stride
  `0x14` for `0x7a8` bytes (98 records), clearing `[[record+0x10]+0x44]`.
  **Instruction-level** that the CCU base is `0x03001000` and is kept in a global.
- **Descriptor→runtime registration, `0x4a015c7c`**: takes a descriptor pointer and a base value,
  and builds a runtime object whose register pointers are `base + desc[0x10]`, `base + desc[0x14]`,
  `base + desc[0x20]`; it also copies `desc[0x18]` and `desc[0x28]` as **bytes** (bit indices),
  `desc[0x2c]`, `desc[0x30]` (parent), `desc[0x38]`, `desc[0x40]`, and uses `desc[0x3c]` as an
  optional ops pointer (fallback `0x4a0753e4`). **Instruction-level** for this field mapping.
- **Enable/disable primitives**: `0x4a015864` and `0x4a0158c4` perform read-modify-write on the
  runtime register pointers: clear/set a bit selected by `[clk+0x1c]`, and additionally
  clear/set **bit 28 (`0x10000000`)** in the second register pointer `[clk+0x18]`.
  A further path at `0x4a015c0e` reads a runtime object's `+0x14`/`+0x18` as an address/value pair
  and stores the value through that address. **Instruction-level** for the RMW sequences; the
  semantic split between “gate”, “reset” and “bus gate” is **inferred**, not proven.

**Why this does not close the DE/VE path:** the registration schema above expects
`desc[0x18]` and `desc[0x28]` to be *bytes* (bit indices), and `desc[0x20]` to be an *offset* added
to the base. In T2, `+0x18` is `0x0000060c` and `+0x20` is `0x0000101f` / `0x0100101f`. Treating
`0x101f` as an offset from `0x03001000` yields `0x0300201f`, outside the CCU aperture. Therefore
**T2 is not the same descriptor type that `0x4a015c7c` consumes**, and T2's own consumer is still
unknown. This is positive evidence of a gap, not merely missing search effort.

## 5. Consumers of T2: what was searched and what was not found

Exhaustive static searches over the whole 1 MiB image:

| Search | Result |
|---|---|
| 32-bit literal `0x4a0a1294` (DE record base) | 1 hit, at file `0xfa450` — inside a **data** table of `{pointer, 0x17}` pairs, not code |
| 32-bit literal `0x4a0a29a4` (VE record base) | 1 hit, at file `0xfa708` — same data table |
| 32-bit literal `0x4a0a0afc` (array base) | 1 hit, at file `0xfa350` — same data table |
| Code literal/ADRP/`movw`+`movt`/`adr` to any T2 record base | **0** |
| Code reference to the `{pointer,0x17}` table at `0x4a0fa300` | **0** |
| Code literal to `0x0300160c` or `0x0300169c` | **0** (expected: the code would form `base + offset`, not the absolute value) |
| Code literal to `0x03001000` | 4 sites: `0x4a00208c`, `0x4a0020dc`, `0x4a0175e8`, `0x4a043dd0`; only `0x4a0175e8` is the clock-init “store base into global” site |

Code does reference **addresses inside the T2 region**, but not at record boundaries:

- `0x4a0175f8` loads `0x4a0a29e0` (= VE record `+0x3c`) and iterates it with stride `0x48` for 13 records.
- `0x4a017606` loads `0x4a0a1240` and stores `0x07000160` at `[+0x1c]`.
- `0x4a016c42`–`0x4a016c8c` load `0x4a0a1240` for a bit clear/set on `[[ptr]+0x1c]`.

These offsets are not `0x48`-aligned record bases and their field usage does not match T2's DE/VE
fields, so they are treated as **adjacent tables that share the region**, not as T2 consumers.

**Evidence level for §5: static search exhausted (no consumer closed).**



## 5.1. Relocation-table boundary closes the 512-entry linker-list hypothesis

The follow-up disassembly trace identified the actual AArch32 relocation routine and the complete relocation-table bounds:

- The helper at `0x4a00136c` computes `delta = relocaddr - 0x4a000000`.
- It copies the image prefix `[0x4a000000, 0x4a0e5c38)` to the relocation destination in 8-byte chunks.
- It then walks `Elf32_Rel` entries in the original image range `[0x4a0e5c38, 0x4a0fd288)`, advancing by 8 bytes. For entries where `r_info & 0xff == 23` (`R_ARM_RELATIVE`), it adds `delta` to `r_offset`, loads the 32-bit word at that relocated target, adds `delta` to the word, and stores it.
- The complete table is `0x17650` bytes / **11,978 records**. An independent parse of the pinned 1 MiB binary finds all 11,978 entries have `r_info=0x17`; every `r_offset` is unique, 4-byte aligned, strictly increasing, and lies inside the copied prefix (`0x4a000660`–`0x4a0e5c2c`).
- The previously isolated 512-record window `[0x4a0fa2c0,0x4a0fb2c0)` is merely a **subset** of this full `.rel.dyn` table, not a separate runtime registry or U-Boot linker-list table. Its records are relocation fixups.

All 110 T2 descriptor base addresses are present as `r_offset` targets in this relocation table because their first word is the same pointer `0x4a0ed29c`. That pointer target itself lies inside the relocation table: at file offset `0xed29c` it decodes as relocation record index 3,788, `{r_offset=0x4a0306bc, r_info=0x17}`. The relocation routine copies only through `0x4a0e5c38`; the target at `0x4a0ed29c` is outside the copied prefix and is relocation metadata, not a copied static data object. If relocated, the T2 pointer is adjusted to the corresponding offset in the destination's BSS/un-copied tail, not to a persistent descriptor table. The original image's startup helper also calls the Thumb `memset` at `0x4a000fe0` with fill 0 over the source range `[0x4a0e5c38,0x4a133008)` (length `0x4d3d0`), which includes the original relocation table after it has been consumed.

**Result:** the earlier possibility that the 512 `{pointer,0x17}` records form a linker-list registry is closed for this specific region: they are `.rel.dyn` relocation records. This does **not** mean T2 is unused. A subsequent wrapper-offset trace (Section 5.2) identifies the actual T2 wrapper array and its registration through the separate 98-entry clock-name table. The common first-word pointer `0x4a0ed29c` points into `.rel.dyn` and is not the ops-table pointer used by clock registration. The prior conclusion that no T2 consumer exists is superseded.


## 5.2. T2 wrapper registration and DE clock-enable MMIO path

The earlier scan used the descriptor start address as the record base and therefore missed the 12-byte wrapper header. The correct layout is:

- **110 wrapper objects** occupy [0x4a0a0af0, 0x4a0a29e0), stride 0x48.
- Each wrapper contains a 12-byte header; its T2-style descriptor begins at wrapper + 0x0c and is 0x3c bytes. The first descriptor is at 0x4a0a0afc; the final descriptor is at 0x4a0a29a4. The next, separate 13-entry PLL table begins exactly at wrapper-array end 0x4a0a29e0.
- The 98-entry clock-name table occupies [0x4a0a2e78, 0x4a0a3620), stride 0x14; each entry's +0x10 points to a wrapper base. The de entry is index 10 at 0x4a0a2f40, pointing to wrapper 0x4a0a1288 (wrapper index 27; descriptor 0x4a0a1294). The ve entry is index 16 at 0x4a0a2fb8, pointing to wrapper 0x4a0a2998 (wrapper index 109; descriptor 0x4a0a29a4).
- Clock init at 0x4a0175e4 iterates the 13-entry PLL table and registers it through 0x4a015c7c; it separately iterates all 98 name-table entries and calls 0x4a0163a4. That routine reads the wrapper pointer, prepares per-clock parent/flags data, rebases the wrapper's CCU offsets using base 0x03001000, and calls 0x4a016860. The latter allocates a runtime clock object and 0x4a0164d4 links it into the global clock list. Thus the T2 wrapper array is genuinely registered; the 512-record .rel.dyn subrange is not its registry.
- The default clock-ops table is at 0x4a075410; its enable callback slot at +0x08 is Thumb function pointer 0x4a01608d (code at 0x4a01608c). The DE wrapper's descriptor +0x34 is zero, so registration selects this default ops table.
- Display code at 0x4a023ec6 sets the DE clock parent using 0x4a0167cc/0x4a0167b8, then calls 0x4a01668a to enable the clock handle at [r6+0x14]. 0x4a01668a tail-calls 0x4a016450; that function increments the clock use count, resolves/enables parents, then invokes the ops callback at ops+8 with the wrapper pointer. The separate display init path at 0x4a01fe80 also requests the clock named de through 0x4a01fb68.

For the DE wrapper (0x4a0a1288), registration rebases the relevant fields to:

| Wrapper field | Derived value | Meaning in callback |
|---|---:|---|
| +0x1c | 0x03001600 | DE bus/gate register |
| +0x20 | 0x0300160c | DE BGR register |
| +0x24 | 0x0300160c | DE BGR register |
| +0x28 | 0 | no fourth register |
| +0x2c..+0x2f | 0x1f, 0x10, 0x00, 0x00 | bit indices 31, 16, 0, 0 |

With DE wrapper flags +0x08=0 and optional pointer +0x38=0, the default enable callback takes its no-optional-pointer path and performs three read-modify-write operations, each with DMB SY barriers:

1. Set bit 16 at 0x0300160c.
2. Set bit 0 at 0x0300160c.
3. Set bit 31 at 0x03001600.

**This confirms a stock BL33 DE clock-enable MMIO path**, rather than merely a descriptor or clock-name reference. It does not by itself prove the DE engine is programmed to fetch a framebuffer or perform DMA. The display driver's cold-boot/initcall reachability and subsequent DE engine programming remain separate questions.

The VE wrapper is also present in the 98-entry table and its rebased fields point to 0x03001690/0x0300169c; its descriptor carries a nonzero custom pointer at wrapper+0x40 that resolves to the string pll_cpu, not the default ops table. The VE registration is confirmed, but the corresponding enable callback/actual VE MMIO path is **not** claimed here.

## 6. Cold-boot reachability

Not proven. There is no symbol table in this image (raw `u-boot.bin`), so names such as
`board_init_f`, `sunxi_clk_init` or `clk_enable` are descriptive only. What is established:

- A clock-init routine exists at `0x4a0175e4` and seeds the CCU base global.
- Display-side code that requests a “de” clock exists (`0x4a01ff4a` logs
  `fail to get clk for de`), and other display code logs `Set DE clk fail` (`0x4a023f44`),
  `fail enable mgr's clock!` (`0x4a023f52`) — so *someone* can request/enable DE clocks.
- No path was traced from the ARM reset vector (`0x4a0006a0`) through `board_init_f` to
  `0x4a0175e4`, to a T2 record, to `0x4a015864`/`0x4a0158c4`, to a write of `base+0x60c`.

**Missing indirect-call evidence (explicit):**
1. No xref from any T2 record base to code, so the table→registry feed is missing.
2. No proof that `0x4a0175e4` is called on the cold path (no symbol/`init_sequence` decode performed).
3. No proof that the display driver runs at all in this boot configuration (splash may be disabled).
4. No proof of the runtime value of the base global at the time any enable would run.
5. The former `{pointer,0x17}` candidate at `0xfa300` remains a subrange of `.rel.dyn`, not a linker-list. Its relocation references explain pointer fixups; the actual T2 consumer is the wrapper/name-table registration path in Section 5.2.

## 7. direct-SPL bypass and unknown state

This image is **BL33 only** (`u-boot.bin` from the TOC1 `u-boot` item, 1 MiB). SPL/BL31 are not in
it, so this audit cannot see any pre-BL33 BGR programming. Consequently:

- Whether SPL enabled DE/VE BGR, left them gated, or never touched them is **unknown**.
- Whether BL33's clock init runs before or after any display access is **unknown**.
- The post-boot value of `0x0300160c` / `0x0300169c` cannot be inferred from this image, and this
  report makes no claim about it.

Calling “direct-SPL” a bypass of these consumers is therefore **not supported**: there is no evidence
that a consumer runs in BL33 at all, so there is nothing demonstrated to bypass. **Evidence level:
unknown.**

## 8. Claim/evidence matrix

| # | Claim | Level |
|---|---|---|
| 1 | Image is AArch32 U-Boot 2018.05, base `0x4a000000`, SHA matches | instruction-level + hash |
| 2 | T1 at `0x4a073f08` is 12-byte `{id,off_a,off_b}`, ids 1–10, `0x60c` at id 4 | instruction-level |
| 3 | T1's consumer `0x4a035920` logs `irq_mute_source` and writes mask `0xff` | instruction-level + string |
| 4 | T1 is an IRQ-mute table, **not** a clock/BGR table | instruction-level |
| 5 | T2 at `0x4a0a0afc` is 110 × `0x48`; DE #27 `0x4a0a1294`, VE #109 `0x4a0a29a4` | descriptor-level (bytes) |
| 6 | DE record carries `0x600`/`0x60c`/`0x400`; VE carries `0x690`/`0x69c`/`0x300` | descriptor-level |
| 7 | CCU base is `0x03001000` and is stored in global `0x4a0ed2f8` by `0x4a0175e4` | instruction-level |
| 8 | A clock registry at `0x4a015c7c` maps `desc[0x10]/[0x14]/[0x20]` to `base+offset` | instruction-level |
| 9 | T2's field layout does **not** match that registry schema | instruction-level (arithmetic) |
| 10 | No code xref to any T2 record base exists | static search exhausted |
| 11 | Cold-boot path to a DE/VE BGR write is not established | indirect call not closed |
| 12 | SPL/BL31 BGR state is not observable here | unknown |
| 13 | BL33 writes `0x0300160c` / `0x0300169c` in any specific boot | **not claimed** |

## 9. Method and tooling (for reproducibility)

- SHA-256 verified before opening; file copied read-only into the analysis workspace.
- Capstone 5.0.7; ARM mode decoded at every 4-byte offset, Thumb mode at every 2-byte offset,
  each site kept only when both the control flow and its literal targets were coherent.
- Literal pools resolved for both `ldr rX,[pc,#imm]` forms (ARM `PC+8`, Thumb `align4(PC)+imm`),
  plus full-image 32-bit value search for table/global addresses and `movw`/`movt`/`adr` scan.
- No debugger, emulator, device, `/dev/mem`, MMIO, payload execution or write of any kind.

## 10. What this report deliberately does not say

- It does **not** say DE/VE BGR are enabled, gated, reset or programmed by BL33.
- It does **not** say the `0x73f08` table is the DE/VE clock table.
- It does **not** say T2 is consumed by the clock framework.
- It does **not** propose any register write, patch or configuration change.


## 11. Follow-up: classify the pointer/tag region as ARM dynamic relocations (2026-12-09)

A second pass over the same hash-pinned 1 MiB input (SHA-256 `4d60a22ff13eac00dba89e0ee7df52a49852c0d9d856bec545ce40126191d127`) resolved the earlier `{pointer,0x17}` pattern. The 4,096-byte region `[0x4a0fa2c0, 0x4a0fb2c0)` contains 512 eight-byte records with the exact ELF32 `Elf32_Rel` shape `{r_offset, r_info}`. Every `r_info` is `0x17`, which the Arm ELF ABI defines as relocation type 23, `R_ARM_RELATIVE` (adjust by the program base).

Independent structural checks on all 512 entries:

- All 512 relocation types are `R_ARM_RELATIVE`; no other type appears.
- All 512 `r_offset` values are unique, word-aligned, lie within the 1 MiB image, and are sorted ascending.
- The 32-bit word at each `r_offset` is an address inside the same image, consistent with a relative relocation target.
- All 110 T2 descriptor record bases (`0x4a0a0afc + n*0x48`, `n=0..109`) appear as relocation targets. For each, the first descriptor word is the same in-image pointer `0x4a0ed29c`.

**Correction:** the earlier follow-up's “linker-generated or otherwise indexed pointer/tag registry” hypothesis is withdrawn. The 512 records are an ARM dynamic relocation table, not evidence of a clock registry or T2 consumer. The earlier `0x4a0fa300` location is simply an interior point in this relocation table. Relocation-table membership only explains why T2's pointer fields are adjusted when the image is relocated; it does not show that code iterates or uses T2 for clock operations.

T2's consumer and cold-boot reachability therefore remain unresolved. The next useful static step is to identify the exact relocation-table boundaries/relocation routine only insofar as needed to close the image's relocation lifecycle, then return to an independent search for a T2 clock consumer. Do not infer DE/VE BGR writes from these records.

No hardware, MMIO, firmware, payload, DMA, allocator or device operation was performed.
