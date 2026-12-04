#include "h700_diag_line.h"

static int tag_char(char c)
{
    return (c >= 'A' && c <= 'Z') || (c >= '0' && c <= '9') || c == '_';
}

static int value_char(char c)
{
    return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') ||
           (c >= '0' && c <= '9') || c == '_' || c == '-' || c == '.' ||
           c == ':' || c == '/' || c == ' ';
}

uint32_t h700_diag_line_put(const char *tag, const char *value,
                            char *out, uint32_t capacity)
{
    uint32_t cursor = 0u;
    uint32_t index;

    if (tag == 0 || value == 0 || out == 0 || capacity == 0u)
        return 0u;

    /* A tag must start with a letter and stay within the uppercase alphabet. */
    if (!(tag[0] >= 'A' && tag[0] <= 'Z'))
        return 0u;

    for (index = 0u; tag[index] != '\0'; ++index) {
        if (!tag_char(tag[index]))
            return 0u;
        if (cursor + 1u >= capacity)
            return 0u;
        out[cursor++] = tag[index];
    }

    if (cursor + 1u >= capacity)
        return 0u;
    out[cursor++] = '=';

    if (value[0] == '\0')
        return 0u;

    for (index = 0u; value[index] != '\0'; ++index) {
        if (!value_char(value[index]))
            return 0u;
        if (cursor + 1u >= capacity)
            return 0u;
        out[cursor++] = value[index];
    }

    if (cursor + 1u >= capacity)
        return 0u;
    out[cursor++] = '\n';
    out[cursor] = '\0';
    return cursor;
}