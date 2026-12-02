# RG34XX DRAM retention PFN metadata decode

- Input: `build/rg34xx-inventory-20261202-155626/dram-pfn-metadata.txt`
- Kernel: `4.9.170`
- PFN: `0x40000`
- Page: `0x40000000`–`0x40001000`
- Raw kpageflags: `2c00000000000000` = `0x2c`
- Raw kpagecount: `0000000000000000` = `0`
- Classification: **NO_MAPPING_OBSERVED_AT_SAMPLE**
- Gate: **BLOCKED_OWNERSHIP_NOT_PROVEN**

| KPF | Bit | Set |
|---|---:|---:|
| `KPF_UPTODATE` | 3 | 1 |
| `KPF_LRU` | 5 | 1 |
| `KPF_ACTIVE` | 6 | 0 |
| `KPF_BUDDY` | 10 | 0 |
| `KPF_MMAP` | 11 | 0 |
| `KPF_ANON` | 12 | 0 |
| `KPF_SWAPBACKED` | 14 | 0 |
| `KPF_COMPOUND_HEAD` | 15 | 0 |
| `KPF_COMPOUND_TAIL` | 16 | 0 |
| `KPF_HUGE` | 17 | 0 |
| `KPF_HWPOISON` | 19 | 0 |
| `KPF_RESERVED` | 32 | 0 |

- page_mapcount: **0** (not a reference count or process ID)
- page_owner: NOT AVAILABLE
- process identity: NOT IDENTIFIED
- `H700_MEMORY_LAYOUT_APPROVED`: `false`

> The page must not be treated as free scratch. This sample does not prove the BL31 snapshot/restore corrupts it; safe use requires proof of exact save-before-training, restore-before-Linux-resume, and CPU/DMA/cache quiescence.

## Linux v4.9.170 source references

- UAPI KPF definitions: https://github.com/gregkh/linux/blob/v4.9.170/include/uapi/linux/kernel-page-flags.h
- page flags/count implementation: https://github.com/gregkh/linux/blob/v4.9.170/fs/proc/page.c
- internal KPF_RESERVED mapping: https://github.com/gregkh/linux/blob/v4.9.170/include/linux/kernel-page-flags.h

> KPF definitions and proc implementation checked against upstream stable v4.9.170; exact vendor build-ID source tree not recovered.
