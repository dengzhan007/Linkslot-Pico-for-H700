/*
 * sunxi-secure-attr - read-only equivalent of the host-side Python one-liner
 *
 *     fcntl.ioctl(os.open("/dev/sunxi_soc_info", O_RDONLY), 0)
 *
 * The RG34XX BaseOS image has no python3, perl, lua or busybox ioctl applet,
 * so the same ioctl is issued from a static aarch64 helper. The helper performs
 * no writes and no mmap: it opens the character device O_RDONLY, calls
 * ioctl(fd, 0, 0) exactly once, prints the raw return value and errno, then
 * closes the descriptor.
 *
 * Output contract (first line is machine-readable):
 *   SUNXI_SECURE_ATTR=<signed decimal ioctl return value>
 *   SUNXI_SECURE_ATTR_ERRNO=<errno after the call>
 *   SUNXI_SECURE_ATTR_ERRSTR=<strerror(errno)>
 *
 * Exit codes
 *   0  ioctl returned >= 0
 *   1  wrong arguments
 *   2  cannot open /dev/sunxi_soc_info
 *   3  ioctl returned < 0 (value and errno are still printed)
 */
#include <errno.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    (void)argv;
    if (argc != 1) {
        fprintf(stderr, "usage: sunxi-secure-attr (no arguments)\n");
        return 1;
    }

    const char *node = "/dev/sunxi_soc_info";
    int fd = open(node, O_RDONLY);
    if (fd < 0) {
        int saved = errno;
        fprintf(stderr, "open %s: %s\n", node, strerror(saved));
        return 2;
    }

    errno = 0;
    int result = ioctl(fd, 0UL, 0UL);
    int saved_errno = errno;
    close(fd);

    printf("SUNXI_SECURE_ATTR=%d\n", result);
    printf("SUNXI_SECURE_ATTR_ERRNO=%d\n", saved_errno);
    printf("SUNXI_SECURE_ATTR_ERRSTR=%s\n", strerror(saved_errno));

    return result < 0 ? 3 : 0;
}
