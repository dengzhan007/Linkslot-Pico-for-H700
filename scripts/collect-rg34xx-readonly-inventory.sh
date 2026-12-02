#!/bin/sh
# Read-only RG34XX/H700 boot inventory. The source block device is never an output.
set -eu
umask 077

usage() {
    echo "Usage: $0 [BLOCK_DEVICE [OUTPUT_DIR]]" >&2
    echo "Example: $0 /dev/mmcblk0 /tmp/rg34xx-readonly-inventory" >&2
    exit 2
}

if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    usage
fi

DISK="${1:-}"
OUTDIR="${2:-}"
ROOTDEV=""
ROOTARG=""

# Always record the root= argument, even when the whole-disk device was
# supplied explicitly by the Windows ADB wrapper.
for arg in $(cat /proc/cmdline 2>/dev/null || true); do
    case "$arg" in
        root=*) ROOTARG="${arg#root=}" ;;
    esac
done
case "$ROOTARG" in
    /dev/*) ROOTDEV="$ROOTARG" ;;
esac

if [ -z "$DISK" ]; then
    case "$ROOTDEV" in
        /dev/mmcblk*p[0-9]*) DISK="${ROOTDEV%p*}" ;;
        /dev/nvme*n*p[0-9]*) DISK="${ROOTDEV%p*}" ;;
        /dev/sd[a-z][0-9]*) DISK="${ROOTDEV%[0-9]*}" ;;
        *)
            echo "error: cannot derive the SD block device from root=$ROOTDEV" >&2
            echo "Pass the whole-disk device explicitly, for example /dev/mmcblk0." >&2
            exit 1
            ;;
    esac
fi

[ -b "$DISK" ] || {
    echo "error: '$DISK' is not a block device" >&2
    exit 1
}
command -v dd >/dev/null 2>&1 || { echo "error: dd not found" >&2; exit 1; }
command -v sha256sum >/dev/null 2>&1 || { echo "error: sha256sum not found" >&2; exit 1; }

if [ -z "$OUTDIR" ]; then
    STAMP="$(date +%Y%m%d-%H%M%S 2>/dev/null || echo run)"
    OUTDIR="/tmp/rg34xx-readonly-inventory-$STAMP"
fi
[ ! -e "$OUTDIR" ] || {
    echo "error: output path already exists: $OUTDIR" >&2
    exit 1
}
mkdir -p "$OUTDIR"

BASE="${DISK##*/}"
{
    echo "collector=rg34xx-readonly-inventory-v1"
    echo "disk=$DISK"
    echo "root_argument_from_cmdline=$ROOTARG"
    echo "root_device_from_cmdline=$ROOTDEV"
    echo "captured_at=$(date 2>/dev/null || echo unknown)"
    echo "block_device_bytes:"
    if command -v blockdev >/dev/null 2>&1; then
        blockdev --getsize64 "$DISK" 2>&1 || true
        echo "logical_sector_size:"
        blockdev --getss "$DISK" 2>&1 || true
        echo "read_only_flag:"
        blockdev --getro "$DISK" 2>&1 || true
    else
        echo "blockdev utility unavailable"
    fi
} > "$OUTDIR/summary.txt"

capture_proc() {
    name="$1"
    path="$2"
    if [ -r "$path" ]; then
        cat "$path" > "$OUTDIR/$name"
    else
        echo "NOT_PRESENT: $path" > "$OUTDIR/$name"
    fi
}

capture_proc "cmdline.txt" "/proc/cmdline"
capture_proc "cpuinfo.txt" "/proc/cpuinfo"
capture_proc "meminfo.txt" "/proc/meminfo"
capture_proc "iomem.txt" "/proc/iomem"
capture_proc "partitions.txt" "/proc/partitions"
capture_proc "mounts.txt" "/proc/mounts"
capture_proc "interrupts.txt" "/proc/interrupts"

# Identify the boot and boot-resource partition formats without mounting them
# or reading their payload contents. blkid -p probes metadata read-only.
{
    echo "collector=rg34xx-boot-partition-format-readonly-v1"
    echo "access=sysfs metadata and blkid read-only probe only"
    echo "no_partition_mount=1"
    echo "no_partition_write=1"
    for part in "${BASE}p2" "${BASE}p4"; do
        sys="/sys/class/block/$part"
        dev="/dev/$part"
        [ -r "$sys/uevent" ] || continue
        echo
        echo "-- $dev --"
        cat "$sys/uevent" 2>&1 || true
        for field in start size ro; do
            [ -r "$sys/$field" ] || continue
            printf '%s=' "$field"
            cat "$sys/$field" 2>&1 || true
        done
        if command -v blkid >/dev/null 2>&1 && [ -b "$dev" ]; then
            echo "[blkid -p -o export]"
            blkid -p -o export "$dev" 2>&1 || true
        else
            echo "blkid_unavailable_or_partition_node_missing=1"
        fi
    done
} > "$OUTDIR/boot-partition-metadata.txt"

