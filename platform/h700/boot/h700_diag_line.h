/*
 * Fixed-format diagnostic lines.
 *
 * Hardware captures are read by tools and by eye, so the shape must not drift
 * between modules: TAG=VALUE, one line, uppercase tag, no spaces. Anything that
 * does not fit those rules is refused instead of being written half-formed.
 */
#ifndef H700_DIAG_LINE_H
#define H700_DIAG_LINE_H

#include <stdint.h>

#define H700_DIAG_LINE_MAX 96u

/*
 * Writes "TAG=VALUE\n" into out. Returns the byte count, or 0 when the tag or
 * value is invalid or the buffer cannot hold the whole line.
 */
uint32_t h700_diag_line_put(const char *tag, const char *value,
                            char *out, uint32_t capacity);

#endif /* H700_DIAG_LINE_H */
