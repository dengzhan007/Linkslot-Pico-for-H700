/*
 * rtc-gp-clear - inspect (and optionally clear) the sunxi RTC attempt pair that
 * the raw capsule uses to decide between the stock and the native branch.
 *
 * Default behaviour is READ ONLY. Writing requires an explicit --commit.
 *
 * Scope of the write, and nothing beyond it:
 *   GP14 0x07000138 <- 0
 *   GP15 0x0700013c <- 0
 * The retention word 0x070001f8 is READ AND REPORTED ONLY. It is never written,
 * because its exact semantics are not established. If bit 16 is set the capsule
 * takes the STOCK_RESUME branch regardless of the pair, so a cleared pair alone
 * would not be enough; that case is reported rather than acted on.
 *
 * Why this tool exists: /dev/mem reads through read(2) fail with EFAULT on these
 * MMIO addresses, and the device carries no devmem binary. mmap(2) takes the
 * remap_pfn_range path instead and does reach device memory when
 * CONFIG_STRICT_DEVMEM is off (it is off on this target).
 *
 * This is an RTC MMIO write. GP14/GP15 are documented general-purpose scratch
 * registers and the capsule itself already writes them on every native attempt,
 * so a write of zero is within their designed use. The residual risk is an
 * error in the address decode, which could disturb a neighbouring RTC control
 * register and would degrade (not destroy) the RTC time function.
 *
 * Exit codes
 *   0 ok
 *   2 cannot open /dev/mem
 *   3 mmap failed
 *   4 --commit given but the pair could not be verified afterwards
 */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#define PAGE_BYTES 4096UL
#define GP14 0x07000138UL
#define GP15 0x0700013cUL
#define RETENTION 0x070001f8UL
#define RESUME_BIT 0x00010000u
#define WDT_CTRL 0x030090b0UL
#define WDT_CFG 0x030090b4UL
#define WDT_MODE 0x030090b8UL
#define WDT_PAGE 0x03009000UL

int main(int argc, char **argv)
{
    int commit = 0;
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--commit")) {
            commit = 1;
        } else if (!strcmp(argv[i], "--help") || !strcmp(argv[i], "-h")) {
            printf("usage: rtc-gp-clear [--commit]\n"
                   "  default: read GP14/GP15/RETENTION only\n"
                   "  --commit: additionally write GP14=0 and GP15=0\n");
            return 0;
        } else {
            fprintf(stderr, "unknown argument: %s\n", argv[i]);
            return 1;
        }
    }

    int fd = open("/dev/mem", O_RDWR | O_SYNC);
    if (fd < 0) {
        fprintf(stderr, "open /dev/mem: %s\n", strerror(errno));
        return 2;
    }

    unsigned long base = GP14 & ~(PAGE_BYTES - 1);
    void *map = mmap(NULL, PAGE_BYTES, PROT_READ | PROT_WRITE, MAP_SHARED, fd,
                     (off_t)base);
    if (map == MAP_FAILED) {
        fprintf(stderr, "mmap %#lx: %s\n", base, strerror(errno));
        close(fd);
        return 3;
    }

    volatile unsigned int *gp14 = (volatile unsigned int *)((char *)map + (GP14 - base));
    volatile unsigned int *gp15 = (volatile unsigned int *)((char *)map + (GP15 - base));
    volatile unsigned int *ret = (volatile unsigned int *)((char *)map + (RETENTION - base));

    printf("mode        : %s\n", commit ? "COMMIT" : "READ-ONLY");
    printf("GP14        : 0x%08lx = 0x%08x\n", GP14, *gp14);
    printf("GP15        : 0x%08lx = 0x%08x\n", GP15, *gp15);
    printf("RETENTION   : 0x%08lx = 0x%08x\n", RETENTION, *ret);
    printf("resume bit16: %s\n", (*ret & RESUME_BIT) ? "SET (capsule would take stock)" : "clear");

    /* The watchdog lives on a different page. capsun refuses to take ownership
     * of an already active watchdog, so its state decides the dispatch just as
     * much as the pair does. */
    void *wmap = mmap(NULL, PAGE_BYTES, PROT_READ | PROT_WRITE, MAP_SHARED, fd,
                      (off_t)WDT_PAGE);
    int wdt_active = -1;
    if (wmap == MAP_FAILED) {
        printf("WDT page    : mmap failed: %s\n", strerror(errno));
    } else {
        volatile unsigned int *ctrl = (volatile unsigned int *)((char *)wmap + (WDT_CTRL - WDT_PAGE));
        volatile unsigned int *cfg = (volatile unsigned int *)((char *)wmap + (WDT_CFG - WDT_PAGE));
        volatile unsigned int *mode = (volatile unsigned int *)((char *)wmap + (WDT_MODE - WDT_PAGE));
        wdt_active = (*mode & 1u) != 0u;
        printf("WDT_CTRL    : 0x%08lx = 0x%08x\n", WDT_CTRL, *ctrl);
        printf("WDT_CFG     : 0x%08lx = 0x%08x\n", WDT_CFG, *cfg);
        printf("WDT_MODE    : 0x%08lx = 0x%08x\n", WDT_MODE, *mode);
        printf("wdt armed   : %s\n", wdt_active ? "YES (bit0 set -> capsule refuses native)" : "no");
        munmap(wmap, PAGE_BYTES);
    }

    int pair_zero = (*gp14 == 0u && *gp15 == 0u);
    int blocked = (*ret & RESUME_BIT) != 0u;

    if (pair_zero) {
        printf("assessment  : pair already (0,0); boot_plan() would return NATIVE_ATTEMPT\n");
    } else if (blocked) {
        printf("assessment  : pair is non-zero AND resume bit is set; clearing the pair "
               "alone would NOT redirect the next boot\n");
    } else {
        printf("assessment  : pair is non-zero and resume bit is clear; clearing the pair "
               "should let boot_plan() return NATIVE_ATTEMPT\n");
    }
    if (wdt_active == 1 && pair_zero && !blocked) {
        printf("blocker     : the empty-pair route is clean, so the refusal is the armed "
               "watchdog, not the attempt state. Clearing GP14/GP15 would change nothing.\n");
    }

    if (!commit) {
        printf("action      : none (read-only). Re-run with --commit to write GP14=GP15=0.\n");
        munmap(map, PAGE_BYTES);
        close(fd);
        return 0;
    }

    if (pair_zero) {
        printf("action      : skipped, pair is already zero\n");
        munmap(map, PAGE_BYTES);
        close(fd);
        return 0;
    }
    if (blocked) {
        printf("action      : REFUSED, resume bit is set. Clearing GP14/GP15 would not "
               "change the next dispatch, and 0x070001f8 must not be written blindly.\n");
        munmap(map, PAGE_BYTES);
        close(fd);
        return 4;
    }

    *gp14 = 0u;
    __sync_synchronize();
    *gp15 = 0u;
    __sync_synchronize();

    printf("after       : GP14 = 0x%08x, GP15 = 0x%08x\n", *gp14, *gp15);
    int ok = (*gp14 == 0u && *gp15 == 0u);
    printf("action      : %s\n", ok ? "committed, pair is (0,0)" : "WRITE DID NOT STICK");

    munmap(map, PAGE_BYTES);
    close(fd);
    return ok ? 0 : 4;
}
