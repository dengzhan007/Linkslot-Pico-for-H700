/*
 * Minimal SHA-256 for the update package (L1 integrity).
 *
 * Only the single-shot form is needed: the package is verified once before it
 * is written. No allocation, no state exposed.
 */
#ifndef H700_SHA256_H
#define H700_SHA256_H

#include <stdint.h>

#define H700_SHA256_DIGEST_BYTES 32u
#define H700_SHA256_BLOCK_BYTES 64u

void h700_sha256(const void *data, uint32_t length, uint8_t digest[H700_SHA256_DIGEST_BYTES]);

#endif /* H700_SHA256_H */
