/* Host regression for the update result screen and its marker line. */
#include <stdio.h>
#include <string.h>

#include "../h700_update_result.h"

static int failures;

static void check(int condition, const char *message)
{
    if (!condition) {
        printf("FAIL: %s\n", message);
        ++failures;
    }
}

int main(void)
{
    struct h700_update_result_view view;
    char line[96];

    h700_update_result_view_build(H700_UPDATE_FLOW_INSTALLED, 'b', 2u, 0,
                                  H700_UPDATE_RESULT_EN, &view);
    check(strcmp(view.title, "Update complete") == 0, "english success title");
    check(strcmp(view.detail, "slot b, generation 2") == 0, "english success detail");
    check(strcmp(view.prompt, "Press any key to reboot") == 0, "success prompts reboot");

    h700_update_result_view_build(H700_UPDATE_FLOW_INSTALLED, 'b', 2u, 0,
                                  H700_UPDATE_RESULT_ZH, &view);
    check(strcmp(view.title, "更新完成") == 0, "chinese success title");
    check(strstr(view.detail, "槽位 b") != 0, "chinese detail names the slot");

    h700_update_result_view_build(H700_UPDATE_FLOW_INVALID_PACKAGE, 'a', 3u,
                                  "hash-mismatch", H700_UPDATE_RESULT_EN, &view);
    check(strcmp(view.title, "Update failed") == 0, "failure title");
    check(strcmp(view.detail, "reason: hash-mismatch") == 0, "failure detail carries the reason");
    check(strcmp(view.prompt, "Press any key to keep the current version") == 0,
          "failure prompts a reboot into the current version");

    check(h700_update_result_encode(H700_UPDATE_FLOW_INSTALLED, 'b', 2u, 0,
                                    line, sizeof(line)) == 16u, "success marker length");
    check(strcmp(line, "ok slot=b gen=2\n") == 0, "success marker text");

    check(h700_update_result_encode(H700_UPDATE_FLOW_INVALID_PACKAGE, 'a', 3u,
                                    "hash-mismatch", line, sizeof(line)) == 28u,
          "failure marker length");
    check(strcmp(line, "failed reason=hash-mismatch\n") == 0, "failure marker text");

    check(h700_update_result_encode(H700_UPDATE_FLOW_INSTALLED, 'b', 2u, 0,
                                    line, 4u) == 0u, "a short buffer is refused");
    check(h700_update_result_encode(H700_UPDATE_FLOW_INSTALLED, 'b', 2u, 0,
                                    0, sizeof(line)) == 0u, "a missing buffer is refused");

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: update result view\n");
    return 0;
}