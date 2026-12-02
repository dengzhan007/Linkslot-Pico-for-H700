# RG34XX H700 P0 v2 one-shot candidate — 2026-12-02

## Result

**Host-side candidate build and integrity checks passed. Hardware execution has not occurred.**

- Workflow: H700 P0 watchdog native SPL capsule reproduction **#38 / run 46800952488**
- Source commit: `e93c447fa40197c860fbb2b7a43bd4135671f897`
- Artifact: `15567615837` (`h700-p0-wdt-minimal-lk-candidate-46800952488`)
- P0 settings: 8 feeds; 150,000,000 bounded CPU-delay iterations per feed
- Candidate raw LK: 7,924 B, SHA-256 `933c1057bee83753682df63a6c355fa387334ceac68218eac42f6c60f7cc7f5b`

## Independent artifact verification

The downloaded GitHub artifact ZIP had SHA-256:

`9756367c7f92975a26ba99ae0935269faa6a2d8a5c7181e219318e7d9494aa36`

Inside the ZIP:

| Object | Bytes | SHA-256 |
|---|---:|---|
| `candidate/rg34xx-h700-test-candidate.img.zst` | 93,875,893 | `3c26436c8a70cca544cf44eb3155a1f90fe6f1f2577b7f2face7924f04e1c0a0` |
| Decompressed whole-disk image | 1,498,415,104 | `0279d25daabcc19edfae0de511bf0c3955999d29141e466035a1c792faa22003` |

Reproduced locally after downloading artifact #15567615837:

```sh
zstd -t rg34xx-h700-test-candidate.img.zst
zstd -dc rg34xx-h700-test-candidate.img.zst | sha256sum
```

Both checks passed; the decompressed stream hash matched the candidate manifest and preflight output. Do not substitute the ZIP digest or inner `.zst` digest for the whole-disk readback SHA.

## Candidate composition and readback

Source image: 1,498,415,104 B, SHA-256 `6edf7e987363ee1fd446745e4f0062a70f254df322fe0f38a8f0b9385a5626f0`.

- Source image remained unchanged: `source_unchanged=true`.
- P0 capsule: SHA-256 `344cbfc11cd9baa5aba0aa0fbed4548dbb1dcbe239829838c50e8cf5c81cff0e`.
- Paired firmware: SHA-256 `fe3603d69272a1d7a956cf8a688c9ad024835f952cf165780e05c673684daa36`.
- Changes were confined to offset 8,192 B for 131,072 B (primary capsule), and offset 197,132,288 B for 287,232 B (paired firmware).
- All five preflight readback checks were `true`: capsule exact, secondary Boot0 unchanged, BOL4 unchanged, firmware exact, and all bytes outside the declared ranges unchanged.

Preflight tools: H700 test TF image preflight tools **#31 / run 46800952418 @ `e93c447fa40197c860fbb2b7a43bd4135671f897`**, success.

## Authorization and limits

The user authorized one RG34XX non-SP cold boot for the exact whole-disk SHA-256:

`0279d25daabcc19edfae0de511bf0c3955999d29141e466035a1c792faa22003`

Scope: one dedicated disposable TF card; full-disk readback of 1,498,415,104 B must match exactly; receive-only UART (GND→P1, RXD→P3, TXD floating, 115200 8N1, ≤120 s); one cold boot only. Capture must be active before the operator powers on the device. No retry, second boot, alternate image/card, memory canary, RTC/GP write or other MMIO.

At report creation time no card write, physical readback, device I/O or cold boot had occurred. The authorization is pending execution. Hardware qualification, bootable/installable status, BL33 memory ownership, and global payload-execution gate remain false. A P0 heartbeat pass cannot qualify the 32 KiB BL33 memory extent or close Milestone A.
