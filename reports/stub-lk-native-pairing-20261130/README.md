# Stub-LK native/SPL/capsule pairing — 2026-11-30

## Scope and ownership

The primary project is **Linkslot-Pico-for-H700**. BaseOS-MultiFrontend was used only as a pinned external build fixture for native firmware/SPL/capsule assembly and the RG34XX prepared stock inputs. This run does not represent BaseOS product development, and it does not move project ownership or the source of truth out of Linkslot.

No device access, storage writes, firmware installation or payload execution occurred.

## Reproducible run

- External host-only workflow: [BaseOS run #46333086185](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46333086185)
- Audit branch commit: `59f7b52be30f247dbbc4a53e7718d98de495ad5a`
- Artifact: [#15338324190](https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46333086185/artifacts/15338324190)
- Artifact SHA-256: `20f6366406262e871b12658d8b6c4ef81848243af9878af467c0ffd7647ef0f1`
- Linkslot source pin: `636099699f56f402ecfa9e7848f5618b431639bc`
- GammaOS LK source pin: `9bf1419a49e0af6dba8b05916df382c9c9c6d0a8`

## Build result

| Stage | Result |
|---|---|
| GammaOS LK stub-linked raw | 6,248 B; SHA-256 `a2d2168842d3c631405ce3501ba60b770b9caef7fb35d5f3cb05d3f816a17515` |
| LK raw source/generation binding | Pass |
| Final loader extent | 32,768 B; preserved |
| Native generation | `e4f81fcae50e05b9f909249c6ae2a88619d792139da3f4f4d9db519238bdbba5` |
| Firmware | 287,232 B; SHA-256 `42e265d99f7178eda2f0b06ab364ebe415b8804536430964356be0aecb6120cb`; FNV `0x93b888df` |
| Final loader | SHA-256 `771564f435bc1a2531fc351aad90738222b103299f3e7aa24447fee1f280fb50` |
| SPL | 49,152 B |
| Capsule | 131,072 B; SHA-256 `ec12fd2d759f5e14a0ec17f8a933b331ced2c9d8e289e76d67761757d86e8502` |
| Host capsule verification | 36/36 pass |
| Entry verification | 2/2 pass |

## Important non-pass: 59-byte capsule delta

The generated capsule is not byte-identical to the pinned stock capsule:

- Stock reference SHA-256: `bf886995745a0eb9b5030296f9f6163035e164b3a82183716e67ff876319289f`
- Paired capsule SHA-256: `ec12fd2d759f5e14a0ec17f8a933b331ced2c9d8e289e76d67761757d86e8502`
- Differing byte count: **59**
- Comparison result: `capsule_byte_exact_match=false`

The LK-dependent loader and generation are expected to change, so whole-file byte equality is not the right acceptance criterion for the paired candidate. However, the current artifact omitted the actual capsule binary and per-offset delta listing. It is therefore not yet proven that all 59 changes are confined to expected derived fields.

Do not waive the difference. The next Linkslot-side audit must retain both 131,072-byte capsule images and report every differing offset/range, then classify each against:
1. vendor header / TOC metadata;
2. generation and derived cookie;
3. firmware/SPL payload and references;
4. outer eGON checksum;
5. invariant regions that must remain unchanged.

Acceptance should be based on exact expected changed ranges plus byte equality everywhere else, not a blanket byte-exact comparison to the stock capsule.

## Safety classification

```
bootable=false
installable=false
hardware_qualified=false
device_io_performed=false
H700_MEMORY_LAYOUT_APPROVED=false
candidate_eligible=false
hardware_applied=0
```

The LK payload is a stub-linked regression image, not a functional bootable BL33. Host proofs do not prove physical WDT retention across RMR3, outer early-refusal recovery, or hardware boot.

## Next bounded task

Add a Linkslot-owned acceptance workflow/report that:
- consumes pinned source and the external builder output;
- stores the generated capsule and stock reference capsule;
- emits all differing offsets/ranges;
- verifies expected derived fields and invariant regions;
- preserves NON-INSTALLABLE classification and all hardware gates.

This is a Linkslot integration task. BaseOS remains an external build dependency only.
