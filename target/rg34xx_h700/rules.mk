LOCAL_DIR := $(GET_LOCAL_DIR)
PLATFORM := h700

# Satisfy LK kernel/main.c's unconditional target lifecycle calls without
# importing the MediaTek generic target/init.c and its MTK-only services.
OBJS += $(LOCAL_DIR)/init.o

# Opt-in source path for the first-entry proof. This does not open the
# memory-layout gate and is never enabled by default.
ifeq ($(H700_MINIMAL_BOOT),yes)
DEFINES += H700_MINIMAL_BOOT
endif

# P0 is a one-off diagnostic mode, never a default production behavior.
# It requires the minimal path, observable UART heartbeats and caller-supplied
# finite bounds. No timeout/clock value is inferred from a host build.
ifeq ($(H700_WDT_P0_ENABLE),yes)
ifneq ($(H700_MINIMAL_BOOT),yes)
$(error H700_WDT_P0_ENABLE requires H700_MINIMAL_BOOT=yes)
endif
H700_WDT_P0_FEED_COUNT_VALID := $(shell case '$(strip $(H700_WDT_P0_FEED_COUNT))' in 1|2|3|4|5|6|7|8) echo yes;; *) echo no;; esac)
ifneq ($(H700_WDT_P0_FEED_COUNT_VALID),yes)
$(error H700_WDT_P0_FEED_COUNT must be an integer from 1 to 8)
endif
H700_WDT_P0_DELAY_VALID := $(shell case '$(strip $(H700_WDT_P0_DELAY_ITERATIONS))' in [1-9]|[1-9][0-9]|[1-9][0-9][0-9]|[1-9][0-9][0-9][0-9]|[1-9][0-9][0-9][0-9][0-9]|[1-9][0-9][0-9][0-9][0-9][0-9]|[1-9][0-9][0-9][0-9][0-9][0-9][0-9]|[1-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]|[1-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9][0-9]) echo yes;; *) echo no;; esac)
ifneq ($(H700_WDT_P0_DELAY_VALID),yes)
$(error H700_WDT_P0_DELAY_ITERATIONS must be an integer from 1 to 999999999)
endif
endif

# This is an intentional hard stop, not a default memory map. A separate
# board-level review must approve the exact range before a real LK build.
ifneq ($(strip $(H700_MEMORY_LAYOUT_APPROVED)),yes)
$(error H700_MEMORY_LAYOUT_APPROVED must be set to yes after the RG34XX memory layout is approved)
endif

ifeq ($(strip $(H700_MEMBASE)),)
$(error H700_MEMBASE is required after H700 memory-layout approval)
endif
ifeq ($(strip $(H700_MEMSIZE)),)
$(error H700_MEMSIZE is required after H700 memory-layout approval)
endif

H700_MEMBASE_HEX_VALID := $(shell printf '%s\n' '$(strip $(H700_MEMBASE))' | grep -Eq '^0[xX][0-9a-fA-F]+$$' && echo yes)
ifneq ($(H700_MEMBASE_HEX_VALID),yes)
$(error H700_MEMBASE must be a hexadecimal 0x... address)
endif

H700_MEMSIZE_HEX_VALID := $(shell printf '%s\n' '$(strip $(H700_MEMSIZE))' | grep -Eq '^0[xX][0-9a-fA-F]+$$' && echo yes)
ifneq ($(H700_MEMSIZE_HEX_VALID),yes)
$(error H700_MEMSIZE must be a hexadecimal 0x... byte count)
endif

H700_MEMBASE_NONZERO := $(shell printf '%s' '$(strip $(H700_MEMBASE))' | sed -E 's/^0[xX]//; s/^0+//' | grep -q '[1-9a-fA-F]' && echo yes)
ifneq ($(H700_MEMBASE_NONZERO),yes)
$(error H700_MEMBASE must be non-zero)
endif

H700_MEMSIZE_NONZERO := $(shell digits=$$(printf '%s' '$(strip $(H700_MEMSIZE))' | sed -E 's/^0[xX]//; s/^0+//'); test -n "$$digits" && echo yes)
ifneq ($(H700_MEMSIZE_NONZERO),yes)
$(error H700_MEMSIZE must be non-zero)
endif

# These are supplied by the operator only after a separate memory audit.
# Never replace the fail-closed defaults with guessed board addresses.
MEMBASE := $(H700_MEMBASE)
MEMSIZE := $(H700_MEMSIZE)
DEFINES += H700_MEMORY_LAYOUT_APPROVED
DEFINES += MEMBASE=$(MEMBASE) MEMSIZE=$(MEMSIZE)
