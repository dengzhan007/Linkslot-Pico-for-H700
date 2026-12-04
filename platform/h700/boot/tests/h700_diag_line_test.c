/* Host regression for the fixed-format diagnostic line. */
#include <stdio.h>
#include <string.h>

#include "../h700_diag_line.h"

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
    char line[H700_DIAG_LINE_MAX];

    check(h700_diag_line_put("H700_RUNTIME", "ready", line, sizeof(line)) == 19u,
          "a runtime line is written");
    check(strcmp(line, "H700_RUNTIME=ready\n") == 0, "runtime line text");

    check(h700_diag_line_put("H700_UPDATE", "failed:hash-mismatch", line, sizeof(line)) == 33u,
          "an update line is written");
    check(strcmp(line, "H700_UPDATE=failed:hash-mismatch\n") == 0, "update line text");

    check(h700_diag_line_put("h700_runtime", "ready", line, sizeof(line)) == 0u,
          "a lowercase tag is refused");
    check(h700_diag_line_put("H700 RUNTIME", "ready", line, sizeof(line)) == 0u,
          "a tag with a space is refused");
    check(h700_diag_line_put("H700_RUNTIME", "", line, sizeof(line)) == 0u,
          "an empty value is refused");
    check(h700_diag_line_put("H700_RUNTIME", "read\ty", line, sizeof(line)) == 0u,
          "a control byte in the value is refused");
    check(h700_diag_line_put("H700_RUNTIME", "ready", line, 10u) == 0u,
          "a buffer too small for the whole line is refused");
    check(h700_diag_line_put(0, "ready", line, sizeof(line)) == 0u, "a missing tag is refused");
    check(h700_diag_line_put("H700_RUNTIME", 0, line, sizeof(line)) == 0u,
          "a missing value is refused");
    check(h700_diag_line_put("H700_RUNTIME", "ready", 0, sizeof(line)) == 0u,
          "a missing buffer is refused");

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: diagnostic line format\n");
    return 0;
}