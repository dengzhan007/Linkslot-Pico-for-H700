/*
 * VBAR contract for the H700 B stage.
 *
 * Installing a vector base is a privileged write, so it is isolated here with
 * one validation rule: VBAR bits [4:0] are RES0, therefore the base must be
 * 32-byte aligned and non-zero. Nothing calls this yet; board bring-up must
 * decide when the vector page is mapped and approved.
 *
 * Builds for AArch32 write VBAR; other targets report ENOTSUP so the contract
 * and the alignment rule stay host-testable.
 */
#ifndef H700_VECTOR_BASE_H
#define H700_VECTOR_BASE_H

#include <stdint.h>

#define H700_VECTOR_BASE_ALIGNMENT 32u

enum h700_vector_base_result {
    H700_VECTOR_BASE_OK = 0,
    H700_VECTOR_BASE_EINVAL = -1,
    H700_VECTOR_BASE_ENOTSUP = -2
};

/*
 * Writes VBAR on AArch32. Returns EINVAL for a zero or unaligned base,
 * ENOTSUP on other targets, and OK once the write is issued.
 */
enum h700_vector_base_result h700_vector_base_install(uint32_t base);

/* Reads VBAR on AArch32; returns 0 on other targets. */
uint32_t h700_vector_base_read(void);

#endif /* H700_VECTOR_BASE_H */