/* Host regression for the A/B slot state machine. */
#include <stdio.h>
#include <string.h>

#include "../h700_shim_ab.h"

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
    struct h700_shim_ab_state state;
    struct h700_shim_ab_plan plan;
    static const char *const good[] = { "slot=a gen=3\n", "slot=b gen=12", "slot=a gen=0\n" };
    static const char *const bad[] = {
        "", "slot=c gen=1\n", "slot=a\n", "slot=a gen=\n", "slot=a  gen=1\n",
        "slot=a gen=1x\n", "slot=a gen=9999999999\n",
    };
    unsigned index;

    for (index = 0u; index < sizeof(good) / sizeof(good[0]); ++index) {
        memset(&state, 0, sizeof(state));
        check(h700_shim_ab_parse(good[index], (uint32_t)strlen(good[index]), &state) ==
                  H700_SHIM_AB_OK,
              "valid state line parses");
    }
    check(state.slot == 'a' && state.generation == 0u, "generation parsed");

    for (index = 0u; index < sizeof(bad) / sizeof(bad[0]); ++index) {
        memset(&state, 0x5a, sizeof(state));
        check(h700_shim_ab_parse(bad[index], (uint32_t)strlen(bad[index]), &state) ==
                  H700_SHIM_AB_INVALID_TEXT,
              "malformed state line is rejected");
    }

    check(h700_shim_ab_parse(0, 0u, &state) == H700_SHIM_AB_INVALID_TEXT,
          "empty input rejected");
    check(h700_shim_ab_parse("slot=a gen=1", 12u, 0) == H700_SHIM_AB_INVALID_ARGUMENT,
          "missing state rejected");

    h700_shim_ab_default(&state);
    check(state.slot == 'a' && state.generation == 0u, "default is slot a");

    h700_shim_ab_plan(&state, &plan);
    check(plan.first == 'a' && plan.second == 'b', "plan starts at a then b");
    state.slot = 'b';
    h700_shim_ab_plan(&state, &plan);
    check(plan.first == 'b' && plan.second == 'a', "plan follows the committed slot");

    check(h700_shim_ab_other('a') == 'b' && h700_shim_ab_other('b') == 'a',
          "other slot maps both ways");

    if (failures != 0) {
        printf("%d check(s) failed\n", failures);
        return 1;
    }
    printf("PASS: shim A/B slot state\n");
    return 0;
}