# Resolve Linux I2C adapter numbering and PMIC-driver ownership without
# opening /dev/i2c-N, scanning the bus, or reading/writing PMIC registers.
# Only sysfs metadata, kernel config text, and filtered existing dmesg lines
# are collected. This is deliberately safe to run on the stock RG34XX kernel.
{
    echo "collector=rg34xx-i2c-pmic-runtime-readonly-v1"
    echo "captured_at=$(date 2>/dev/null || echo unknown)"
    echo "kernel=$(uname -a 2>&1 || echo unknown)"
    echo "access=read-only sysfs/procfs and existing dmesg text"
    echo "no_i2c_device_open=1"
    echo "no_i2c_bus_scan=1"
    echo "no_pmic_register_read_or_write=1"
    echo "no_mmio_or_smc=1"

    echo
    echo "== relevant kernel configuration =="
    CONFIG_COUNT=0
    for config in /proc/config.gz "/boot/config-$(uname -r 2>/dev/null)" /boot/config; do
        [ -r "$config" ] || continue
        echo "-- $config --"
        case "$config" in
            *.gz)
                if command -v gzip >/dev/null 2>&1; then
                    gzip -dc "$config" 2>/dev/null | grep -E '^(CONFIG_(I2C|I2C_CHARDEV|I2C_SUNXI|SUNXI_I2C|SUNXI_S_TWI|MFD_AXP|REGULATOR_AXP|AXP2202|AXP717)=|# CONFIG_(I2C|I2C_CHARDEV|I2C_SUNXI|SUNXI_I2C|SUNXI_S_TWI|MFD_AXP|REGULATOR_AXP|AXP2202|AXP717) is not set)' || true
                    CONFIG_COUNT=$((CONFIG_COUNT + 1))
                else
                    echo "gzip utility unavailable; config not decoded"
                fi
                ;;
            *)
                grep -E '^(CONFIG_(I2C|I2C_CHARDEV|I2C_SUNXI|SUNXI_I2C|SUNXI_S_TWI|MFD_AXP|REGULATOR_AXP|AXP2202|AXP717)=|# CONFIG_(I2C|I2C_CHARDEV|I2C_SUNXI|SUNXI_I2C|SUNXI_S_TWI|MFD_AXP|REGULATOR_AXP|AXP2202|AXP717) is not set)' "$config" || true
                CONFIG_COUNT=$((CONFIG_COUNT + 1))
                ;;
        esac
    done
    [ "$CONFIG_COUNT" -gt 0 ] || echo "NOT_PRESENT: no readable kernel config export"

    echo
    echo "== I2C character-device adapters (metadata only) =="
    I2CDEV_COUNT=0
    for node in /sys/class/i2c-dev/i2c-*; do
        [ -e "$node" ] || [ -L "$node" ] || continue
        I2CDEV_COUNT=$((I2CDEV_COUNT + 1))
        echo "-- $node --"
        for attr in name dev uevent; do
            if [ -r "$node/$attr" ]; then
                echo "[$attr]"
                cat "$node/$attr"
            fi
        done
        for link in device device/of_node device/driver; do
            if [ -e "$node/$link" ] || [ -L "$node/$link" ]; then
                echo "[$link]"
                if command -v readlink >/dev/null 2>&1; then
                    readlink -f "$node/$link" 2>&1 || true
                else
                    ls -ld "$node/$link" 2>&1 || true
                fi
            fi
        done
    done
    [ "$I2CDEV_COUNT" -gt 0 ] || echo "NOT_PRESENT: no /sys/class/i2c-dev/i2c-* adapters exported"

    echo
    echo "== I2C core adapters and PMIC client binding (metadata only) =="
    I2C_CORE_COUNT=0
    for node in /sys/bus/i2c/devices/i2c-* /sys/bus/i2c/devices/*-0034; do
        [ -e "$node" ] || [ -L "$node" ] || continue
        I2C_CORE_COUNT=$((I2C_CORE_COUNT + 1))
        echo "-- $node --"
        for attr in name modalias uevent; do
            if [ -r "$node/$attr" ]; then
                echo "[$attr]"
                cat "$node/$attr"
            fi
        done
        for link in device device/of_node device/driver of_node driver; do
            if [ -e "$node/$link" ] || [ -L "$node/$link" ]; then
                echo "[$link]"
                if command -v readlink >/dev/null 2>&1; then
                    readlink -f "$node/$link" 2>&1 || true
                else
                    ls -ld "$node/$link" 2>&1 || true
                fi
            fi
        done
    done
    [ "$I2C_CORE_COUNT" -gt 0 ] || echo "NOT_PRESENT: no I2C core adapter/client metadata exported"

    echo
    echo "== I2C device nodes (names and permissions only; never opened) =="
    if ls /dev/i2c-* >/dev/null 2>&1; then
        ls -l /dev/i2c-* 2>&1 || true
    else
        echo "NOT_PRESENT: /dev/i2c-*"
    fi

    echo
    echo "== I2C/TWI/PMIC kernel log lines =="
    if command -v dmesg >/dev/null 2>&1; then
        dmesg 2>/dev/null | grep -iE 'i2c|twi|axp2202|axp717|pmic|x-powers' || true
    else
        echo "NOT_PRESENT: dmesg utility"
    fi
} > "$OUTDIR/i2c-pmic-runtime.txt"

# Capture the active kernel input declarations and any already-exported
# pinctrl diagnostics. This block is read-only: it does not start event
# streaming, mount debugfs, request GPIOs, or alter pin configuration.
{
    echo "== /proc/bus/input/devices (read-only) =="
    if [ -r /proc/bus/input/devices ]; then
        cat /proc/bus/input/devices
    else
        echo "NOT_PRESENT: /proc/bus/input/devices"
    fi

    echo
    echo "== getevent -lp device capabilities (read-only; no event stream) =="
    if command -v getevent >/dev/null 2>&1; then
        getevent -lp 2>&1 || echo "GETEVENT_LIST_FAILED"
    else
        echo "NOT_PRESENT: getevent"
    fi

    echo
    echo "== existing pinctrl pinmux/pinconf readback (read-only; no debugfs mount) =="
    PINCTRL_DEBUG="/sys/kernel/debug/pinctrl"
    if [ -d "$PINCTRL_DEBUG" ] && [ -r "$PINCTRL_DEBUG" ]; then
        PINCTRL_FILES=0
        for file in "$PINCTRL_DEBUG"/*/pinmux-pins "$PINCTRL_DEBUG"/*/pinconf-pins; do
            [ -r "$file" ] || continue
            PINCTRL_FILES=$((PINCTRL_FILES + 1))
            echo "-- $file"
            if grep -E '(^|[^[:alnum:]_])P(A([0-9]|1[0-2])|E[0-3])([^[:alnum:]_]|$)' "$file"; then
                :
            else
                echo "NO_MATCHING_RG34XX_INPUT_PINS"
            fi
        done
        [ "$PINCTRL_FILES" -gt 0 ] || echo "NOT_PRESENT: pinmux-pins/pinconf-pins files"
    else
        echo "NOT_PRESENT: $PINCTRL_DEBUG (not mounted/readable; collector did not mount it)"
    fi

    echo
    echo "== existing gpiolib requested-line state (read-only; no debugfs mount) =="
    GPIO_DEBUG="/sys/kernel/debug/gpio"
    if [ -r "$GPIO_DEBUG" ]; then
        echo "-- $GPIO_DEBUG --"
        cat "$GPIO_DEBUG"
    else
        echo "NOT_PRESENT_OR_READABLE: $GPIO_DEBUG (collector did not mount debugfs)"
    fi
} > "$OUTDIR/input-runtime.txt"

# Capture the kernel page size so CMA PFNs can be converted to byte ranges.
# getconf is preferred; older Android userspaces may omit it, so fall back to
# the KernelPageSize reported for this process in /proc/self/smaps.
PAGE_SIZE=""
PAGE_SIZE_SOURCE=""
if command -v getconf >/dev/null 2>&1; then
    PAGE_SIZE="$(getconf PAGESIZE 2>/dev/null || getconf PAGE_SIZE 2>/dev/null || true)"
    case "$PAGE_SIZE" in
        ''|*[!0-9]*) PAGE_SIZE="" ;;
        *) PAGE_SIZE_SOURCE="getconf" ;;
    esac
fi
if [ -z "$PAGE_SIZE" ] && [ -r /proc/self/smaps ]; then
    PAGE_SIZE_KB="$(awk '/^KernelPageSize:/ { print $2; exit }' /proc/self/smaps 2>/dev/null || true)"
    case "$PAGE_SIZE_KB" in
        ''|*[!0-9]*) PAGE_SIZE="" ;;
        *)
            PAGE_SIZE=$((PAGE_SIZE_KB * 1024))
            PAGE_SIZE_SOURCE="proc-self-smaps"
            ;;
    esac
fi
case "$PAGE_SIZE" in
    ''|*[!0-9]*)
        echo "NOT_PRESENT: getconf and /proc/self/smaps unavailable" > "$OUTDIR/page-size.txt"
        echo "not-present" > "$OUTDIR/page-size-source.txt"
        ;;
    *)
        echo "$PAGE_SIZE" > "$OUTDIR/page-size.txt"
        echo "$PAGE_SIZE_SOURCE" > "$OUTDIR/page-size-source.txt"
        ;;
esac

{
    echo "== kernel =="
    uname -a 2>&1 || true
    echo
    echo "== device-tree model / compatible =="
    for prop in model compatible; do
        path="/sys/firmware/devicetree/base/$prop"
        if [ -r "$path" ]; then
            printf '%s: ' "$prop"
            tr '\000' '\n' < "$path"
        else
            echo "$prop: NOT_PRESENT"
        fi
    done
    echo
    echo "== block sysfs =="
    for node in "/sys/class/block/$BASE" /sys/class/block/"$BASE"p*; do
        [ -e "$node" ] || continue
        echo "-- $node --"
        for attr in dev size start partition ro removable uevent; do
            if [ -r "$node/$attr" ]; then
                echo "[$attr]"
                cat "$node/$attr"
            fi
        done
    done
    echo
    echo "== partition labels =="
    if [ -d /dev/disk/by-partlabel ]; then
        ls -l /dev/disk/by-partlabel 2>&1 || true
    else
        echo "NOT_PRESENT"
    fi
} > "$OUTDIR/device-and-block-layout.txt"

if [ -r /sys/firmware/fdt ]; then
    cat /sys/firmware/fdt > "$OUTDIR/live-fdt.dtb"
    echo "live_fdt=present" >> "$OUTDIR/summary.txt"
else
    echo "live_fdt=not-exported-by-kernel" >> "$OUTDIR/summary.txt"
fi

if command -v sfdisk >/dev/null 2>&1; then
    sfdisk --dump "$DISK" > "$OUTDIR/gpt-sfdisk.txt" 2>&1 || true
elif command -v fdisk >/dev/null 2>&1; then
    fdisk -l "$DISK" > "$OUTDIR/gpt-fdisk.txt" 2>&1 || true
else
    echo "Neither sfdisk nor fdisk is installed." > "$OUTDIR/gpt-tool-unavailable.txt"
fi

if command -v dmesg >/dev/null 2>&1; then
    dmesg 2>/dev/null | grep -iE 'sunxi|dram|memory|lcd|panel|backlight|axp|pmic|mmc|boot|uart|serial|reserved|cma|memblock|framebuffer|boot_fb|disp_reserve|secure|tee|bl31' \
        > "$OUTDIR/dmesg-hardware-lines.txt" || true
fi

{
    echo "== H700 display engine state (read-only) =="
    DISPLAY_SYS="/sys/class/disp/disp/attr/sys"
    if [ -r "$DISPLAY_SYS" ]; then
        echo "-- $DISPLAY_SYS --"
        cat "$DISPLAY_SYS"
    else
        echo "NOT_READABLE_OR_ABSENT: $DISPLAY_SYS"
    fi

    echo
    echo "== framebuffer geometry and mode attributes (read-only) =="
    FB="/sys/class/graphics/fb0"
    if [ -d "$FB" ]; then
        for attr in name mode modes virtual_size stride pan bits_per_pixel; do
            if [ -r "$FB/$attr" ]; then
                echo "[$FB/$attr]"
                cat "$FB/$attr"
            else
                echo "NOT_READABLE_OR_ABSENT: $FB/$attr"
            fi
        done
    else
        echo "NOT_PRESENT: $FB"
    fi
    if [ -r /proc/fb ]; then
        echo "[/proc/fb]"
        cat /proc/fb
    else
        echo "NOT_READABLE_OR_ABSENT: /proc/fb"
    fi

    echo
    echo "== display-related clock summary (read-only; indentation preserved) =="
    DISPLAY_CLK_SUMMARY="/sys/kernel/debug/clk/clk_summary"
    if [ -r "$DISPLAY_CLK_SUMMARY" ]; then
        while IFS= read -r line; do
            case "$line" in
                *pll_video*|*pll-video*|*tcon*|*de_clk*|*de@*|*disp*|*lcd*)
                    printf '%s\n' "$line"
                    ;;
            esac
        done < "$DISPLAY_CLK_SUMMARY"
    else
        echo "NOT_READABLE_OR_ABSENT: $DISPLAY_CLK_SUMMARY"
    fi
} > "$OUTDIR/display-runtime.txt"


# Capture read-only runtime evidence for the vendor ION/TEE path. In
# particular, some Allwinner kernels populate the secure ION heap through a
# vendor SMC even when the standard OP-TEE API probe fails. Never invoke an
# ioctl, SMC, debugfs control file, or any write operation from this collector.
{
    echo "== kernel identity =="
    uname -a 2>&1 || true
    echo
    echo "== kernel configuration (when exported) =="
    CONFIG_CAPTURED=0
    for config in /proc/config.gz "/boot/config-$(uname -r 2>/dev/null)" /boot/config; do
        [ -r "$config" ] || continue
        echo "-- $config --"
        case "$config" in
            *.gz)
                if command -v gzip >/dev/null 2>&1; then
                    gzip -dc "$config" 2>/dev/null | grep -E '^(CONFIG_(TEE|OPTEE|SUNXI_ION|ION|CMA|DMA_CMA|OF_RESERVED_MEM)=|# CONFIG_(TEE|OPTEE|SUNXI_ION|ION|CMA|DMA_CMA|OF_RESERVED_MEM) is not set)' || true
                    CONFIG_CAPTURED=1
                else
                    echo "gzip utility unavailable; config not decoded"
                fi
                ;;
            *)
                grep -E '^(CONFIG_(TEE|OPTEE|SUNXI_ION|ION|CMA|DMA_CMA|OF_RESERVED_MEM)=|# CONFIG_(TEE|OPTEE|SUNXI_ION|ION|CMA|DMA_CMA|OF_RESERVED_MEM) is not set)' "$config" || true
                CONFIG_CAPTURED=1
                ;;
        esac
    done
    [ "$CONFIG_CAPTURED" -eq 1 ] || echo "NOT_PRESENT: no readable kernel config export"
    echo
    echo "== ION device and runtime debugfs =="
    for path in /dev/ion /dev/tee0 /dev/teepriv0 /sys/class/misc/ion /sys/class/tee /sys/kernel/debug/ion /sys/kernel/debug/ion/heaps /sys/kernel/debug/ion/clients /sys/bus/platform/drivers/ion-sunxi; do
        if [ -e "$path" ]; then
            ls -ld "$path" 2>&1 || true
        else
            echo "NOT_PRESENT: $path"
        fi
    done
    for heap in sys_user cma secure; do
        path="/sys/kernel/debug/ion/heaps/$heap"
        if [ -r "$path" ]; then
            echo "-- $path --"
            cat "$path" 2>&1 || true
        else
            echo "NOT_READABLE_OR_ABSENT: $path"
        fi
    done
    echo
    echo "== loaded ION / TEE modules =="
    if [ -r /proc/modules ]; then
        grep -iE 'ion|tee|optee' /proc/modules || echo "NO_MATCHING_MODULES (drivers may be built-in)"
    else
        echo "NOT_PRESENT: /proc/modules"
    fi
    echo
    echo "== platform driver binding =="
    if [ -d /sys/bus/platform/drivers/ion-sunxi ]; then
        ls -la /sys/bus/platform/drivers/ion-sunxi 2>&1 || true
    else
        echo "NOT_PRESENT: /sys/bus/platform/drivers/ion-sunxi"
    fi
    echo
    echo "== ION / TEE / DRM / secure / CMA kernel log lines =="
    if command -v dmesg >/dev/null 2>&1; then
        dmesg 2>/dev/null | grep -iE 'Ion:|ion[-_ ]|drm_base|drm_size|tee_base|optee|secure|cma|reserved|BL31|ATF|trusted|api uid' || true
    else
        echo "NOT_PRESENT: dmesg utility"
    fi
} > "$OUTDIR/tee-ion-runtime.txt"

# Capture a focused, read-only post-boot UART0 snapshot. This is Linux runtime
# evidence only; it does not represent BL31->BL33 handoff state. Do not mount
# debugfs, open /dev/mem, touch UART/CCU registers, or change pinmux/clocks.
{
    echo "collector=rg34xx-uart0-runtime-readonly-v1"
    echo "captured_at=$(date 2>/dev/null || echo unknown)"
    echo "kernel=$(uname -a 2>&1 || echo unknown)"
    echo "evidence_scope=Linux post-boot runtime only; not BL33-entry state"
    echo "access=read-only procfs/sysfs and already-mounted debugfs text views"
    echo "no_devmem=1"
    echo "no_mmio_reads_or_writes=1"
    echo "no_uart_ccu_reset_or_pinmux_writes=1"
    echo "no_debugfs_mount=1"
    echo
    echo "== active Linux serial console arguments only =="
    if [ -r /proc/cmdline ]; then
        tr ' ' '\n' < /proc/cmdline | while IFS= read -r arg; do
            case "$arg" in
                console=*|earlycon=*|earlyprintk=*)
                    printf '%s\n' "$arg"
                    ;;
            esac
        done
    else
        echo "NOT_PRESENT: /proc/cmdline"
    fi

    echo
    echo "== serial driver runtime view =="
    if [ -r /proc/tty/driver/serial ]; then
        cat /proc/tty/driver/serial
    else
        echo "NOT_READABLE_OR_ABSENT: /proc/tty/driver/serial"
    fi

    echo
    echo "== ttyS device links (read-only sysfs) =="
    TTY_COUNT=0
    for node in /sys/class/tty/ttyS*; do
        [ -e "$node" ] || [ -L "$node" ] || continue
        TTY_COUNT=$((TTY_COUNT + 1))
        echo "-- $node --"
        if [ -L "$node/device" ] && command -v readlink >/dev/null 2>&1; then
            readlink -f "$node/device" 2>&1 || true
        fi
        if [ -r "$node/dev" ]; then
            printf 'dev='
            cat "$node/dev"
        fi
    done
    [ "$TTY_COUNT" -gt 0 ] || echo "NOT_PRESENT: no /sys/class/tty/ttyS* nodes"

    echo
    echo "== PH0/PH1 pinmux and pinconf (existing debugfs only) =="
    PINCTRL_COUNT=0
    for file in /sys/kernel/debug/pinctrl/*/pinmux-pins \
                /sys/kernel/debug/pinctrl/*/pinconf-pins; do
        [ -r "$file" ] || continue
        PINCTRL_COUNT=$((PINCTRL_COUNT + 1))
        echo "-- $file --"
        if ! grep -E '(^|[^[:alnum:]_])PH0([^[:alnum:]_]|$)|(^|[^[:alnum:]_])PH1([^[:alnum:]_]|$)' "$file"; then
            echo "NO_PH0_PH1_MATCH"
        fi
    done
    [ "$PINCTRL_COUNT" -gt 0 ] || echo "NOT_PRESENT_OR_READABLE: existing pinctrl debugfs views"

    echo
    echo "== UART0 / APB2 clock summary (existing debugfs only) =="
    CLOCK_SUMMARY="/sys/kernel/debug/clk/clk_summary"
    if [ -r "$CLOCK_SUMMARY" ]; then
        if ! grep -iE 'uart0|apb2' "$CLOCK_SUMMARY"; then
            echo "NO_UART0_APB2_CLOCK_MATCH"
        fi
    else
        echo "NOT_READABLE_OR_ABSENT: $CLOCK_SUMMARY (collector did not mount debugfs)"
    fi

    echo
    echo "== UART0-related kernel log lines (filtered; no full cmdline or serial IDs) =="
    if command -v dmesg >/dev/null 2>&1; then
        dmesg 2>/dev/null | grep -iE 'uart0|ttyS[0-9]|sunxi[-_ ]uart' || true
    else
        echo "NOT_PRESENT: dmesg utility"
    fi
} > "$OUTDIR/uart-runtime.txt"

# Capture a bounded kernel/build and cpufreq driver provenance snapshot.
# It reads only kernel metadata, sysfs links, config text and filtered symbol
# names. Kallsyms addresses are intentionally discarded; no vendor ioctl/SMC,
# PMIC, PLL, SID or sysfs control interface is invoked.
{
    echo "== kernel release and compiler identity =="
    uname -a 2>&1 || true
    for path in /proc/version /proc/sys/kernel/osrelease; do
        if [ -r "$path" ]; then
            echo "-- $path --"
            cat "$path"
        else
            echo "NOT_READABLE_OR_ABSENT: $path"
        fi
    done

    echo
    echo "== kernel build notes / build-id evidence =="
    if [ -r /sys/kernel/notes ]; then
        if command -v sha256sum >/dev/null 2>&1; then
            sha256sum /sys/kernel/notes 2>&1 || true
        else
            echo "NOT_AVAILABLE: sha256sum utility"
        fi
        if command -v od >/dev/null 2>&1; then
            echo "[kernel_notes_first_256_bytes_hex]"
            od -An -v -tx1 -N256 /sys/kernel/notes 2>&1 || true
        else
            echo "NOT_AVAILABLE: od utility; notes bytes not decoded"
        fi
    else
        echo "NOT_PRESENT: /sys/kernel/notes"
    fi
    for path in /sys/kernel/build_id /sys/kernel/notes/build-id; do
        if [ -r "$path" ]; then
            echo "-- $path --"
            cat "$path"
        else
            echo "NOT_PRESENT: $path"
        fi
    done

    echo
    echo "== relevant kernel configuration =="
    CONFIG_CAPTURED=0
    for config in /proc/config.gz "/boot/config-$(uname -r 2>/dev/null)" /boot/config; do
        [ -r "$config" ] || continue
        echo "-- $config --"
        case "$config" in
            *.gz)
                if command -v gzip >/dev/null 2>&1; then
                    gzip -dc "$config" 2>/dev/null | grep -E '^(CONFIG_(CPU_FREQ|CPUFREQ|PM_OPP|NVMEM|SUN50I|REGULATOR|BUILDID|KALLSYMS|IKCONFIG|ARM_PSCI|PSCI|MFD_AXP|REGULATOR_AXP|INPUT_AXP|BATTERY_AXP|POWER_SUPPLY_AXP|AXP)[A-Z0-9_]*=|# CONFIG_(CPU_FREQ|CPUFREQ|PM_OPP|NVMEM|SUN50I|REGULATOR|BUILDID|KALLSYMS|IKCONFIG|ARM_PSCI|PSCI|MFD_AXP|REGULATOR_AXP|INPUT_AXP|BATTERY_AXP|POWER_SUPPLY_AXP|AXP)[A-Z0-9_]* is not set)' || true
                    CONFIG_CAPTURED=1
                else
                    echo "NOT_AVAILABLE: gzip utility; config not decoded"
                fi
                ;;
            *)
                grep -E '^(CONFIG_(CPU_FREQ|CPUFREQ|PM_OPP|NVMEM|SUN50I|REGULATOR|BUILDID|KALLSYMS|IKCONFIG|ARM_PSCI|PSCI|MFD_AXP|REGULATOR_AXP|INPUT_AXP|BATTERY_AXP|POWER_SUPPLY_AXP|AXP)[A-Z0-9_]*=|# CONFIG_(CPU_FREQ|CPUFREQ|PM_OPP|NVMEM|SUN50I|REGULATOR|BUILDID|KALLSYMS|IKCONFIG|ARM_PSCI|PSCI|MFD_AXP|REGULATOR_AXP|INPUT_AXP|BATTERY_AXP|POWER_SUPPLY_AXP|AXP)[A-Z0-9_]* is not set)' "$config" || true
                CONFIG_CAPTURED=1
                ;;
        esac
    done
    [ "$CONFIG_CAPTURED" -eq 1 ] || echo "NOT_PRESENT: no readable kernel config export"

    echo
    echo "== cpufreq / OPP platform-driver sysfs binding =="
    DRIVER_PATH_COUNT=0
    for path in /sys/bus/platform/drivers/*cpufreq* \
                /sys/bus/platform/devices/*cpufreq* \
                /sys/devices/system/cpu/cpufreq/policy0 \
                /sys/devices/system/cpu/cpu0/cpufreq; do
        [ -e "$path" ] || [ -L "$path" ] || continue
        DRIVER_PATH_COUNT=$((DRIVER_PATH_COUNT + 1))
        echo "-- $path --"
        if [ -L "$path/driver" ] && command -v readlink >/dev/null 2>&1; then
            echo "[driver]"
            readlink -f "$path/driver" 2>&1 || true
        fi
        if [ -L "$path/device" ] && command -v readlink >/dev/null 2>&1; then
            echo "[device]"
            readlink -f "$path/device" 2>&1 || true
        fi
        if [ -L "$path/of_node" ] && command -v readlink >/dev/null 2>&1; then
            echo "[of_node]"
            readlink -f "$path/of_node" 2>&1 || true
        fi
        if [ -r "$path/uevent" ]; then
            echo "[uevent]"
            cat "$path/uevent" 2>&1 || true
        fi
        if [ -d "$path" ]; then
            ls -la "$path" 2>&1 || true
        fi
    done
    [ "$DRIVER_PATH_COUNT" -gt 0 ] || echo "NOT_PRESENT: no cpufreq-related platform/sysfs paths"

    echo
    echo "== loaded CPUFreq / OPP / NVMEM module names =="
    if [ -r /proc/modules ]; then
        awk '{print $1}' /proc/modules | grep -iE 'cpufreq|opp|nvmem|sun50i' || echo "NO_MATCHING_MODULES (drivers may be built-in)"
    else
        echo "NOT_PRESENT: /proc/modules"
    fi

    echo
    echo "== filtered CPUFreq / OPP kernel symbol names (addresses discarded) =="
    if [ -r /proc/kallsyms ]; then
        awk '$3 ~ /(sun50i.*cpufreq|cpufreq.*nvmem|dev_pm_opp_set_prop_name|dev_pm_opp_set_supported_hw|opp_parse)/ { print $3 }' /proc/kallsyms | sort -u
    else
        echo "NOT_PRESENT: /proc/kallsyms"
    fi


    echo
    echo "== DMA / IOMMU / CPUCFG build configuration (read-only) =="
    echo "These are post-boot Linux build flags, not a BL31-entry or silicon ownership trace."
    CONFIG_DMA_IOMMU_COUNT=0
    for config in /proc/config.gz "/boot/config-$(uname -r 2>/dev/null)" /boot/config; do
        [ -r "$config" ] || continue
        echo "-- $config --"
        case "$config" in
            *.gz)
                if command -v gzip >/dev/null 2>&1; then
                    gzip -dc "$config" 2>/dev/null | grep -E '^(CONFIG_(ARCH_SUN50IW9|ARCH_SUN50IW9P1|DMA_ENGINE|DMA_VIRTUAL_CHANNELS|DMA_OF|DMA_SUNXI|DMA_SUNXI_SUPPORT_4G|SUNXI_SMC|IOMMU_API|IOMMU_SUPPORT|OF_IOMMU|IOMMU_DMA|SUNXI_IOMMU|ARM_PSCI_FW|OPTEE|TEE|CMA|DMA_CMA)=|# CONFIG_(ARCH_SUN50IW9|ARCH_SUN50IW9P1|DMA_ENGINE|DMA_VIRTUAL_CHANNELS|DMA_OF|DMA_SUNXI|DMA_SUNXI_SUPPORT_4G|SUNXI_SMC|IOMMU_API|IOMMU_SUPPORT|OF_IOMMU|IOMMU_DMA|SUNXI_IOMMU|ARM_PSCI_FW|OPTEE|TEE|CMA|DMA_CMA) is not set)' || true
                    CONFIG_DMA_IOMMU_COUNT=$((CONFIG_DMA_IOMMU_COUNT + 1))
                else
                    echo "NOT_AVAILABLE: gzip utility; config not decoded"
                fi
                ;;
            *)
                grep -E '^(CONFIG_(ARCH_SUN50IW9|ARCH_SUN50IW9P1|DMA_ENGINE|DMA_VIRTUAL_CHANNELS|DMA_OF|DMA_SUNXI|DMA_SUNXI_SUPPORT_4G|SUNXI_SMC|IOMMU_API|IOMMU_SUPPORT|OF_IOMMU|IOMMU_DMA|SUNXI_IOMMU|ARM_PSCI_FW|OPTEE|TEE|CMA|DMA_CMA)=|# CONFIG_(ARCH_SUN50IW9|ARCH_SUN50IW9P1|DMA_ENGINE|DMA_VIRTUAL_CHANNELS|DMA_OF|DMA_SUNXI|DMA_SUNXI_SUPPORT_4G|SUNXI_SMC|IOMMU_API|IOMMU_SUPPORT|OF_IOMMU|IOMMU_DMA|SUNXI_IOMMU|ARM_PSCI_FW|OPTEE|TEE|CMA|DMA_CMA) is not set)' "$config" || true
                CONFIG_DMA_IOMMU_COUNT=$((CONFIG_DMA_IOMMU_COUNT + 1))
                ;;
        esac
    done
    [ "$CONFIG_DMA_IOMMU_COUNT" -gt 0 ] || echo "NOT_PRESENT: no readable kernel config export"

    echo
    echo "== DMA / IOMMU / CPUCFG platform-device and driver bindings (sysfs metadata only) =="
    echo "No register window is mapped or read. A missing driver link is not proof that hardware is inactive."
    DMA_IOMMU_PATH_COUNT=0
    for path in /sys/bus/platform/devices/*dma* \
                /sys/bus/platform/devices/*iommu* \
                /sys/bus/platform/devices/*cpucfg* \
                /sys/bus/platform/devices/*cpuscfg* \
                /sys/bus/platform/drivers/*dma* \
                /sys/bus/platform/drivers/*iommu* \
                /sys/bus/platform/drivers/*cpucfg* \
                /sys/bus/platform/drivers/*cpuscfg*; do
        [ -e "$path" ] || [ -L "$path" ] || continue
        DMA_IOMMU_PATH_COUNT=$((DMA_IOMMU_PATH_COUNT + 1))
        echo "-- $path --"
        if [ -r "$path/uevent" ]; then
            echo "[uevent]"
            cat "$path/uevent" 2>&1 || true
        fi
        for link in driver of_node device device/driver; do
            if [ -e "$path/$link" ] || [ -L "$path/$link" ]; then
                echo "[$link]"
                if command -v readlink >/dev/null 2>&1; then
                    readlink -f "$path/$link" 2>&1 || true
                else
                    ls -ld "$path/$link" 2>&1 || true
                fi
            fi
        done
        if [ -d "$path" ]; then
            ls -la "$path" 2>&1 || true
        fi
    done
    [ "$DMA_IOMMU_PATH_COUNT" -gt 0 ] || echo "NOT_PRESENT: no matching DMA/IOMMU/CPUCFG platform sysfs paths"

    echo
    echo "== loaded DMA / IOMMU / PSCI module names (read-only) =="
    if [ -r /proc/modules ]; then
        awk '$1 ~ /(dma|iommu|psci|sunxi)/ { print $1, $2, $3 }' /proc/modules || true
    else
        echo "NOT_PRESENT: /proc/modules"
    fi
    for path in /sys/module/*dma* /sys/module/*iommu* /sys/module/*psci*; do
        [ -e "$path" ] || [ -L "$path" ] || continue
        echo "BUILTIN_OR_LOADED_MODULE_PATH: $path"
    done
    echo "NOTE: drivers compiled into the kernel may not appear in /proc/modules."

    echo
    echo "== DMA / IOMMU / CPUCFG / PSCI existing kernel log lines (read-only) =="
    if command -v dmesg >/dev/null 2>&1; then
        dmesg 2>/dev/null | grep -iE 'dma|iommu|cpucfg|cpuscfg|psci|cpu[1-3].*(start|boot|online)' || true
    else
        echo "NOT_PRESENT: dmesg utility"
    fi
    echo "safety=no_mmio_no_devmem_no_smc_no_psci_call_no_register_write"

    echo
    echo "== PMIC / AXP kernel symbol names (addresses discarded; no symbol execution) =="
    if [ -r /proc/kallsyms ]; then
        awk '$3 ~ /(axp|pm_power_off|pm_power_off_prepare|sys_off|power_off|poweroff|shutdown)/ { print $3 }' /proc/kallsyms | sort -u
    else
        echo "NOT_PRESENT: /proc/kallsyms"
    fi

    echo
    echo "== PMIC driver sysfs binding and child devices (metadata only) =="
    for path in /sys/bus/i2c/drivers/axp20x-i2c                 /sys/bus/i2c/drivers/axp20x                 /sys/bus/platform/drivers/axp*                 /sys/bus/i2c/devices/5-0034; do
        [ -e "$path" ] || [ -L "$path" ] || continue
        echo "-- $path --"
        if [ -d "$path" ]; then
            ls -la "$path" 2>&1 || true
        fi
        if [ -r "$path/uevent" ]; then
            echo "[uevent]"
            cat "$path/uevent" 2>&1 || true
        fi
        if [ -L "$path/driver" ] && command -v readlink >/dev/null 2>&1; then
            echo "[driver]"
            readlink -f "$path/driver" 2>&1 || true
        fi
    done
} > "$OUTDIR/kernel-driver-provenance.txt"

# Capture read-only CPU performance and power telemetry. These are Linux
# sysfs/debugfs readbacks only: this block never changes cpufreq policy,
# regulator voltage, clocks, thermal trips, or NVMEM contents.
{
    echo "== generic SoC identity (read-only sysfs attributes; no serial/chipid) =="
    SOC_NODE_COUNT=0
    for node in /sys/devices/soc0 /sys/bus/soc/devices/soc0; do
        [ -d "$node" ] || continue
        SOC_NODE_COUNT=$((SOC_NODE_COUNT + 1))
        echo "-- $node --"
        SOC_ATTR_COUNT=0
        for attr in machine family soc_id revision; do
            if [ -r "$node/$attr" ]; then
                SOC_ATTR_COUNT=$((SOC_ATTR_COUNT + 1))
                echo "[$attr]"
                cat "$node/$attr"
            fi
        done
        [ "$SOC_ATTR_COUNT" -gt 0 ] || echo "NO_READABLE_GENERIC_SOC_ID_ATTRIBUTES"
    done
    [ "$SOC_NODE_COUNT" -gt 0 ] || echo "NOT_PRESENT: no generic /sys/devices/soc0 node exported"
    echo "NOTE: /sys/class/sunxi_info/sys_info and /dev/sunxi_soc_info are intentionally not read; the pinned sun50iw9 vendor sunxi_get_soc_ver() path may toggle CE clock/reset and the sys_info output includes serial/chipid."

    echo "== CPU topology and online set =="
    for path in /sys/devices/system/cpu/online /sys/devices/system/cpu/possible /sys/devices/system/cpu/present; do
        if [ -r "$path" ]; then
            echo "-- $path --"
            cat "$path"
        else
            echo "NOT_READABLE_OR_ABSENT: $path"
        fi
    done

    echo
    echo "== per-CPU cpufreq policies =="
    CPUFREQ_COUNT=0
    for node in /sys/devices/system/cpu/cpu[0-9]*/cpufreq /sys/devices/system/cpu/cpufreq/policy[0-9]*; do
        [ -d "$node" ] || continue
        CPUFREQ_COUNT=$((CPUFREQ_COUNT + 1))
        echo "-- $node --"
        ATTR_COUNT=0
        for attr in affected_cpus related_cpus scaling_driver scaling_governor \
                    scaling_available_governors scaling_available_frequencies \
                    scaling_min_freq scaling_max_freq scaling_cur_freq \
                    cpuinfo_min_freq cpuinfo_max_freq cpuinfo_cur_freq \
                    cpuinfo_transition_latency bios_limit; do
            if [ -r "$node/$attr" ]; then
                ATTR_COUNT=$((ATTR_COUNT + 1))
                echo "[$attr]"
                cat "$node/$attr"
            fi
        done
        [ "$ATTR_COUNT" -gt 0 ] || echo "NO_READABLE_CPUFREQ_ATTRIBUTES"
    done
    [ "$CPUFREQ_COUNT" -gt 0 ] || echo "NOT_PRESENT: no cpufreq policy directories exported"

    echo
    echo "== thermal zones and trip metadata =="
    THERMAL_COUNT=0
    for node in /sys/class/thermal/thermal_zone[0-9]*; do
        [ -d "$node" ] || continue
        THERMAL_COUNT=$((THERMAL_COUNT + 1))
        echo "-- $node --"
        ATTR_COUNT=0
        for attr in type temp mode policy; do
            if [ -r "$node/$attr" ]; then
                ATTR_COUNT=$((ATTR_COUNT + 1))
                echo "[$attr]"
                cat "$node/$attr"
            fi
        done
        TRIP_COUNT=0
        for attr in "$node"/trip_point_*_temp "$node"/trip_point_*_type; do
            [ -r "$attr" ] || continue
            TRIP_COUNT=$((TRIP_COUNT + 1))
            echo "[$(basename "$attr")]"
            cat "$attr"
        done
        [ "$ATTR_COUNT" -gt 0 ] || echo "NO_READABLE_THERMAL_ZONE_ATTRIBUTES"
        [ "$TRIP_COUNT" -gt 0 ] || echo "NO_READABLE_THERMAL_TRIP_ATTRIBUTES"
    done
    [ "$THERMAL_COUNT" -gt 0 ] || echo "NOT_PRESENT: no thermal_zone directories exported"

    echo
    echo "== regulator readback =="
    REGULATOR_COUNT=0
    for node in /sys/class/regulator/regulator[0-9]* /sys/class/regulator/regulator.[0-9]*; do
        [ -d "$node" ] || continue
        REGULATOR_COUNT=$((REGULATOR_COUNT + 1))
        echo "-- $node --"
        ATTR_COUNT=0
        for attr in name regulator_name state status type \
                    microvolts voltage min_microvolts max_microvolts \
                    num_users requested_microamps; do
            if [ -r "$node/$attr" ]; then
                ATTR_COUNT=$((ATTR_COUNT + 1))
                echo "[$attr]"
                cat "$node/$attr"
            fi
        done
        [ "$ATTR_COUNT" -gt 0 ] || echo "NO_READABLE_REGULATOR_ATTRIBUTES"
        if [ -e "$node/of_node" ] && command -v readlink >/dev/null 2>&1; then
            echo "[of_node]"
            readlink -f "$node/of_node" 2>/dev/null || true
        fi
    done
    [ "$REGULATOR_COUNT" -gt 0 ] || echo "NOT_PRESENT: no regulator class directories exported"

    echo
    echo "== regulator and clock debugfs summaries =="
    for path in /sys/kernel/debug/regulator/regulator_summary \
                /sys/kernel/debug/clk/clk_summary; do
        if [ -r "$path" ]; then
            echo "-- $path --"
            cat "$path"
        else
            echo "NOT_READABLE_OR_ABSENT: $path"
        fi
    done

    # Focused CPUX clock excerpt from the same read-only Linux clk_summary.
    # Keep leading whitespace so the parent/child clock-tree indentation survives.
    CPU_CLK_SUMMARY="/sys/kernel/debug/clk/clk_summary"
    if [ -r "$CPU_CLK_SUMMARY" ]; then
        echo
        echo "== CPUX-related clock entries (read-only; indentation preserved) =="
        while IFS= read -r line; do
            case "$line" in
                *pll_cpu*|*pll_periph0*|*cpux*|*cpu*)
                    printf '%s\n' "$line"
                    ;;
            esac
        done < "$CPU_CLK_SUMMARY"
    else
        echo "NOT_READABLE_OR_ABSENT: CPUX clk_summary focus"
    fi

    # Read cpufreq sysfs and clock-summary values close together so users can
    # distinguish governor transitions from a persistent clock-provider mismatch.
    # This block is read-only and intentionally avoids changing governor/limits.
    echo
    echo "== synchronized cpufreq / CPUX clock samples (read-only) =="
    CPUFREQ_POLICY="/sys/devices/system/cpu/cpufreq/policy0"
    CPUFREQ_CPU0="/sys/devices/system/cpu/cpu0/cpufreq"
    SAMPLE=1
    while [ "$SAMPLE" -le 6 ]; do
        echo "-- sample $SAMPLE --"
        if [ -r /proc/uptime ]; then
            echo "[uptime_before]"
            cat /proc/uptime
        else
            echo "NOT_READABLE: /proc/uptime"
        fi
        for node in "$CPUFREQ_POLICY" "$CPUFREQ_CPU0"; do
            [ -d "$node" ] || continue
            echo "-- $node --"
            for attr in scaling_cur_freq cpuinfo_cur_freq; do
                if [ -r "$node/$attr" ]; then
                    echo "[$attr]"
                    cat "$node/$attr"
                else
                    echo "NOT_READABLE_OR_ABSENT: $node/$attr"
                fi
            done
        done
        if [ -r "$CPU_CLK_SUMMARY" ]; then
            echo "[clock_summary_cpu_tree]"
            while IFS= read -r line; do
                case "$line" in
                    *pll_cpu*|*pll_periph0*|*cpux*|*cpu*|*axi*)
                        printf '%s\n' "$line"
                        ;;
                esac
            done < "$CPU_CLK_SUMMARY"
        else
            echo "NOT_READABLE_OR_ABSENT: $CPU_CLK_SUMMARY"
        fi
        if [ -r /proc/uptime ]; then
            echo "[uptime_after]"
            cat /proc/uptime
        fi
        SAMPLE=$((SAMPLE + 1))
        [ "$SAMPLE" -le 6 ] && sleep 0.2
    done

    # Distinguish the policy directory from the per-CPU cpufreq path. On
    # standard cpufreq sysfs they resolve to the same policy object.
    echo
    echo "== cpufreq sysfs path identity and transition counters (read-only) =="
    for node in "$CPUFREQ_POLICY" "$CPUFREQ_CPU0"; do
        [ -d "$node" ] || continue
        echo "-- $node --"
        if command -v readlink >/dev/null 2>&1; then
            echo "[resolved_path]"
            readlink -f "$node" 2>/dev/null || echo "UNRESOLVED"
        else
            echo "NOT_AVAILABLE: readlink"
        fi
        if command -v ls >/dev/null 2>&1; then
            echo "[directory_link]"
            ls -ld "$node" 2>/dev/null || true
        fi
        for attr in stats/time_in_state stats/total_trans stats/trans_table; do
            if [ -r "$node/$attr" ]; then
                echo "[$attr]"
                cat "$node/$attr"
            else
                echo "NOT_READABLE_OR_ABSENT: $node/$attr"
            fi
        done
    done

    echo
    echo "== thermal cooling devices and zone bindings (read-only) =="
    COOLING_COUNT=0
    for node in /sys/class/thermal/cooling_device[0-9]*; do
        [ -d "$node" ] || continue
        COOLING_COUNT=$((COOLING_COUNT + 1))
        echo "-- $node --"
        for attr in type cur_state max_state stats/time_in_state stats/total_trans; do
            if [ -r "$node/$attr" ]; then
                echo "[$attr]"
                cat "$node/$attr"
            else
                echo "NOT_READABLE_OR_ABSENT: $node/$attr"
            fi
        done
        if command -v readlink >/dev/null 2>&1; then
            echo "[resolved_path]"
            readlink -f "$node" 2>/dev/null || true
        fi
    done
    [ "$COOLING_COUNT" -gt 0 ] || echo "NOT_PRESENT: no thermal cooling devices exported"

    for zone in /sys/class/thermal/thermal_zone[0-9]*; do
        [ -d "$zone" ] || continue
        BINDING_COUNT=0
        for binding in "$zone"/cdev[0-9]*; do
            [ -e "$binding" ] || continue
            BINDING_COUNT=$((BINDING_COUNT + 1))
            echo "[$zone/$(basename "$binding")]"
            if command -v readlink >/dev/null 2>&1; then
                readlink -f "$binding" 2>/dev/null || true
            else
                ls -ld "$binding" 2>/dev/null || true
            fi
        done
        [ "$BINDING_COUNT" -gt 0 ] || echo "NO_COOLING_DEVICE_BINDINGS: $zone"
    done

    # In this 4.9 cpufreq core, cpuinfo_cur_freq invokes the driver getter and
    # reconciles policy->cur when the hardware-reported rate differs from the
    # cached scaling_cur_freq value. Capture both sides of that getter.
    echo
    echo "== cpufreq getter reconciliation samples (read-only) =="
    CPUFREQ_SAMPLE_NODE="$CPUFREQ_POLICY"
    [ -d "$CPUFREQ_SAMPLE_NODE" ] || CPUFREQ_SAMPLE_NODE="$CPUFREQ_CPU0"
    CPU_DCDC1_PATH=""
    for node in /sys/class/regulator/regulator[0-9]* /sys/class/regulator/regulator.[0-9]*; do
        [ -r "$node/name" ] || continue
        if [ "$(cat "$node/name")" = "axp2202-dcdc1" ]; then
            CPU_DCDC1_PATH="$node"
            break
        fi
    done
    SAMPLE=1
    while [ "$SAMPLE" -le 8 ] && [ -d "$CPUFREQ_SAMPLE_NODE" ]; do
        echo "-- sample $SAMPLE --"
        if [ -r /proc/uptime ]; then
            echo "[uptime_before]"
            cat /proc/uptime
        fi
        if [ -r "$CPUFREQ_SAMPLE_NODE/scaling_cur_freq" ]; then
            echo "[scaling_cur_freq_before_getter]"
            cat "$CPUFREQ_SAMPLE_NODE/scaling_cur_freq"
        else
            echo "NOT_READABLE_OR_ABSENT: scaling_cur_freq"
        fi
        if [ -r "$CPUFREQ_SAMPLE_NODE/cpuinfo_cur_freq" ]; then
            echo "[cpuinfo_cur_freq_getter]"
            cat "$CPUFREQ_SAMPLE_NODE/cpuinfo_cur_freq"
        else
            echo "NOT_READABLE_OR_ABSENT: cpuinfo_cur_freq"
        fi
        if [ -r "$CPUFREQ_SAMPLE_NODE/scaling_cur_freq" ]; then
            echo "[scaling_cur_freq_after_getter]"
            cat "$CPUFREQ_SAMPLE_NODE/scaling_cur_freq"
        fi
        if [ -r "$CPUFREQ_SAMPLE_NODE/cpuinfo_cur_freq" ]; then
            echo "[cpuinfo_cur_freq_second_getter]"
            cat "$CPUFREQ_SAMPLE_NODE/cpuinfo_cur_freq"
        fi
        if [ -r "$CPUFREQ_SAMPLE_NODE/scaling_cur_freq" ]; then
            echo "[scaling_cur_freq_after_second_getter]"
            cat "$CPUFREQ_SAMPLE_NODE/scaling_cur_freq"
        fi
        if [ -r "$CPU_CLK_SUMMARY" ]; then
            echo "[clock_summary_cpu_tree]"
            while IFS= read -r line; do
                case "$line" in
                    *pll_cpu*|*pll_periph0*|*cpux*|*cpu*|*axi*)
                        printf '%s\n' "$line"
                        ;;
                esac
            done < "$CPU_CLK_SUMMARY"
        fi
        if [ -n "$CPU_DCDC1_PATH" ] && [ -r "$CPU_DCDC1_PATH/microvolts" ]; then
            echo "[cpu_dcdc1_microvolts]"
            cat "$CPU_DCDC1_PATH/microvolts"
        else
            echo "NOT_READABLE_OR_ABSENT: AXP2202 DCDC1 microvolts"
        fi
        if [ -r /proc/uptime ]; then
            echo "[uptime_after]"
            cat /proc/uptime
        fi
        SAMPLE=$((SAMPLE + 1))
        [ "$SAMPLE" -le 8 ] && sleep 0.15
    done

    echo
    echo "== NVMEM metadata and narrowly scoped SID cell readback =="
    echo "Only the two device-tree-declared SID cells are read; the complete NVMEM range is never dumped."
    NVMEM_COUNT=0
    SID_PROVIDER_MATCHED=0
    SID_NVMEM_PATH=""
    for node in /sys/bus/nvmem/devices/*; do
        [ -d "$node" ] || continue
        NVMEM_COUNT=$((NVMEM_COUNT + 1))
        echo "-- $node --"
        ATTR_COUNT=0
        for attr in name size; do
            if [ -r "$node/$attr" ]; then
                ATTR_COUNT=$((ATTR_COUNT + 1))
                echo "[$attr]"
                cat "$node/$attr"
            fi
        done
        [ "$ATTR_COUNT" -gt 0 ] || echo "NO_READABLE_NVMEM_METADATA"
        if [ -e "$node/of_node" ] && command -v readlink >/dev/null 2>&1; then
            SID_OF_NODE="$(readlink -f "$node/of_node" 2>/dev/null || true)"
            echo "[of_node]"
            echo "$SID_OF_NODE"
            case "${SID_OF_NODE##*/}" in
                sunxi-sid-ng@03006000)
                    SID_PROVIDER_MATCHED=1
                    SID_NVMEM_PATH="$node/nvmem"
                    ;;
            esac
        fi
    done
    [ "$NVMEM_COUNT" -gt 0 ] || echo "NOT_PRESENT: no NVMEM device metadata directories exported"

    echo
    echo "== exact sun50iw9p1 SID cells (read-only, bounded) =="
    if [ "$SID_PROVIDER_MATCHED" -eq 0 ]; then
        echo "NOT_PRESENT: no NVMEM provider matched sunxi-sid-ng@03006000"
    elif [ ! -r "$SID_NVMEM_PATH" ]; then
        echo "NOT_READABLE: matched SID provider has no readable nvmem binary attribute"
    elif ! command -v od >/dev/null 2>&1; then
        echo "NOT_AVAILABLE: od utility missing; SID cell bytes were not read"
    else
        echo "provider=$SID_NVMEM_PATH"
        echo "speed-bin: provider offset 0x00, length 2 (DTS speed@00)"
        SID_SPEED_HEX="$(dd if="$SID_NVMEM_PATH" bs=1 skip=0 count=2 2>/dev/null | od -An -v -tx1 | tr -d ' \n')"
        if [ -n "$SID_SPEED_HEX" ]; then
            echo "speed_bin_raw_le_bytes=$SID_SPEED_HEX"
        else
            echo "NOT_READABLE_OR_EMPTY: speed-bin cell"
        fi
        echo "thermal-calibration: provider offset 0x14, length 8 (DTS calib@14)"
        SID_CALIB_HEX="$(dd if="$SID_NVMEM_PATH" bs=1 skip=20 count=8 2>/dev/null | od -An -v -tx1 | tr -d ' \n')"
        if [ -n "$SID_CALIB_HEX" ]; then
            echo "thermal_calibration_raw_bytes=$SID_CALIB_HEX"
        else
            echo "NOT_READABLE_OR_EMPTY: thermal calibration cell"
        fi
    fi

    echo
    echo "== CPU / regulator / thermal / clock kernel log lines =="
    if command -v dmesg >/dev/null 2>&1; then
        dmesg 2>/dev/null | grep -iE 'cpu|cpufreq|opp|axp2202|dcdc|regulator|thermal|temperature|avcc|sid|efuse|nvmem|cpu.?pll|cpu.?clk' || true
    else
        echo "NOT_PRESENT: dmesg utility"
    fi
} > "$OUTDIR/cpu-power-runtime.txt"

