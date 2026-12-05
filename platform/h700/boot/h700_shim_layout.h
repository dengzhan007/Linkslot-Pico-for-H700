/*
 * P4 shim storage layout: where the shim looks for its payload.
 *
 * Measured from this image's GPT on 2026-12-05 (entry 4, "boot"):
 *   first LBA 303,104   sectors 131,072 (64 MiB)
 *
 * One header so the shim and the host packer cannot drift apart: the packer
 * compiles this file and refuses to emit a package whose declared partition
 * geometry differs from it.
 */
#ifndef H700_SHIM_LAYOUT_H
#define H700_SHIM_LAYOUT_H

#define H700_SHIM_BOOT_PARTITION_LBA 303104u
#define H700_SHIM_BOOT_PARTITION_SECTORS 131072u

#endif /* H700_SHIM_LAYOUT_H */