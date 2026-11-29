# H700 BROM LBA16 → LBA512 fallback corroboration — 2026-11-29

## Question

Does the valid 256 KiB-position Boot0 capture imply that normal RG34XX stock boot can select the secondary copy even when the primary 8 KiB-position image is valid?

## Independent H700-family evidence

The public handoff for the separate `pvaibhav/BaseOS` H700 boot project reports:

- Exact 64 KiB BootROM dumps from two H700 lab devices (RG34XX SP and RG40XX V), captured twice per device, matched at SHA-256 `da649502bc3fc09fcbde1d50beaaddbf0e9390e0c7fcaacb86fac399a9188a1a`.
- Its analysis of the actual ROM code found that it accepts a 128 KiB image in SRAM `0x20000..0x3ffff` and retries a checksum-invalid primary at LBA 16 using LBA 512.
- The same handoff reports two checksum-only fallback controls reaching healthy stock Linux on both lab devices, with SRAM header byte +0x28 equal to `0x10`, confirming secondary selection.
- The handoff explicitly distinguishes this fallback behavior from arbitrary power-loss/torn-header safety. A partial header cut can set the declared image length to zero and prevent fallback.

Public source: [pvaibhav/BaseOS H700 boot project handoff](https://github.com/pvaibhav/BaseOS/blob/d299e27139abf2b2f5e83489c2b8537405b5c9d0/experiments/h700-boot-speed/HANDOFF.md), section discussing exact ROM dumps and secondary fallback. The same repository's [capsule layout notes](https://github.com/pvaibhav/BaseOS/blob/d299e27139abf2b2f5e83489c2b8537405b5c9d0/experiments/h700-boot-speed/native/capsule/README.md) independently describe the 128 KiB outer image and its two embedded candidates.

## Evidence quality and applicability

This is stronger than generic H616/Allwinner boot-order documentation: it is a public report about H700 devices and describes both ROM-dump comparison and physical checksum-fallback controls. However, the raw ROM dumps, host proof report under `/tmp/h700-brom-media-v1/REPORT.md`, and complete per-run hardware records are not published in that repository snapshot. We therefore treat it as independent H700-family corroboration, not a fully reproducible source audit or a direct test on this project's exact RG34XX unit.

The reported devices include RG34XX SP, not necessarily every RG34XX board revision. The user's exact board-level BROM behavior remains unqualified until matched against an exact-device ROM dump or equivalent primary evidence.

## Consequence for this project's captures

- Our collector's primary capture is LBA 16 (8 KiB); its outer eGON header and checksum are valid in the pinned capture.
- Our secondary capture is LBA 512 (256 KiB); it is also a valid eGON image.
- Given the independent H700 fallback result, the best-supported interpretation is: BROM uses the LBA 16 primary when its header/checksum validate, and consults LBA 512 when the primary is invalid. The existence of a valid LBA 512 image does **not** imply that normal boot selects it while LBA 16 is valid.
- Thus, for our pinned valid primary capture, the secondary image is best treated as a checksum-failure recovery candidate, not as the ordinary stock boot stage.
- This BROM-level choice is separate from the primary outer selector's internal choice between its 64 KiB inner Boot0 and 48 KiB SPL2. The latter remains unresolved because selector inputs at `0x070001f8` and `0x07000138/0x0700013c` were not captured at selection time.

## Updated conclusions

1. The earlier generic-source uncertainty about whether H700 retries LBA 512 after a bad LBA 16 primary is substantially reduced by independent H700-family ROM-dump and hardware-fallback reporting.
2. The secondary Boot0's CPU2/CPU3 helper path must not be treated as the normal path for a valid primary boot.
3. The primary's selected inner Boot0/SPL2 path is still unresolved. The corrected outer-selector audit remains the authoritative description of those two candidates.
4. Do not infer arbitrary torn-write recovery or power-loss atomicity from the existence of the secondary copy.

## Safety boundary

This correlation used public documentation and existing read-only captures only. No device was probed; no target MMIO, SID/eFuse read, payload execution, firmware/media write, or hardware application occurred. Existing gates remain closed:

`H700_MEMORY_LAYOUT_APPROVED=false`,
`candidate_eligible=false`,
`hardware_qualified=false`,
`hardware_applied=0`.
