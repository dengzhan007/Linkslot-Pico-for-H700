# H700 SPL2 read-callback chain correction and block-read identification (2026-12-09)

## Scope and pinned input

Read-only analysis of the captured SPL2 image:

- Size: 49,152 bytes.
- SHA-256: `cdfc6d480a257c5ccc3f5826c4e6cbcf499163c57119390e8bebeba6964a8570`.
- Runtime VMA base: `0x20000`.

This report corrects the prior report's mistaken description of the callback pointer as a field at object offset `+0x20`. No hardware action, MMIO, writes, image build/write, or payload execution occurred.

## 1. Correct `spl_load_info` construction at 0x25b28–0x25b78

The instruction sequence is:

- `0x25b28`: call `0x29904`, which returns its input pointer plus `0xd8`.
- `0x25b2c`: read a 64-bit value from returned object offset `+0x20`; this value is saved as a 16-bit block-length field at stack offset `sp+0x58`. It is not the read callback.
- `0x25b30–0x25b38`: form the constant function address `0x25948` and store the pair `{0x25948, object_pointer}` at `sp+0x48`.
- `0x25b58–0x25b78`: pass `sp+0x48` as a `spl_load_info`-compatible object and invoke its first member with `blr x4`.

This matches U-Boot's `struct spl_load_info` layout: first member `read`, second member `priv`, followed by block length when `CONFIG_SPL_LOAD_BLOCK` is enabled (pinned source commit `5508406582f6f7120dce0c4b3059819a41788db2`, `include/spl.h`).

## 2. The fixed callback at 0x25948 is a block-read adapter

The body at `0x25948`:

1. Loads `priv` from `spl_load_info + 8`.
2. Loads a function pointer from `priv + 0x88`.
3. Loads the log2 block size from `priv + 0x28`.
4. Right-shifts the byte offset and byte count into sector and block-count units.
5. Calls the function pointer with `priv`, sector, block count and destination buffer.
6. Left-shifts the returned block count back into bytes.

This is structurally equivalent to U-Boot's SPL MMC block-reader adapter `h_spl_load_read()` in `common/spl/spl_mmc.c`, which obtains `struct blk_desc *bd = load->priv`, computes `sector = off >> bd->log2blksz`, `count = size >> bd->log2blksz`, and returns `blk_dread(bd, sector, count, buf) << bd->log2blksz`.

## 3. The indirect block_read target is initialized to 0x28470

- `0x29904` is a small accessor returning input + `0xd8`; this is the embedded block descriptor used as `spl_load_info.priv`.
- In the descriptor's enclosing allocated object, `0x29a0c` stores function address `0x28470` at enclosing-object offset `+0x160`, which equals descriptor offset `+0x88`.
- `0x29a18` and `0x29a24` install two other callbacks at offsets `+0x168` and `+0x170`.
- Thus the `priv + 0x88` function pointer consumed by `0x25948` is initialized to `0x28470` by this object-construction path.
- `0x28470` accepts a device descriptor, starting block, block count and destination buffer; it resolves a registered device through `0x297fc` and dispatches through the device's lower-level operation path (`0x283c4` / `0x28450`).

This closes the immediate callback target: the image loader uses the SPL block-device read path, not an unresolved arbitrary function pointer. The exact physical medium/interface represented by the selected runtime device and its lower-level driver still requires tracing the device-registration and boot-device selection inputs.

## 4. Implications for the image destination and extent

The initial header read at `0x25b78` targets `0x49ffffc0` (64 bytes before `0x4a000000`) and is used for FDT/legacy/raw header discrimination.

The later callback at `0x25c28` receives a calculated source offset, block-aligned byte count, and calculated destination. The `spl_image_info` fields used by this path are consistent with U-Boot's structure offsets: `load_addr` at `+0x10`, `offset` at `+0x2c`, and `size` at `+0x30`. The return value is checked against the descriptor's `size`.

This is now a proven block-read path, but this report does not claim that the raw fallback branch was selected on the historical device capture, nor that the complete `0xc0000` bytes were actually read into `0x4a000000`. That conclusion still depends on the runtime header branch, actual source offset, exact callback arguments and successful return.

## 5. Next steps

1. Resolve the selected boot-device identifier and the registered block-device object used by `0x297fc`.
2. Trace `0x28470` through `0x283c4` and `0x28450` to the concrete MMC/SD controller read implementation.
3. Symbolically derive the raw fallback branch's exact byte range and compare the request size with the read callback return handling.
4. Trace the final `spl_image_info` consumer and FIT allocation references through the handoff.

## 6. Safety disposition

No stage-map range changed. Neither `[0x4a000000,0x4a0c0000)` nor `[0x4fd00000,0x4fe00000)` is approved for reuse. No SRAM-C paint/canary, DMA, allocator expansion, MMIO, register write, firmware modification, image build/write, hardware test, or payload execution occurred. All P1 memory-ownership safety gates remain closed.
