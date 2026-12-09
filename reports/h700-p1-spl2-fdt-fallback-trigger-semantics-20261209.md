# H700 SPL2 FDT fallback trigger semantics (2026-12-09)

## Executive result

The no-FDT fallback is not restricted to a cleanly absent `fdt` property. In the captured SPL2, function `0x25548` calls the FDT-node lookup helper at `0x251e4`; immediately after the call, `0x25598` tests bit 31 of the return value:

- bit 31 clear (non-negative result): branch to `0x255d4` and load the referenced FIT FDT image;
- bit 31 set (negative result): enter fallback at `0x2559c`, load `gd->fdt_blob` from `[x18,#0x10]`.

Matching U-Boot v2026.10 source shows the helper's negative returns include:
- missing `fdt` property (`fdt_getprop` fails);
- malformed string property (length/NUL-termination validation fails);
- no image name for the requested index;
- named FDT image node cannot be found under `/images`.

Therefore a malformed or unresolved FIT FDT reference can also enter the inherited-`gd->fdt_blob` fallback. The branch is “FDT node lookup failed”, not simply “property absent”.

## 1. Binary branch

At `0x25594`, SPL2 calls `0x251e4` with the selected FIT context and the FDT property selector. At `0x25598`:

`tbz w0, #31, 0x255d4`

If the return is non-negative, the branch loads the FIT FDT image through `0x25304`. If negative, execution falls through:

- `0x2559c`: load `[x18,#0x10]` into x2;
- if NULL, branch to common return at `0x255c0`;
- otherwise read 32-bit totalsize at pointer +4;
- `0x255b4`: reload the same pointer;
- `0x255b8`: call memcpy `0x26c08` to copy totalsize bytes to the candidate destination.

## 2. Matching U-Boot v2026.10 source semantics

The captured SPL2 embeds `U-Boot SPL 2026.10`. Matching upstream source:
- `spl_fit_get_image_name()` returns `-EINVAL` when `fdt_getprop(ctx->fit, ctx->conf_node, type, &len)` fails or when the property is malformed.
- It returns `-E2BIG` when no string exists for the requested index.
- `spl_fit_get_image_node()` returns `-EINVAL` when the named image subnode cannot be found.
- `spl_load_fit_image` / the FDT loading routine falls back to `gd->fdt_blob` when FDT-node lookup is negative; if `gd->fdt_blob` is NULL it returns the lookup error; if non-NULL it reads `fdt_totalsize()` and copies the blob.

Source references:
- https://github.com/u-boot/u-boot/blob/v2026.10/common/spl/spl_fit.c
- https://github.com/u-boot/u-boot/blob/v2026.10/include/asm-generic/global_data.h
- https://github.com/u-boot/u-boot/blob/v2026.10/arch/arm/include/asm/global_data.h

## 3. Security and memory-safety implication

This widens the relevant trigger set:
- missing FDT property;
- malformed FDT property;
- missing named image node;
- other negative lookup errors returned by the helper.

If any such condition occurs and inherited `gd->fdt_blob` is non-NULL, the SPL2 uses that pointer and its totalsize without visible validation of pointer range, FDT magic, length bound, source extent, or destination overlap. The field's pre-SPL2 value is still unknown. No actual device FIT configuration has been captured in the repository, so no claim can be made that this fallback is reached on stock boot.

## 4. Evidence gap and next step

The reports branch contains Boot0, TOC1 and live runtime inventory artifacts, but no raw `boot` partition p4 image or extracted FIT payload/configuration. The 2026-12-02 inventory records the partition layout only. A read-only capture of `/dev/mmcblk0p4` (or at minimum the FIT image and selected configuration) is required to determine whether the shipped configuration resolves a valid FDT node.

## Safety disposition

Static binary/source analysis only. No hardware access, MMIO, register write, firmware modification, image build/write, SRAM-C paint/canary, DMA, allocator expansion, or payload execution. All P1 memory ownership and safe-paint gates remain closed.