# Capture physical CMA/memblock layout when the running kernel exposes it via
# debugfs. These are reads only; do not touch the CMA alloc/free control files.
{
    echo "== CMA debugfs =="
    if [ -d /sys/kernel/debug/cma ]; then
        for node in /sys/kernel/debug/cma/*; do
            [ -d "$node" ] || continue
            echo "-- $node --"
            for attr in base_pfn count order_per_bit used; do
                if [ -r "$node/$attr" ]; then
                    echo "[$attr]"
                    cat "$node/$attr"
                fi
            done
            for range in "$node"/ranges/*; do
                [ -d "$range" ] || continue
                echo "-- $range --"
                for attr in base_pfn count; do
                    if [ -r "$range/$attr" ]; then
                        echo "[$attr]"
                        cat "$range/$attr"
                    fi
                done
            done
        done
    else
        echo "NOT_PRESENT: /sys/kernel/debug/cma"
    fi
    echo
    echo "== memblock debugfs =="
    if [ -d /sys/kernel/debug/memblock ]; then
        for name in memory reserved; do
            file="/sys/kernel/debug/memblock/$name"
            if [ -r "$file" ]; then
                echo "[$name]"
                cat "$file"
            else
                echo "NOT_PRESENT: $file"
            fi
        done
    else
        echo "NOT_PRESENT: /sys/kernel/debug/memblock"
    fi
} > "$OUTDIR/debugfs-memory-reservations.txt"

# Read-only source offsets used by the BaseOS H700 firmware investigation:
# Boot0 copies at LBA 16 and 512; TOC1 at LBA 32800.
# Capture 128 KiB for each Boot0 copy: some H700 cards declare 0x10000 bytes,
# while others declare 0x20000. The inspector crops to the header-declared
# size before validating the checksum, so the extra tail is harmless.
read_exact() {
    label="$1"
    lba="$2"
    sectors="$3"
    output="$4"
    expected=$((sectors * 512))
    dd if="$DISK" of="$OUTDIR/$output" bs=512 skip="$lba" count="$sectors" 2>"$OUTDIR/$label-dd.txt"
    actual="$(wc -c < "$OUTDIR/$output" | tr -d ' ')"
    [ "$actual" -eq "$expected" ] || {
        echo "error: short read for $label: got $actual bytes, expected $expected" >&2
        exit 1
    }
}

read_exact "boot0-primary" 16 256 "boot0-primary.bin"
read_exact "boot0-secondary" 512 256 "boot0-secondary.bin"
read_exact "toc1-package" 32800 2560 "toc1-package.bin"

# Find the environment partition by its exact GPT PARTNAME, not by a
# hard-coded partition number. Older userspaces may omit /dev/disk/by-partlabel.
ENV_PART=""
ENV_SOURCE=""
ENV_MATCHES=0
ENV_PART_SIZE=0
for node in /sys/class/block/"$BASE"p*; do
    [ -r "$node/uevent" ] || continue
    if grep -qx 'PARTNAME=env' "$node/uevent"; then
        ENV_MATCHES=$((ENV_MATCHES + 1))
        ENV_DEVNAME="$(sed -n 's/^DEVNAME=//p' "$node/uevent")"
        ENV_PART_SIZE="$(cat "$node/size" 2>/dev/null || echo 0)"
        case "$ENV_DEVNAME" in
            "$BASE"p[0-9]*) ;;
            *)
                echo "error: env PARTNAME resolved to an unexpected device: $ENV_DEVNAME" >&2
                exit 1
                ;;
        esac
        ENV_PART="/dev/$ENV_DEVNAME"
        ENV_SOURCE="sysfs PARTNAME=env"
    fi
done

[ "$ENV_MATCHES" -le 1 ] || {
    echo "error: multiple partitions advertise PARTNAME=env" >&2
    exit 1
}

# Compatibility fallback for systems exposing the by-partlabel symlink but
# not partition uevent metadata. The link name is semantic; no pN is assumed.
if [ "$ENV_MATCHES" -eq 0 ] && [ -b /dev/disk/by-partlabel/env ]; then
    ENV_PART="/dev/disk/by-partlabel/env"
    ENV_SOURCE="by-partlabel/env"
    if command -v blockdev >/dev/null 2>&1; then
        ENV_PART_SIZE="$(blockdev --getsz "$ENV_PART" 2>/dev/null || echo 0)"
    fi
fi

if [ -n "$ENV_PART" ]; then
    [ -b "$ENV_PART" ] || {
        echo "error: discovered env partition is not a block device: $ENV_PART" >&2
        exit 1
    }
    case "$ENV_PART_SIZE" in
        ''|*[!0-9]*)
            echo "error: invalid env partition size: $ENV_PART_SIZE" >&2
            exit 1
            ;;
    esac
    [ "$ENV_PART_SIZE" -ge 128 ] || {
        echo "error: env partition is smaller than 64 KiB or its size is unknown" >&2
        exit 1
    }
    # Capture the complete environment partition. H700 firmware commonly
    # builds env images at 16 MiB; a 64 KiB prefix is not enough to validate
    # the CRC or establish the exact environment image size.
    ENV_MAX_SECTORS=131072
    [ "$ENV_PART_SIZE" -le "$ENV_MAX_SECTORS" ] || {
        echo "error: env partition is larger than the 64 MiB safety limit: $ENV_PART_SIZE sectors" >&2
        exit 1
    }
    ENV_BYTES=$((ENV_PART_SIZE * 512))
    dd if="$ENV_PART" of="$OUTDIR/env-partition.bin" bs=512 count="$ENV_PART_SIZE" 2>"$OUTDIR/env-dd.txt"
    actual="$(wc -c < "$OUTDIR/env-partition.bin" | tr -d ' ')"
    [ "$actual" -eq "$ENV_BYTES" ] || {
        echo "error: short read from $ENV_PART: got $actual bytes, expected $ENV_BYTES" >&2
        exit 1
    }
    echo "env_partition_capture=complete source=$ENV_SOURCE device=${ENV_PART##*/} bytes=$ENV_BYTES sectors=$ENV_PART_SIZE" >> "$OUTDIR/summary.txt"
else
    echo "env_partition_capture=skipped_no_PARTNAME_env" >> "$OUTDIR/summary.txt"
fi

{
    echo "== SHA-256 of raw boot-chain captures =="
    sha256sum "$OUTDIR"/boot0-primary.bin "$OUTDIR"/boot0-secondary.bin "$OUTDIR"/toc1-package.bin
    if [ -f "$OUTDIR/env-partition.bin" ]; then
        sha256sum "$OUTDIR/env-partition.bin"
    fi
    if [ -f "$OUTDIR/live-fdt.dtb" ]; then
        sha256sum "$OUTDIR/live-fdt.dtb"
    fi
    echo
    echo "== Boot0 copy comparison =="
    if command -v cmp >/dev/null 2>&1; then
        if cmp -s "$OUTDIR/boot0-primary.bin" "$OUTDIR/boot0-secondary.bin"; then
            echo "identical"
        else
            echo "different (may include documented training/header mutations)"
        fi
    else
        echo "cmp utility unavailable"
    fi
} > "$OUTDIR/raw-sha256.txt"

echo "Read-only inventory completed."
echo "Output: $OUTDIR"
echo "No write was issued to $DISK."
