/*
 * Minimal freestanding memory primitives for the BL33 diagnostic images.
 *
 * The pinned LK reference is not linked into these images, so nothing provides
 * memset/memcpy there. Linking this object only into the variants that need it
 * keeps the already-executed P0/P2 images byte-identical.
 */
#ifndef H700_FREESTANDING_MEM_H
#define H700_FREESTANDING_MEM_H

#include <stddef.h>

void *h700_memset(void *destination, int value, size_t length);
void *h700_memcpy(void *destination, const void *source, size_t length);

#endif /* H700_FREESTANDING_MEM_H */