# H700 direct-SPL production ELF: CCU and DE/VE BGR audit (2026-12-09)

## Scope and pinned artifact

Read-only static review of the **current production direct-SPL build**, distinct from the stock 2018.05 BL33 and the matched vendor BL31.

- Workflow: [H700 direct SPL build audit #171 / run 48220501916](https://github.com/dengzhan007/Linkslot-Pico-for-H700/actions/runs/48220501916), success.
- Artifact: `h700-spl-direct-audit`, ID `16245436707`.
- Build commit: `8248b8aa877d015b69ec1ac9f05b9f5e83230da9`.
- SPL ELF: 916,416 B; SHA-256 `bf36cf9e4b1ee06a71ef48666ce861062358d2b87fcf3a7b8774c164d64436d1`.
- SPL map SHA-256: `c025fcf566a06b7df8d9f9f620764722e2c875497a9d26e204fb767c3b42c54f`.
- SPL raw: 49,152 B; SHA-256 `808c15da43efcaadbba7ce7a7c157cfd70e64c1f33082629f4fb29ef0b53c999`.
- U-Boot source archive: v2026.10; build input manifest included in the artifact.
- No device, TF card, MMIO, payload or firmware write was used.

## 1. Active early clock-init call path

The final ELF symbol table and disassembly establish:

```text
board_init_f 0x20460
  -> sunxi_sram_init 0x20440      [weak stub: RET]
  -> timer_init
  -> clock_init 0x20990
       -> clock_init_safe 0x207c4
       -> gtbus_init 0x2098c      [weak stub: RET]
       -> clock_init_uart 0x208b0
       -> clock_init_sec 0x20988  [weak stub: RET]
  -> GPIO / I2C setup
  -> baseos_early_mmc 0x23488     [non-returning current direct-SPL path]
```

The direct-SPL production `board_init_f` therefore does call the early clock initializer before the MMC handoff routine. This is stronger than merely finding an unreferenced clock helper in the ELF.

The config in the same artifact has `CONFIG_CLK=y`, `CONFIG_CLK_SUNXI=y`, `CONFIG_CLK_SUN50I_H616=y`, but `CONFIG_SPL_CLK_CCF` and `CONFIG_CLK_CCF` are unset. Do not equate this SPL profile with the stock BL33's separate AArch32 clock framework or descriptor table.

## 2. Stores made by the active early clock functions

The disassembly resolves the following MMIO effective addresses:

- `clock_init_safe` constructs `0x07010250` and accesses `0x07010310` (base + `0xc0`).
- It constructs `0x03001020`, then accesses `0x03001500`, `0x03001510`, `0x0300151c`, `0x03001520`, and `0x03001540`.
- `clock_init_uart` writes zero to `0x03001524`, then read-modify-writes `0x0300190c` (base `0x03001524` + `0x3e8`).
- `sunxi_sram_init`, `gtbus_init`, and `clock_init_sec` are single-instruction `RET` stubs in this final ELF; they do not implement an SRAM mux or security/GTBUS setup in this build.

The listed addresses are the actual effective addresses from the final ELF instructions; no H700-specific semantic label is assigned to undocumented offsets.

## 3. DE/VE BGR negative result and limits

Targets under investigation (H616-family reference offsets only) are:

- DE BGR candidate: `0x03001000 + 0x60c = 0x0300160c`.
- VE BGR candidate: `0x03001000 + 0x69c = 0x0300169c`.

In this final SPL ELF:

- No exact 32-bit absolute-address literal for `0x0300160c` or `0x0300169c` was found.
- No direct disassembly immediate-form address construction/store using offsets `0x60c`, `0x69c`, `0x160c` or `0x169c` was found.
- The known active `clock_init_safe` and `clock_init_uart` paths do not store to either target.
- The early `sunxi_sram_init` hook is a stub, not a selector writer.

This is bounded negative static evidence, **not** a formal proof that no code can reach these registers: register-offset addressing, dynamically passed MMIO bases, data-driven operations, code outside the reviewed early-init path, Boot0 and asynchronous/secure-world activity are not excluded. The scan also cannot establish the live post-Boot0 register values.

## 4. P1 disposition

This narrows the direct-SPL side of the T8 question: the current production SPL does initialize some CPUX/board clock state, but the identified early clock path does not initialize the DE/VE BGR words. It therefore provides no evidence that direct-SPL establishes DE/VE isolation before entering BL33.

Combined with the stock BL33 descriptor-consumer report and the matched-BL31 targeted address scan, the DE/VE BGR state at the candidate handoff remains **UNKNOWN**. Do not copy H616 values into H700, do not infer that a disabled/gated engine is quiescent, and do not infer exclusive SRAM-C ownership.

`H700_MEMORY_LAYOUT_APPROVED=false`; `NO_SAFE_PAINT_RANGE_PROVEN`. No SRAM-C paint/canary, DMA, allocator expansion, register writes or payload execution are authorized.

Next static work remains: inspect Boot0/SPL inherited clock state evidence and trace indirect/data-driven references where source and final ELF permit. If that cannot be closed without a target readback or H700-specific documentation, preserve UNKNOWN rather than speculating.
