# RG34XX original LED consumer source boundary and exact-DTB audit

## New evidence

The project's read-only \`reports\` branch contains the actual binary TOC1 DTB extracted from the RG34XX inventory, not only the normalized JSON reports:

- Path: \`reports/rg34xx-inventory-20261128-2356-bootfmt/toc1-extracted/items/dtb.bin\`
- Git blob: \`016f74804c06ed0ae0a234203a069e6f217cc196\`
- Size: 144,384 bytes
- SHA-256 from the adjacent TOC1 manifest: \`c28c87380ffab00148bf4dc457e70b8c6c576470dcfbc53df64addddf89603a1\`

A new host-only GitHub Actions audit extracts this exact binary from the \`reports\` branch, verifies its SHA-256, decodes it with \`dtc\`, and reports whether the vendor \`work_led\` and \`low_pwr_led\` properties are present. It does not access hardware, write media, or execute a target payload.

## Original kernel source availability

KNULLI's RG34XX developer documentation states that Anbernic has not published the RG34XX U-Boot and kernel source; its releases use the stock bootloader/U-Boot/kernel binaries extracted from stock firmware. Therefore the original vendor implementation of \`set_my_work_lowpwr_led()\` cannot currently be traced from an official public source. Searches of public code only surfaced the boot-log call site, not the function body.

This is a concrete source-availability boundary, not an invitation to infer the state machine from a single log line. Unless an independently published vendor source archive or matching debug symbols are found, stop repeating function-name searches and retain the original LED state machine as unknown.

Reference: [KNULLI RG34XX developer page](https://knulli.org/devices/anbernic/rg34xx/).

## Current pin classification and driver issue

Independent RG34XX package DTS files and the community runtime GPIO dump support:

- PI12 = \`work_led\` / \`work_led_ctl\` candidate.
- PI11 = \`low_pwr_led\` / \`low_pwr_led_ctl\` candidate.

The existing \`h700_rg34xx_power_led.c\` still names PI12 as a power LED and assumes active-high behavior. The board DTS tuple and one sampled runtime value do not establish electrical polarity or optical meaning. Do not enable the implementation or repurpose PI11. A semantic rename and polarity correction must wait for the exact-DTB audit result and a defensible polarity source; no behavior change is made in this audit.

## Safety

All findings are offline source/artifact analysis. No target MMIO, SMC/PSCI, firmware/media write, payload execution, or hardware application occurred. Existing fail-closed flags remain unchanged:
\`H700_MEMORY_LAYOUT_APPROVED=false\`, \`candidate_eligible=false\`, \`hardware_qualified=false\`, \`hardware_applied=0\`.
