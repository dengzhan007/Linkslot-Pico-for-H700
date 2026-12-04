#include "h700_update_result.h"

static void append(char *out, unsigned *cursor, unsigned capacity, const char *text)
{
    while (*text != '\0' && *cursor + 1u < capacity)
        out[(*cursor)++] = *text++;
    out[*cursor] = '\0';
}

static void append_u32(char *out, unsigned *cursor, unsigned capacity, uint32_t value)
{
    char digits[11];
    unsigned count = 0u;
    unsigned index;

    if (value == 0u) {
        digits[count++] = '0';
    } else {
        while (value > 0u && count < sizeof(digits)) {
            digits[count++] = (char)('0' + (value % 10u));
            value /= 10u;
        }
    }
    for (index = count; index > 0u; --index) {
        if (*cursor + 1u < capacity)
            out[(*cursor)++] = digits[index - 1u];
    }
    out[*cursor] = '\0';
}

void h700_update_result_view_build(enum h700_update_flow_result result,
                                   char slot,
                                   uint32_t generation,
                                   const char *reason,
                                   enum h700_update_result_language language,
                                   struct h700_update_result_view *view)
{
    unsigned cursor = 0u;

    if (view == 0)
        return;

    if (result == H700_UPDATE_FLOW_INSTALLED) {
        view->title = language == H700_UPDATE_RESULT_ZH ? "更新完成" : "Update complete";
        append(view->detail, &cursor, sizeof(view->detail),
               language == H700_UPDATE_RESULT_ZH ? "槽位 " : "slot ");
        if (cursor + 1u < sizeof(view->detail))
            view->detail[cursor++] = slot;
        view->detail[cursor] = '\0';
        append(view->detail, &cursor, sizeof(view->detail),
               language == H700_UPDATE_RESULT_ZH ? "，第 " : ", generation ");
        append_u32(view->detail, &cursor, sizeof(view->detail), generation);
        append(view->detail, &cursor, sizeof(view->detail),
               language == H700_UPDATE_RESULT_ZH ? " 代" : "");
        view->prompt = language == H700_UPDATE_RESULT_ZH ? "按任意键重启"
                                                         : "Press any key to reboot";
        return;
    }

    view->title = language == H700_UPDATE_RESULT_ZH ? "更新失败" : "Update failed";
    append(view->detail, &cursor, sizeof(view->detail),
           language == H700_UPDATE_RESULT_ZH ? "原因：" : "reason: ");
    append(view->detail, &cursor, sizeof(view->detail),
           reason != 0 ? reason : h700_update_flow_result_name(result));
    view->prompt = language == H700_UPDATE_RESULT_ZH ? "按任意键继续使用当前版本"
                                                     : "Press any key to keep the current version";
}

uint32_t h700_update_result_encode(enum h700_update_flow_result result,
                                   char slot,
                                   uint32_t generation,
                                   const char *reason,
                                   char *out,
                                   uint32_t capacity)
{
    unsigned cursor = 0u;

    if (out == 0 || capacity < 8u)
        return 0u;
    out[0] = '\0';

    if (result == H700_UPDATE_FLOW_INSTALLED) {
        append(out, &cursor, capacity, "ok slot=");
        if (cursor + 1u < capacity)
            out[cursor++] = slot;
        out[cursor] = '\0';
        append(out, &cursor, capacity, " gen=");
        append_u32(out, &cursor, capacity, generation);
    } else {
        append(out, &cursor, capacity, "failed reason=");
        append(out, &cursor, capacity,
               reason != 0 ? reason : h700_update_flow_result_name(result));
    }
    append(out, &cursor, capacity, "\n");
    return cursor;
}
