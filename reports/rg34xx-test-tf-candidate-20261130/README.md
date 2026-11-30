# RG34XX H700 test TF candidate — 2026-11-30

This report records a host-only candidate assembled from the latest successful RG34XX test-image artifact in BaseOS-MultiFrontend.

- BaseOS workflow: https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/44694656416
- BaseOS artifact: 14609459432
- BaseOS build commit: `d2003a0543ab9d5508bb2be890d7e4d1d8b9a745`
- Pairing artifact: https://github.com/dengzhan007/BaseOS-MultiFrontend/actions/runs/46346670420 (artifact 15344845895)
- Source image: 1,498,415,104 bytes; SHA-256 `6edf7e987363ee1fd446745e4f0062a70f254df322fe0f38a8f0b9385a5626f0`
- Candidate image: 1,498,415,104 bytes; SHA-256 `9f8d607878d6488e6b44e80fae93f94d83950f863890b7bfba23cfa33c30b18b`
- Compressed candidate: `rg34xx-h700-test-candidate.img.zst`, SHA-256 `a60a82538b3e1cec8fb02f9197c325bd5fbf0b5138b2dfb6466b548c7e6d62c8`

Only two extents differ from the source image:
1. LBA 16, 131,072 bytes: candidate capsule.
2. `boot` partition +40 MiB, 287,232 bytes: paired native firmware.

GPT primary/backup CRCs, boot partition geometry, source firmware and BOL4 hashes, secondary Boot0, generation/manifests, capsule/SPL eGON and hashes were checked. Readback passed for both written extents, secondary Boot0 and BOL4; byte-for-byte comparison passed everywhere outside the two declared extents.

**This is not a bootable or installable release.** Boot-ROM capsule lookup, UART board route, BL33 memory ownership and physical execution remain unqualified. No TF card was written and no payload was executed. Do not flash or boot this candidate until the separate safety gates are closed and the specific test is authorized.
