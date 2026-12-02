#!/usr/bin/env python3
"""Validate matched RG34XX BL31 PSCI CPU_ON and emit power-ops disassembly."""
from __future__ import annotations
import argparse
import importlib.util
import hashlib
import json
import struct
from pathlib import Path

BASE = 0x48000000
SIZE = 107216
SHA = "676bc0206e3c9a7f229d93ea7f3286095f669940ad91f3c4f3d37bdb18696c31"
TABLE = 0x480165f8
EXPECTED_TABLE = [
    0x48002510, 0x4800254c, 0x4800264c, 0x48002878, 0x48002680,
    0x480026c4, 0x480025a0, 0x48002574, 0x48002544,
]
SUSPEND_LEVEL_TABLE = 0x48017d70
PSCI_AFFINITY_INFO_AARCH64 = 0xC4000004
PSCI_AFFINITY_INFO_FAST_TABLE = 0x48017f58
PSCI_AFFINITY_INFO_FAST_TABLE_INDEX = 3
PSCI_AFFINITY_INFO_DISPATCH_ENTRY = 0x48009980
PSCI_AFFINITY_INFO_HANDLER = 0x480097e0
PSCI_AFFINITY_INFO_CPU_STATE_HELPER = 0x48002eb8
DMA_CONTROLLER_BASE = 0x03002000
DMA_IRQ_EN0 = DMA_CONTROLLER_BASE + 0x00
DMA_IRQ_EN1 = DMA_CONTROLLER_BASE + 0x04
SUSPEND_LEVEL_CALLBACKS = (0x48008b84, 0x48008ab8, 0x48008a00)
SRAM_SUSPEND_COPY_SOURCE = 0x4800c220
SRAM_SUSPEND_COPY_END = 0x48015630
SRAM_SUSPEND_COPY_DEST = 0x00020000
SRAM_SUSPEND_ENTRY_SOURCE = 0x4800c3d8
SRAM_SUSPEND_ENTRY = 0x000201b8
SRAM_SUSPEND_STACK_SETUP_SOURCE = 0x480140a0
SRAM_SUSPEND_STACK_TOP = 0x00057ff0
SRAM_SUSPEND_SCRATCH_SOURCE_START = 0x48015410
SRAM_SUSPEND_SCRATCH_SOURCE_LAST = 0x48015568
SUSPEND_CHECKSUM_CONFIG_BASE_ADDR = 0x4801a000
SUSPEND_CHECKSUM_CONFIG_LENGTH_ADDR = 0x4801a004
SUSPEND_CHECKSUM_CONFIG_ENABLE_ADDR = 0x4801a008
SUSPEND_CHECKSUM_CONFIG_LABEL_ADDR = 0x4801a010
SUSPEND_CHECKSUM_INITIAL_BASE = 0x40000000
SUSPEND_CHECKSUM_INITIAL_LENGTH = 0x100
SUSPEND_CHECKSUM_INITIAL_ENABLE = 1
SUSPEND_CHECKSUM_INITIAL_END = SUSPEND_CHECKSUM_INITIAL_BASE + SUSPEND_CHECKSUM_INITIAL_LENGTH
SUSPEND_CHECKSUM_INITIAL_WORD_COUNT = SUSPEND_CHECKSUM_INITIAL_LENGTH // 4
ARM_SVC_HANDLER_ADDRESS = 0x480035d0
ARM_SVC_HANDLER_RECORD_ADDRESS = 0x48018ca8
ARM_SVC_NAME_POINTER_ADDRESS = 0x48018c98
ARM_SVC_NAME_ADDRESS = 0x48016ad9
ARM_SVC_CHECKSUM_FIDS = (0x80000064, 0xc0000064)
RTC_GP_DATA1_ADDRESS = 0x07000104
RTC_GP_DATA2_ADDRESS = 0x07000108
UBOOT_FEL_GP_DATA_INDEX = 2
UBOOT_FEL_MAGIC = 0x5AA5A55A
RETENTION_BUFFER_ADDRESS = 0x4801b400
RETENTION_BUFFER_BYTES = 0x280
RETENTION_BUFFER_END = RETENTION_BUFFER_ADDRESS + RETENTION_BUFFER_BYTES
RETENTION_WORD_COUNT = RETENTION_BUFFER_BYTES // 4
RETENTION_SEGMENT_BYTES = 0x140
RETENTION_SEGMENT_WORDS = RETENTION_SEGMENT_BYTES // 4
RETENTION_FIXED_DRAM_BASE = 0x40000000
RETENTION_SELECTOR_SHIFT = 17
RETENTION_BANK_STRIDE_SHIFT = 20
WORDS = {
    0x480029bc: 0xa9bf7bfd, 0x480029c0: 0x900000a1,
    0x480029c4: 0x9117e021, 0x480029cc: 0xf9000001,
    0x48009dec: 0x97ffe2f4,
    0x48008600: 0x900001a1, 0x48008604: 0xf947e021,
    0x48008608: 0xf9400433, 0x48008628: 0xaa1303e5,
    0x48008640: 0xd61f00a0,
    0x4800869c: 0x900001a1, 0x480086a0: 0xf947e021,
    0x480086a4: 0xf9400433, 0x480086c4: 0xaa1303e5,
    0x480086dc: 0xd61f00a0,
    # PSCI_AFFINITY_INFO SMC64 dispatch and CPU-state helper.
    0x4800989c: 0xa9be7bfd, 0x480098b0: 0x2a0003e4,
    0x480098b4: 0xaa0103e0,
    0x480098b8: 0xaa0203e1, 0x480098bc: 0xaa0303e2,
    0x480098c0: 0x37f00444, 0x4800982c: 0x53001e80,
    0x48009948: 0x12b88003,
    0x48009958: 0xd0000065, 0x4800995c: 0x913d60a5,
    0x48009960: 0x386348a3, 0x48009964: 0x10000065,
    0x48009968: 0x8b2388a3, 0x4800996c: 0xd61f0060,
    0x48009980: 0x97ffff98, 0x48009830: 0x97ffe462,
    0x480029b8: 0x14000140, 0x48002eb8: 0x11004001,
    0x48002ed0: 0xb9400061, 0x48002efc: 0xb9400061,
    0x48002f04: 0xb9000061, 0x48002f20: 0xb9400023,
    0x48002f10: 0xb9400061, 0x48002f18: 0xb9000061,
    0x48002f28: 0xb9000020,
    0x48002f30: 0x52880300, 0x48002f34: 0x72a04800,
    0x48002f38: 0x0b000040, 0x48002f3c: 0x531e7403,
    0x48002f40: 0xb9400060, 0x48002f44: 0x12177800,
    0x48002f48: 0xb9000060, 0x48002f4c: 0x52808200,
    0x48002f50: 0x72bfbfe0, 0x48002f54: 0x0b000060,
    0x48002f58: 0xb9400001, 0x48002f5c: 0x321f0021,
    0x48002f60: 0xb9000001,
    0x48002f64: 0xb9400060,
    0x48002f68: 0x32000000, 0x48002f6c: 0xb9000060,
    0x48002f70: 0x52802280, 0x48002f74: 0x72a03800,
    0x48002f78: 0x0b000040, 0x48002f7c: 0xd37e7400,
    0x48002f80: 0xb9400001, 0x48002f84: 0x7103fc3f,
    0x48002f88: 0x54000060, 0x48002f8c: 0x52801fe1,
    0x48002f90: 0xb9000001, 0x48002f94: 0xa8c17bfd,
    0x48002f98: 0xd65f03c0,
    # PSCI power callbacks dynamically pass the DMA controller base to IRQ helpers.
    0x48002660: 0x31008c1f, 0x48002664: 0x54000080,
    0x48002668: 0x52840000, 0x4800266c: 0x72a06040,
    0x48002670: 0x940000e5,
    0x48002694: 0x31008c1f, 0x48002698: 0x54000100,
    0x480026a0: 0x52840000, 0x480026a4: 0x72a06040,
    0x480026a8: 0x940000d0,
    0x480026c8: 0x7100083f, 0x480026e4: 0x54000bc1,
    0x480026e8: 0x92401c00, 0x480026ec: 0xb5000b80,
    0x480026f0: 0x94000138,
    0x48002894: 0x71000a9f, 0x480028a0: 0x54000120,
    0x480028a4: 0x52840000, 0x480028a8: 0x72a06040,
    0x480028ac: 0x94000056,
    0x480029e8: 0x11001001, 0x480029ec: 0x52801fe2,
    0x480029f0: 0x2a0003e0, 0x480029f4: 0xb9000022,
    0x480029f8: 0x52803d21, 0x480029fc: 0xb9000001,
    0x48002a04: 0x2a0003e0, 0x48002a08: 0xb9400001,
    0x48002a0c: 0x121e7421, 0x48002a10: 0x321b0c21,
    0x48002a14: 0xb9000001, 0x48002a18: 0xd65f03c0,
    0x48002bd0: 0xa9bf7bfd, 0x48002bd4: 0x52840000,
    0x48002bd8: 0x72a06040, 0x48002bdc: 0x910003fd,
    0x48002be0: 0x97ffffd1, 0x48002be8: 0x52820000,
    0x48002bec: 0x72a06040, 0x48002bf0: 0x17ffff8b,
    0x48002b24: 0xd2840001, 0x48002b28: 0xd2823000,
    0x48002b2c: 0xf2a06041, 0x48002b30: 0xf2a06040,
    0x48002b34: 0x52bfffe2, 0x48002b38: 0xb900003f,
    0x48002b3c: 0xb9000002, 0x48002b40: 0xd2822000,
    0x48002b44: 0xf2a06040, 0x48002b48: 0x529fffe2,
    0x48002b4c: 0xb9000002,
    0x48002b50: 0xd2828002, 0x48002b54: 0xf2a06042,
    0x48002b58: 0x52941400, 0x48002b5c: 0x72b41400,
    0x48002b60: 0xb9000040, 0x48002b64: 0xb9000440,
    0x48002b68: 0xb9000840, 0x48002b6c: 0xb9000c40,
    0x48002b70: 0xb9001040, 0x48002b74: 0xb9001440,
    0x48002b78: 0xb9001840, 0x48002b7c: 0xb9001c40,
    0x48002b80: 0xd2840080, 0x48002b84: 0xf2a06040,
    0x48002b88: 0x52801e02, 0x48002b8c: 0xb9000002,
    0x48002b90: 0x52800160, 0x48002b94: 0xb9000020,
    0x48002b98: 0xd65f03c0,
    # System-off/reset callback ownership and low-level handoff.
    0x48002584: 0x94002063, 0x48002588: 0x97fffe50,
    0x4800258c: 0xd503207f, 0x4800259c: 0x94004e5e,
    0x480025a8: 0x97fffe4c, 0x480025ac: 0x94004e5a,
    0x48001ed8: 0xd2802100, 0x48001ee0: 0xf2a0e000,
    0x48001eec: 0xb9400001, 0x48001efc: 0x52800041,
    0x48001f00: 0xb9000001, 0x48001f04: 0x97ffff8c,
    0x48001c70: 0x97fffd09, 0x48001c74: 0x3940bfa0,
    0x48001c78: 0x37180060, 0x48001c84: 0x36280060,
    0x48001c98: 0x52800822, 0x48001c9c: 0x52800000,
    0x48001ca0: 0x97fffcfd, 0x48001cb4: 0x12001800,
    0x48001cbc: 0x52800020, 0x48001cc0: 0x97fffcf5,
    0x48001cd4: 0x97fffcf0, 0x48001cd8: 0x39c0bfa0,
    0x48001cdc: 0x36fffd00, 0x48001cec: 0x52800002,
    0x48001cf0: 0x52800000, 0x48001cf4: 0x52800154,
    0x48001cf8: 0x97fffce7, 0x48001d00: 0x9100bfa3,
    0x48001d04: 0x52800002, 0x48001d08: 0x52800000,
    0x48001d0c: 0x97fffce2, 0x48001d10: 0x3940bfa0,
    0x48001d14: 0x372ffba0, 0x48001d18: 0x51000694,
    0x48001d1c: 0x53001e94, 0x48001d20: 0x35fffef4,
    0x48001d24: 0x17ffffd6,
    0x48001d64: 0x97ffffbb, 0x48001d6c: 0x528004e2,
    0x48001d70: 0x52800000, 0x48001d74: 0x395a1261,
    0x48001d78: 0x97fffcc7, 0x48001d7c: 0x3940bfa0,
    0x48001d80: 0x9100bfa3, 0x48001d84: 0x395a1261,
    0x48001d88: 0x528004e2, 0x48001d8c: 0x321f0000,
    0x48001d90: 0x3900bfa0, 0x48001d94: 0x52800020,
    0x48001d98: 0x97fffcbf, 0x48001d9c: 0x14000002,
    0x48001da4: 0xd503207f,
    0x48001ed4: 0x97ffff98,
    0x48001ef4: 0x7100383f, 0x48001ef8: 0x54000081,
    0x48001efc: 0x52800041, 0x48001f00: 0xb9000001,
    0x48001f04: 0x97ffff8c,
    0x48001da0: 0x94001549,
    0x480072c4: 0xd2921400, 0x480072c8: 0x52800021,
    0x480072cc: 0xf2a06000, 0x480072d0: 0xb9001401,
    0x480072d4: 0x52800221, 0x480072d8: 0xb9001801,
    0x480072dc: 0x528295e1, 0x480072e0: 0xb9001001,
    0x480072e4: 0xd65f03c0,
    0x4800c61c: 0x52800080, 0x4800c620: 0x72bfe000,
    0x4800c644: 0xb9000280, 0x4800c64c: 0x320827e0,
    0x4800c650: 0xb9000280, 0x4800c660: 0x52800040,
    0x4800c664: 0x72bfe000, 0x4800c668: 0xb9000280,
    0x4800c678: 0x320823e1, 0x4800c68c: 0xb9000261,
    0x4800c6a0: 0x52bfe000, 0x4800c6a4: 0xb9000260,
    0x4800c6e0: 0x52800020, 0x4800c6e4: 0x72b10000,
    0x4800c6e8: 0xb9000280,
    0x48001d04: 0x52800002, 0x48001d08: 0x52800000,
    0x48001d0c: 0x97fffce2, 0x48001d10: 0x3940bfa0,
    0x48001d14: 0x372ffba0, 0x48001d18: 0x51000694,
    0x48001d1c: 0x53001e94, 0x48001d20: 0x35fffef4,
    0x48001d24: 0x17ffffd6,
    0x48001cf8: 0x97fffce7,
    0x48001f44: 0x52800100, 0x48001f48: 0x128001e2, 0x48001f50: 0x52800020,
    0x48001f68: 0x528004e2, 0x48001f6c: 0x52800000,
    0x48001f80: 0x528004e2, 0x48001f84: 0x321f0000,
    0x48001f8c: 0x52800020, 0x48001f94: 0xd503207f,
    0x48002040: 0x528004e2, 0x48002044: 0x52800000,
    0x48002060: 0x32000000, 0x48002088: 0x528004e2,
    0x4800208c: 0x52800000, 0x480020a4: 0x32000000,
    0x480020b0: 0x52800020,
    0x48001f5c: 0x97fffc4e, 0x48001f70: 0x97fffc49,
    0x48001f90: 0x97fffc41,
    0x48001d78: 0x97fffcc7, 0x48001d98: 0x97fffcbf,
    0x48001da4: 0xd503207f, 0x48015f14: 0xf81f0fe0,
    0x48015f28: 0x54ffd960, 0x48015a54: 0xd50041bf,
    # The PMU reg property is copied indirectly into the runtime TWI address global. 0x1b680 is a separate CCU snapshot word.
    0x48001c64: 0xd00000d3, 0x48001c6c: 0x395a1261,
    0x48001ce8: 0x911a1273, 0x48001cfc: 0x39400261,
    0x480017d8: 0xd2820000, 0x480017dc: 0xf2a06000,
    0x480017e0: 0xb9400001, 0x480017e8: 0xb9068001,
    # SYSTEM_OFF/RESET: resolve pmu0 -> reg into 0x4801b684 and parent reg into 0x4801b68c.
    0x48001dbc: 0xf00001c0, 0x48001dcc: 0xf945e013,
    0x48001dd0: 0x910fba81, 0x48001de0: 0x97fffb6e,
    0x48001df0: 0x911a12a3, 0x48001df4: 0x91105c42,
    0x48001dfc: 0x97fffc19, 0x48001e00: 0x910fba81,
    0x48001e0c: 0x97fffb63, 0x48001e1c: 0x97fffba7,
    0x48001e2c: 0x9100c3a3, 0x48001e30: 0x91105c42,
    0x48001e34: 0xaa1303e0,
    0x48001e38: 0x52800084, 0x48001e3c: 0x97fffc37,
    0x48001e44: 0xb94037a0, 0x48001e48: 0xb9068e80,
    0x48001e4c: 0xb9468e80, 0x48001e50: 0x97fffc75,
    0x48000e6c: 0xaa0303f3, 0x48000e74: 0x97fffec0,
    0x48000ec0: 0xb8217a60, 0x48000f24: 0xaa0303f4,
    0x48000f30: 0x97fffe91, 0x48000f64: 0x97fffd69,
    0x48000f68: 0xb8217a80, 0x4800050c: 0x5ac00800,
    0x48001024: 0xd00000c1, 0x4800102c: 0xf9018020,
    0x48001098: 0x53001c25, 0x4800109c: 0x2a0003e6,
    0x480010a0: 0x53001c47,
    0x48001194: 0x710004df, 0x48001198: 0x540001c1,
    0x4800119c: 0x39400061, 0x480011a0: 0xb9000801,
    0x48001298: 0x52800004, 0x480012bc: 0x97ffff3d,
    0x480012c0: 0x2a0403e0, 0x480012c4: 0xa8c17bfd,
    0x480012c8: 0xd65f03c0,
    0x48000fb0: 0xf00000c0, 0x48000fb4: 0xf9418000,
    0x48001ed0: 0x97ffffba, 0x48001f08: 0x97ffffac,
    0x480020e4: 0x97ffff35,
    # Legacy plat_pm_ops_t member dispatches.
    0x48009684: 0xf947e021, 0x48009688: 0xf9400021,
    0x48009690: 0xd63f0020,
    0x480080f8: 0xf9400835, 0x48008118: 0xd63f02a0,
    0x48008a84: 0xf9400c26, 0x48008a90: 0xd63f00c0,
    0x4800854c: 0xf9401003, 0x48008560: 0xd63f0060,
    0x48008918: 0xf9401421, 0x4800893c: 0xd63f0060,
    # Vendor SYSTEM_SUSPEND getter is the ninth (+0x40) member.
    0x48002544: 0x52a04020, 0x48002548: 0xd65f03c0,
    0x48009718: 0xf947e000, 0x4800971c: 0xf9402000,
    0x48009720: 0xb5000120, 0x48009744: 0xd63f0000,
    0x4800975c: 0x97fffd8f,
    # SYSTEM_SUSPEND special return handling and power-state entry.
    0x4800299c: 0x12800060, 0x48009768: 0x3100101f,
    0x48009770: 0x54000081, 0x48009774: 0x97ffe0a4,
    # Affinity-level suspend wrappers dispatch legacy affinst_suspend.
    0x48008a18: 0x71000a9f, 0x48008a84: 0xf9400c26,
    0x48008a90: 0xd63f00c0, 0x48008ad0: 0x7100069f,
    0x48008b34: 0xf9400c26, 0x48008b40: 0xd63f00c0,
    0x48008ba4: 0x39402c00, 0x48008c20: 0xf9400c36,
    0x48008c54: 0xd63f02c0,
    # Generic transition dispatcher: per-affinity callback table and loop.
    0x48008e4c: 0xf0000077, 0x48008e54: 0x9135c2f7,
    0x48008e64: 0x0b160281, 0x48008e68: 0x6b0102bf,
    0x48008e70: 0xf8767b60, 0x48008e74: 0xb4000100,
    0x48008e78: 0xf861dae4, 0x48008e88: 0xd63f0080,
    0x48008e94: 0x910006d6, 0x48008e98: 0x17fffff3,
    # SYSTEM_SUSPEND special entry prepares context and branches to SRAM.
    0x48001b5c: 0x94005173, 0x48001b64: 0xd2803700,
    0x48001b68: 0xa8c27bfd, 0x48001b6c: 0xf2a00040,
    0x48001b70: 0xd61f0000,
    # Ordinary power-down helper executes DSB; WFI; retry WFI.
    0x48015d70: 0xd5033f9f, 0x48015d74: 0xd503207f,
    0x48015d78: 0x17ffffff,
    # SYSTEM_SUSPEND copies its standby image and auxiliary context to SRAM.
    0x48001a08: 0xf0000041, 0x48001a0c: 0x900000a2,
    0x48001a10: 0x91088021, 0x48001a14: 0x9118c042,
    0x48001a1c: 0xcb010042, 0x48001a20: 0xd2a00040,
    0x48001a28: 0xd2a00053, 0x48001a2c: 0x94002415,
    0x48001a34: 0xf00001c1, 0x48001a38: 0xd2801000,
    0x48001a3c: 0x912e4021, 0x48001a40: 0xd2800602,
    0x48001a44: 0xf2a00040, 0x48001a48: 0x9400240e,
    0x48001a4c: 0x900000a0, 0x48001a50: 0x91345000,
    0x48001a54: 0xb900c660,
    0x48001a58: 0xb00000c0, 0x48001a5c: 0x39402000,
    0x48001a60: 0xb900c260, 0x48001a64: 0xb00000c0,
    0x48001a68: 0xb9400000, 0x48001a6c: 0xb900b260,
    0x48001a70: 0xb00000c0, 0x48001a74: 0xb9400400,
    0x48001a78: 0xb900b660, 0x48001a7c: 0xd00000c0,
    0x48001a80: 0xb9474800, 0x48001a84: 0xb900ca60,
    0x48001a88: 0x94000225, 0x48001a8c: 0xb900ce60,
    0x48001a90: 0xd2800601, 0x48001a94: 0xd2801002,
    0x48001a98: 0xb9436a80, 0x48001a9c: 0xf2a90001,
    0x48001aa0: 0xb900d260, 0x48001aa4: 0xaa1303e0,
    0x48001aa8: 0x940023f6,
    0x48001aac: 0xd2802081, 0x48001ab0: 0xd00000c0,
    0x48001ab4: 0xf2a0e001, 0x48001ab8: 0x91100000,
    0x48001abc: 0xb9000020,
    0x48001ac0: 0xb9436a80, 0x48001ac4: 0x3100041f,
    0x48001ac8: 0x540003c0, 0x48001acc: 0x7100081f,
    0x48001ad0: 0x540000a1, 0x48001ad4: 0xb940ce60,
    0x48001ad8: 0x121f7800, 0x48001adc: 0x321f0000,
    0x48001ae0: 0x14000017, 0x48001ae4: 0xd00000d4,
    0x48001ae8: 0xb9437a80, 0x48001aec: 0x35000080,
    0x48001af0: 0xb940ce60, 0x48001af4: 0x32000000,
    0x48001af8: 0x14000011, 0x48001afc: 0xd00000c1,
    0x48001b00: 0xd2802680, 0x48001b04: 0x910e0021,
    0x48001b08: 0xd2801002, 0x48001b0c: 0xf2a00040,
    0x48001b10: 0x940023dc,
    0x48001b14: 0xb9437a80, 0x48001b18: 0xd00000c1,
    0x48001b1c: 0x910c2021, 0x48001b20: 0xd2800c02,
    0x48001b24: 0xb901b660, 0x48001b28: 0xd2801a80,
    0x48001b2c: 0xf2a00040, 0x48001b30: 0x940023d4,
    0x48001b34: 0xb940ce60, 0x48001b38: 0x121e7400,
    0x48001b3c: 0xb900ce60, 0x48001b40: 0xd00000c0,
    0x48001b44: 0x394db000, 0x48001b48: 0x340000a0,
    0x48001b4c: 0xd2a00041, 0x48001b50: 0xb940cc20,
    0x48001b54: 0x321e0000, 0x48001b58: 0xb900cc20,
    # EL3 arm_svc command dispatcher and checksum descriptor mutation.
    0x480035dc: 0xaa0103f4, 0x480035ec: 0xaa0203f5,
    0x480035f0: 0xaa0303e2,
    0x48003720: 0x52800c81, 0x48003724: 0x72b00001,
    0x48003728: 0x6b01001f, 0x4800372c: 0x54002300,
    0x480039f8: 0x52800c81, 0x480039fc: 0x72b80001,
    0x48003a00: 0x6b01001f, 0x48003a04: 0x54000c40,
    0x48003b8c: 0x2a1503e1, 0x48003b90: 0x2a1403e0,
    0x48018c98: 0x48016ad9, 0x48018ca8: 0x480035d0,
    # Checksum descriptor writer and direct callers.
    0x48001c3c: 0x97ffff72, 0x48002440: 0x97fffdcd,
    0x480022fc: 0x900000c3, 0x48002300: 0x39002060,
    0x48002304: 0x900000c0, 0x48002308: 0xb9000001,
    0x4800230c: 0x900000c0, 0x48002310: 0xb9000402,
    0x48002314: 0x52800000, 0x48002318: 0xd65f03c0,
    0x48003b94: 0x97fff9da,
    0x48011928: 0x97ffff7a,
    0x48010f98: 0xd2940102,
    0x48010fa0: 0xf2a08fe2,
    0x48010ff0: 0xd2960600,
    0x48010ff4: 0xd2963405,
    0x48010ff8: 0xf2a08fe0,
    0x48010ffc: 0xf2a08fe5,
    0x48011000: 0xd2963004,
    0x48011004: 0xd29a3003,
    0x48011008: 0xf2a08fe4,
    0x4801100c: 0xf2a08fe3,
    0x48011014: 0xd29c3002,
    0x48011018: 0xf2a08fe2,
    0x4801101c: 0xd29e3001,
    0x48011024: 0xf2a08fe1,
    0x48011078: 0xd2960c03,
    0x4801107c: 0xd2960600,
    0x48011080: 0xf2a08fe3,
    0x48011084: 0xf2a08fe0,
    0x48011088: 0xd2963602,
    0x48011090: 0xf2a08fe2,
    0x48011094: 0xd2940406,
    0x4801109c: 0xf2a08fe6,
    0x480110a0: 0xd2940485,
    0x480110ac: 0xf2a08fe5,
    0x480110a4: 0xd2940504,
    0x480110b4: 0xf2a08fe4,
    0x48011100: 0xd2960002,
    0x48011108: 0xf2a08fe2,
    0x48011174: 0xd2940a00,
    0x4801117c: 0xf2a08fe0,
    0x48011184: 0xd2964a01,
    0x48011188: 0xf2a08fe1,
    0x480115c0: 0xd294a002,
    0x480115c8: 0xf2a08fe2,
    0x480115cc: 0xd2960183,
    0x480115e0: 0xf2a08fe3,
    0x480115e8: 0xd2940101,
    0x480115f0: 0xf2a08fe1,
    0x48011618: 0xd2964a02,
    0x48011620: 0xf2a08fe2,
    0x4801161c: 0xd2960703,
    0x48011624: 0xf2a08fe3,
    0x48011670: 0xd2966403,
    0x48011678: 0xf2a08fe3,
    0x48011674: 0xd2960c04,
    0x4801167c: 0xf2a08fe4,
    0x48011680: 0xd2940282,
    0x48011688: 0xf2a08fe2,
    0x48011684: 0xd2940409,
    0x4801168c: 0xf2a08fe9,
    0x48011694: 0xd2940487,
    0x4801169c: 0xf2a08fe7,
    0x480116a4: 0xd2940505,
    0x480116ac: 0xf2a08fe5,
    0x480116d0: 0xd2966482,
    0x480116d8: 0xf2a08fe2,
    0x480116f8: 0xd2940a00,
    0x48011700: 0xf2a08fe0,
    0x48011330: 0x97ffff9c,
    0x48011338: 0x940000a2,
    0x48011640: 0x97fffe56,
    0x4801166c: 0x97ffff3d,
    0x48011370: 0x97fff31e,
    0x48011378: 0x97ffed9c,
    0x480113bc: 0x97fff3c9,
    0x480113f0: 0x97fff444,
    0x4801140c: 0x97fff43d,
    0x48011438: 0x97fff5da,
    0x48011454: 0x97fff5d3,
    0x48011480: 0x97fff020,
    0x480114a4: 0x97fff49f,
    0x480114f4: 0x97ffff8b,
    0x4801150c: 0x97fff5a5,
    0x48011534: 0x97fff36b,
    0x48011554: 0x97fff3eb,
    0x4801157c: 0x97fff469,
    0x4800c490: 0x940015ac, 0x4800c658: 0x94001540,
    0x48011710: 0xd2802082, 0x48011714: 0xb9401c01,
    0x48011718: 0xf2a0e002, 0x4801171c: 0xb9400045,
    0x48011720: 0x37000421, 0x48011724: 0x52a80007,
    0x48011728: 0x53117c21, 0x4801172c: 0x2a0703e8,
    0x48011730: 0x128009e3, 0x48011734: 0x0b0150e7,
    0x48011738: 0x52800001, 0x4801173c: 0x1400000d,
    0x48011740: 0xb9400406, 0x48011744: 0x531e7422,
    0x48011748: 0x0b080044, 0x4801174c: 0x0b0200a2,
    0x48011750: 0x710010df, 0x48011754: 0x54000be0,
    0x48011758: 0xb9400084, 0x4801175c: 0xb9000044,
    0x48011760: 0x11000421, 0x48011764: 0x11000463,
    0x48011768: 0x7102803f, 0x4801176c: 0x540001c0,
    0x48011770: 0x71013c3f, 0x48011774: 0x54fffe69,
    0x48011778: 0xb9400404, 0x4801177c: 0x0b0308e2,
    0x48011780: 0x0b0108a6, 0x48011784: 0x7100109f,
    0x48011788: 0x54000b80, 0x4801178c: 0xb9400042,
    0x48011790: 0x11000421, 0x48011794: 0x7102803f,
    0x48011798: 0x11000463, 0x4801179c: 0xb90000c2,
    0x480117a0: 0x54fffe81, 0x480117a4: 0xd2940405,
    0x480118d0: 0x53037c24, 0x480118d4: 0x531e0829,
    0x480118d8: 0x531b0082, 0x480118dc: 0x0b0108a6,
    0x480118e0: 0x0b041924, 0x480118e4: 0x0b080042,
    0x480118e8: 0x0b020082, 0x480118ec: 0xb9400044,
    0x480118f0: 0xb90000c4, 0x480118f4: 0x17ffff9b,
    0x480118f8: 0x53037c64, 0x480118fc: 0x531e0822,
    0x48011900: 0x531b0089, 0x48011904: 0x0b070042,
    0x48011908: 0x0b0108a6, 0x4801190c: 0x0b041924,
    0x48011910: 0x0b020082, 0x48011914: 0xb9400044,
    0x48011918: 0xb90000c4, 0x4801191c: 0x17ffff91,
    0x48011938: 0xd2806203, 0x48011940: 0xf2a0e023,
    0x48011944: 0xaa0103e0, 0x48011954: 0xb9400061,
    0x48011960: 0x32180021, 0x48011964: 0xb9000061,
    0x48011968: 0xb9400041, 0x4801196c: 0x121a6421,
    0x48011970: 0xb9000041, 0x48011974: 0x97fffe6b,
    0x48011978: 0x52800001, 0x4801197c: 0x340007a0,
    0x48011980: 0xb9401e67, 0x48011984: 0xd35078ea,
    0x48011988: 0x37f80227, 0x48011990: 0x97ffeb68,
    0x480119ac: 0x54000920, 0x480119bc: 0x540008a0,
    0x480119d0: 0x36d80880, 0x480119d4: 0xd2802081,
    0x480119d8: 0xb9401e60, 0x480119dc: 0xf2a0e001,
    0x480119e0: 0xb9400026, 0x480119e4: 0x37000440,
    0x480119e8: 0x52a80001, 0x480119ec: 0x53117c00,
    0x480119f0: 0x2a0103e7, 0x480119f4: 0x128009e4,
    0x480119f8: 0x0b005020, 0x480119fc: 0x52800002,
    0x48011a00: 0x1400000e, 0x48011a08: 0xb9400661,
    0x48011a0c: 0x531e7443, 0x48011a10: 0x0b070065,
    0x48011a14: 0x0b0300c3, 0x48011a18: 0x7100103f,
    0x48011a1c: 0x54000320, 0x48011a20: 0xb9400061,
    0x48011a24: 0xb90000a1, 0x48011a28: 0x11000442,
    0x48011a2c: 0x11000484, 0x48011a30: 0x7102805f,
    0x48011a34: 0x540001c0, 0x48011a38: 0x71013c5f,
    0x48011a3c: 0x54fffe69, 0x48011a40: 0xb9400661,
    0x48011a44: 0x0b040803, 0x48011a48: 0x0b0208c5,
    0x48011a4c: 0x7100103f, 0x48011a50: 0x540002c0,
    0x48011a54: 0xb94000a1, 0x48011a58: 0x11000442,
    0x48011a5c: 0x7102805f, 0x48011a60: 0x11000484,
    0x48011a64: 0xb9000061, 0x48011a68: 0x54fffe81,
    0x48011ae0: 0x97ffeb32,
    0x48011b10: 0xa9bf7bfd, 0x48011b14: 0xaa0003e1,
    0x48011b18: 0x52800000, 0x48011b1c: 0x910003fd,
    0x48011b20: 0x97ffff86, 0x48011b24: 0x52800000,
    0x48011b28: 0xa8c17bfd, 0x48011b2c: 0xd65f03c0,
    0x48011b30: 0xd65f03c0, 0x48011b38: 0xd65f03c0,
    0x48011b40: 0xa9bf7bfd, 0x48011b44: 0x910003fd,
    0x48011b48: 0x97fffffc, 0x48011b50: 0x17ffff74,
    0x48011b4c: 0xa8c17bfd, 0x48011b58: 0xa9bf7bfd,
    0x48011b5c: 0x910003fd, 0x48011b60: 0x97ffffec,
    0x48011b64: 0x97fffff3, 0x48011b68: 0x52800000,
    0x48011b6c: 0xa8c17bfd,
    # Retained DRAM snapshot and inverse restore helpers.
    # Relocated standby entry, in-image scratch/BSS and copied helper calls.
    0x4800aa80: 0xd2800003, 0x4800aa84: 0xeb03005f,
    0x4800aa88: 0x540000a0, 0x4800aa8c: 0x38636824,
    0x4800aa90: 0x38236804, 0x4800aa94: 0x91000463,
    0x4800aa98: 0x17fffffb, 0x4800aa9c: 0xd65f03c0,
    0x4800c3d8: 0xb0000040, 0x4800c3dc: 0xb0000041,
    0x4800c3e0: 0x91104000, 0x4800c3e4: 0x9115a021,
    0x4800c3e8: 0x3800141f, 0x4800c3ec: 0xeb01001f,
    0x4800c3f0: 0x54ffffc9, 0x4800c3fc: 0x94001f29,
    0x4800c400: 0x94000006, 0x4800c404: 0x94000033,
    0x4800c408: 0x94000084,
    # Standby image additive checksum and resume integrity comparison.
    0x4800c43c: 0xb940c260, 0x4800c440: 0x34000080,
    0x4800c444: 0xaa1303e0, 0x4800c448: 0x940015cc,
    0x4800c44c: 0xb900ba60,
    0x4800c6c0: 0xaa1503e0, 0x4800c6c4: 0x9400152d,
    0x4800c6c8: 0xf9433661, 0x4800c6cc: 0xb940b822,
    0x4800c6d0: 0xb900bea0, 0x4800c6d4: 0xb940bc20,
    0x4800c6d8: 0x6b00005f, 0x4800c6dc: 0x54fffcc0,
    0x4800c6e0: 0x52800020, 0x4800c6e4: 0x72b10000,
    0x4800c6e8: 0xb9000280, 0x4800c6ec: 0x14000000,
    0x48011b78: 0x29560c01, 0x48011b7c: 0x52800000,
    0x48011b80: 0x0b030023, 0x48011b84: 0x2a0103e1,
    0x48011b88: 0xeb01007f, 0x48011b8c: 0x540000c9,
    0x48011b90: 0xb8404422, 0x48011b94: 0xeb01007f,
    0x48011b98: 0x0b020000, 0x48011b9c: 0x54ffffa8,
    0x48011ba0: 0xd65f03c0, 0x48011ba4: 0xd65f03c0,
    0x4800c4ec: 0x36000220, 0x4800c4f4: 0x35000860,
    0x4800c530: 0x37080280, 0x4800c50c: 0xd503207f,
    0x4800c550: 0xd503207f, 0x4800c53c: 0x94001e2d,
    0x4800c56c: 0x34fffea0, 0x4800c568: 0x94001e60,
    0x4800c5fc: 0x1400181d, 0x4800c610: 0x14001e9a,
    0x480126a0: 0x97fffe74, 0x480126a4: 0x14000000,
    0x4800c460: 0xd282a002, 0x4800c468: 0xf2a06002,
    0x4800c470: 0xb9400041, 0x4800c474: 0x12067421,
    0x4800c478: 0xb9000041, 0x4800c47c: 0x940016df,
    0x4800c580: 0xd2803f00, 0x4800c584: 0x52a00023,
    0x4800c588: 0xf2a0e000, 0x4800c594: 0xd2803f84,
    0x4800c598: 0xb9000003, 0x4800c59c: 0xf2a0e004,
    0x4800c5a8: 0xb940c426, 0x4800c5b8: 0xb9000086,
    0x4800c680: 0xd282a002, 0x4800c684: 0xf2a06002,
    0x4800c690: 0xb9400041, 0x4800c694: 0x32080421,
    0x4800c698: 0xb9000041, 0x4800c69c: 0x94001657,
    0x4800c6a8: 0xd63f02c0,
    # BL31 wake-return continuation stored into RTC soft-entry context.
    0x48015d14: 0x1000fb77, 0x48015d18: 0xd2820141,
    0x48015d1c: 0xd53e1000, 0x48015d20: 0xaa010000,
    0x48015d24: 0xd51e1000, 0x48015d28: 0xd5033fdf,
    0x48015d2c: 0x97fffeb6, 0x48015d30: 0x10019680,
    0x48015d34: 0xd51ec000, 0x48015d38: 0xd5033fdf,
    0x48015d3c: 0xd50344ff, 0x48015d40: 0xd50040bf,
    0x48015d44: 0xd53800a0, 0x48015d48: 0x97ffd930,
    0x48015d4c: 0xd2800020, 0x48015d50: 0x97ffd894,
    0x48015d54: 0x97ffd20f, 0x48015d58: 0x97ffcd60,
    0x48015d5c: 0xaa1703e2, 0x48015d60: 0xaa0003e1,
    0x48015d64: 0xd2800000, 0x48015d68: 0x97ffcdd9,
    0x48015d6c: 0x17fffed7,
    # Copied code installs its SRAM-C stack.
    0x48011ff8: 0x531e7400, 0x48011ffc: 0x1400081f,
    0x4800c464: 0x52800140, 0x4800c688: 0x52800140,
    0x48014078: 0xf1000400, 0x4801407c: 0x54ffffe8,
    0x48014080: 0xd65f03c0,
    0x480140a0: 0x58000081, 0x480140a4: 0x9100003f,
    0x480140a8: 0xd65f03c0,
    # EL3 special path disables MMU/D-cache then walks cache hierarchy by set/way.
    0x48015fb8: 0xb40003e3, 0x48015fc0: 0x100003ce,
    0x48015fc4: 0x8b0015ce, 0x48015fe4: 0xd51a000a,
    0x48015fec: 0xd5390001, 0x48016014: 0xd5033f9f,
    0x48016018: 0xd61f01c0, 0x4801602c: 0xd5033f9f,
    0x48016030: 0xd5033fdf, 0x48016040: 0xd508764b,
    0x48016060: 0xd5087e4b, 0x48016080: 0xd5087a4b,
    0x480160a8: 0xd5390029, 0x4801612c: 0xd53e1000,
    0x48016130: 0x8a210000, 0x48016134: 0xd51e1000,
    0x48016138: 0xd5033fdf, 0x4801613c: 0xd2800020,
    0x48016140: 0x17ffffda,
    # RTC soft-entry TWI master and GP_DATA2 stage markers.
    0x480129f8: 0x94000434, 0x48013bac: 0x97ffffa7,
    0x48013be8: 0x321b0042, 0x48013c04: 0x361fffa2,
    0x48013c1c: 0x531f78a5, 0x48013c2c: 0xb9000824,
    0x48013c64: 0xb9000827, 0x48013c98: 0x7100a01f,
    0x48013cc0: 0x710004df,
    0x480122a0: 0xb90002c2, 0x48012338: 0xb90002c3,
    0x48012354: 0xb90002c3, 0x48012370: 0xb90002c3,
    0x48012380: 0x94000512, 0x4801238c: 0xb90002c0,
    0x480137f0: 0x9bc37c23, 0x4801381c: 0xb9000043,
    0x48013824: 0xb9000024,
    # OEM standby clock-save/restore, AON tag and PLL relock.
    0x48011bb0: 0xf2a06005, 0x48011bc4: 0xb94000a7,
    0x48011bd4: 0x0a0100e1, 0x48011be0: 0xb9041441,
    0x48011c28: 0x528063e2, 0x48011c2c: 0x72a06002,
    0x48011c74: 0xb94000c1, 0x48011c78: 0x29029007,
    0x48011c7c: 0x529fe064, 0x48011c80: 0x12067421,
    0x48011c84: 0x72a00064, 0x48011c88: 0x32080021,
    0x48011c8c: 0xb90000c1,
    # mode-2 branch: CCU/ R_PRCM low-power muxes and RTC XO_CTRL.
    0x48011d8c: 0xd2a0e024, 0x48011d90: 0xf2a06005,
    0x48011d94: 0xd2800203, 0x48011d98: 0xf2a0e023,
    0x48011d9c: 0xd2802c02, 0x48011da0: 0xf2a0e002,
    0x48011da4: 0xb94000a1, 0x48011db4: 0xb9400081,
    0x48011db8: 0x12067421, 0x48011dbc: 0x32070021,
    0x48011dc0: 0xb9000081, 0x48011dc4: 0xb9400061,
    0x48011dc8: 0x12067421, 0x48011dcc: 0x32070021,
    0x48011dd0: 0xb9000061, 0x48011dd4: 0xb9400041,
    0x48011de0: 0xb9400041, 0x48011dec: 0xb940cc01,
    0x48011c54: 0x12067463, 0x48011c5c: 0x32080063,
    0x48011c64: 0xb9000103, 0x48011c68: 0xd2804888,
    0x48011c6c: 0xf2a0e028, 0x48011c70: 0x52b4e003,
    0x48011c90: 0xb94000a1, 0x48011c94: 0x12067421,
    0x48011c98: 0x32080021, 0x48011c9c: 0xb90000a1,
    0x48011ca8: 0x0a040021, 0x48011cac: 0x120078a5,
    0x48011cb0: 0xb9000045, 0x48011cb4: 0xb9001c01,
    0x48011cbc: 0x12027800, 0x48011cc0: 0xb9000040,
    0x48011cc4: 0xb9400100, 0x48011cc8: 0x12005c00,
    0x48011ccc: 0x2a030000, 0x48011cd0: 0xb9000100,
    0x48011d2c: 0x9400063d, 0x48011d6c: 0x9400062d,
    0x48011d88: 0xd282a205, 0x48011da8: 0x12067421,
    0x48011dac: 0x32070021, 0x48011db0: 0xb90000a1,
    0x48011dd8: 0x32010021, 0x48011ddc: 0xb9000041,
    0x48011de4: 0x121e7821, 0x48011de8: 0xb9000041,
    0x48011df0: 0x17ffffc0,
    0x48011e10: 0x9400089a, 0x48011e48: 0x12027884,
    0x48011e4c: 0xb9000004, 0x48011e54: 0x0a030083,
    0x48011e58: 0x2a020062, 0x48011e5c: 0xb9000002,
    0x48011e64: 0x32010042, 0x48011e68: 0xb9000002,
    0x48011e70: 0x32030042, 0x48011e74: 0xb9000002,
    0x48011e78: 0xb9400020, 0x48011e7c: 0x36e7ffe0,
    0x48011e94: 0x52800280, 0x48011ec0: 0x9400004e,
    # GIC pending, IR FIFO/status and GPIO wake-pin helpers.
    0x48013194: 0xd2824003, 0x4801319c: 0xf2a06043,
    0x480131a0: 0x531e7401, 0x480131a4: 0x52800022,
    0x480131a8: 0x1ac42040, 0x480131ac: 0xb8614861,
    0x480131b0: 0x0a010000, 0x480131b4: 0xd65f03c0,
    0x480131bc: 0xd2800609, 0x480131c0: 0xd2800406,
    0x480131c8: 0xf2a0e089, 0x480131cc: 0xf2a0e086,
    0x480131d8: 0xb9400128, 0x480131dc: 0x12001d05,
    0x480131e0: 0xd3483901, 0x480131e4: 0xb9000125,
    0x48013200: 0xb94000c4, 0x4801320c: 0x39001024,
    0x48013214: 0xb9000043,
    0x48013588: 0x39400001, 0x48013594: 0x39400402,
    0x48013598: 0x51010442, 0x480135a0: 0x39400801,
    0x480135a4: 0x5100c060, 0x480135b4: 0x2a024000,
    0x480135d8: 0x53107c01, 0x480135e0: 0x7100283f,
    0x480135ec: 0x72a0e044, 0x480135f0: 0x72a06002,
    0x480135f8: 0x1a843042, 0x480135fc: 0x1ac02060,
    0x48013600: 0x531e7421,
    0x48013608: 0x0b020021, 0x4801360c: 0xb9400021,
    0x48013610: 0x6a01001f, 0x48013614: 0x1a9f07e0,
    0x48013620: 0x39400001, 0x48013654: 0x53107c26,
    0x48013660: 0x72a06003, 0x48013664: 0x0b060cc2,
    0x48013668: 0x710028df, 0x4801366c: 0xb9400c09,
    0x48013674: 0x1a883068, 0x48013678: 0x12003c23,
    0x4801367c: 0x531e7444,
    0x48013684: 0x11004087, 0x48013690: 0x1ac32129,
    0x480136a4: 0x0b030903, 0x480136a8: 0x0b020902,
    0x480136b4: 0xb94000e4, 0x480136c4: 0x0a250085,
    0x480136d4: 0xb90000e5, 0x480136dc: 0xb9401007,
    0x480136f4: 0xb9000044, 0x48013714: 0xb90000c2,
    0x48013724: 0xb9000060,
    # Wake-source aggregator call sites.
    0x48013e88: 0x97fffde6, 0x48013ec8: 0x97fffdd6,
    0x48013f14: 0x97fffca9, 0x48013f48: 0x97fffd90,
    0x48013f54: 0x97fffda1, 0x48013f8c: 0x97fffd7f,
    0x48013f94: 0x97fffd91, 0x48013fe4: 0x97fffc6b,
    0x48014050: 0x97fffc5a, 0x4800c4a0: 0x940015c2,
    0x4800c648: 0x940015ec,
    # Slot 7 system-reset and slot 6 system-off helper calls.
    0x48002588: 0x97fffe50, 0x480025a8: 0x97fffe4c,
    0x48002858: 0x97fffc20, 0x48002874: 0x17ffff83,
    0x48002998: 0x97fffb7e,
    0x4800254c: 0x35000103, 0x4800255c: 0x94000207,
    0x48002d18: 0xd2800480, 0x48002d1c: 0xf2a06000,
    0x48002d20: 0xb9400000, 0x48002d24: 0xf240081f,
    0x48002d28: 0x1a9f17e0, 0x48002d40: 0x34000080,
    0x48002d44: 0x52840100, 0x48002d48: 0x72a02400,
    0x48002d4c: 0x14000003, 0x48002d50: 0x52800100,
    0x48002d54: 0x72a02040, 0x48002d58: 0x0b000021,
    0x48002d5c: 0x531d7020, 0x48002d60: 0x11001001,
    0x48002d64: 0xb9000002, 0x48002d68: 0xb900003f,
    0x48002d30: 0xa9bf7bfd, 0x48002d3c: 0x97fffff7,
    0x48002d64: 0xb9000002, 0x48002d68: 0xb900003f,
    0x48002d78: 0xa9bf7bfd, 0x48002d7c: 0x2a0003e4,
    0x48002d80: 0xaa0103e0, 0x48002d84: 0x2a0403e1,
    0x48002d8c: 0x97ffffe9, 0x48002d90: 0x97ffffe2,
    0x48002d94: 0x340004e0,
    0x48002db0: 0xb94000a1, 0x48002db8: 0x0a030021,
    0x48002dbc: 0xb90000a1, 0x48002dc4: 0xb94000c1,
    0x48002dcc: 0xb90000c1, 0x48002dd8: 0xb9400027,
    0x48002de0: 0xb9000020, 0x48002df4: 0xb9400001,
    0x48002dfc: 0xb9000003, 0x48002e00: 0xb94000c0,
    0x48002e08: 0xb90000c0, 0x48002e0c: 0xb94000a0,
    0x48002e14: 0xb90000a0, 0x48002e20: 0xb9400001,
    0x48002e28: 0xb9000002,
}
OPS_MEMBER_NAMES = (
    "affinst_standby",
    "affinst_on",
    "affinst_off",
    "affinst_suspend",
    "affinst_on_finish",
    "affinst_suspend_finish",
    "system_off",
    "system_reset",
    "get_sys_suspend_power_state",
)

STRINGS = (
    b"psci_plat_pm_ops",
    b"psci_plat_pm_ops->get_sys_suspend_power_state",
    b"psci_system_suspend",
    b"Sunxi System Reset",
    b"Sunxi System Reset: operation not handled",
    b"services/std_svc/psci/psci_main.c",
    b"services/std_svc/psci/psci_setup.c",
    b"psci_afflvl0_on",
)

DISASSEMBLY_WINDOWS = (
    ("ops_slot_0_raw", 0x48002510, 0x3c),
    ("ops_slot_1_cpu_on", 0x4800254c, 0x100),
    ("ops_slot_2_raw", 0x4800264c, 0x100),
    ("ops_slot_3_raw", 0x48002878, 0x180),
    ("ops_slot_4_raw", 0x48002680, 0x100),
    ("ops_slot_5_raw", 0x480026c4, 0x1b4),
    ("ops_slot_6_raw", 0x480025a0, 0x100),
    ("ops_slot_7_raw", 0x48002574, 0x100),
    ("ops_slot_8_raw", 0x48002544, 0x100),
    ("psci_affinity_info_cpu_state_helper", 0x48002eb8, 0xE4),
    ("psci_affinity_info_handler", 0x480097e0, 0x6c),
    ("psci_affinity_info_smc_dispatch", 0x4800989c, 0x12c),
    ("psci_off_callback_dma_irq_en0_update", 0x4800264c, 0x34),
    ("psci_on_finish_callback_dma_irq_restore", 0x48002680, 0x40),
    ("psci_suspend_callback_dma_irq_en0_update", 0x48002878, 0x50),
    ("psci_suspend_finish_callback_dma_reinit", 0x480026c4, 0x34),
    ("dma_irq_restore_helper_480029e8", 0x480029e8, 0x18),
    ("dma_irq_en0_update_helper_48002a04", 0x48002a04, 0x18),
    ("dma_suspend_resume_helper_48002bd0", 0x48002bd0, 0x24),
    ("dma_resume_irq_reset_and_soc_setup_48002b24", 0x48002b24, 0x78),
    ("system_off_callback_and_pm_sequence", 0x480025a0, 0x100),
    ("system_reset_callback_and_pm_sequence", 0x48002574, 0x100),
    ("system_off_twi_slave_address_global", 0x48001c50, 0x160),
    ("pmu0_reg_and_parent_twi_reg_discovery", 0x48001db8, 0x100),
    ("fdt_reg_property_copy_helpers", 0x48000e60, 0x120),
    ("twi_controller_context_publish_and_load", 0x48000fb0, 0x90),
    ("pmic_twi_transfer_helper_48001094", 0x48001094, 0x240),
    ("ccu_save_helper_48001790", 0x48001790, 0x100),
    ("system_off_power_controller_helper", 0x48001ed8, 0x210),
    ("rtc_gp_data2_suspend_marker_4800c41c", 0x4800c41c, 0x80),
    ("rtc_gp_data2_resume_marker_4800c630", 0x4800c630, 0x100),
    ("rtc_gp_data2_state_marker_48012280", 0x48012280, 0x80),
    ("rtc_gp_data2_init_marker_48014030", 0x48014030, 0x80),
    ("system_reset_power_controller_helper", 0x48001ec8, 0x20),
    ("soc_watchdog_reset_fallback_480072c4", 0x480072c4, 0x20),
    ("el3_reset_handoff", 0x48015f14, 0x150),
    ("legacy_slot0_standby_dispatch", 0x48009680, 0x20),
    ("legacy_slot2_off_dispatch", 0x480080f0, 0x40),
    ("legacy_slot3_suspend_dispatch", 0x48008a74, 0x24),
    ("legacy_slot4_on_finish_dispatch", 0x48008544, 0x20),
    ("legacy_slot5_suspend_finish_dispatch", 0x48008910, 0x34),
    ("legacy_slot8_system_suspend_getter_dispatch", 0x48009714, 0x50),
    ("system_suspend_transition_dispatch", 0x48008d98, 0x140),
    ("suspend_afflvl0_wrapper", 0x48008b84, 0x100),
    ("suspend_afflvl1_wrapper", 0x48008ab8, 0x100),
    ("suspend_afflvl2_wrapper", 0x48008a00, 0x100),
    ("system_suspend_power_entry", 0x48001a04, 0x300),
    ("system_suspend_sram_memcpy", 0x4800aa80, 0x20),
    ("sram_resume_entry_source", 0x4800c3d8, 0x40),
    ("sram_resume_power_and_rtc_source", 0x4800c418, 0x2f0),
    ("sram_resume_stack_setup_source", 0x480140a0, 0x18),
    ("sram_resume_return_target", 0x48015d14, 0x90),
    ("cpux_axi_clock_transition_helper", 0x48011ff8, 0x100),
    ("cpux_axi_wait_target", 0x48014078, 0x100),
    ("system_suspend_helper_48011b40", 0x48011b40, 0x100),
    ("system_suspend_helper_48011ba8", 0x48011ba8, 0x100),
    ("system_suspend_helper_48011df8", 0x48011df8, 0x100),
    ("system_suspend_helper_48011b58", 0x48011b58, 0x100),
    ("system_suspend_helper_48011b78", 0x48011b78, 0x100),
    ("system_suspend_helper_48013df0", 0x48013df0, 0x100),
    ("system_suspend_helper_48013ee8", 0x48013ee8, 0x100),
    ("system_suspend_helper_48012670", 0x48012670, 0x100),
    ("system_suspend_helper_48011ba8_full", 0x48011ba8, 0x240),
    ("system_suspend_helper_48011df8_full", 0x48011df8, 0x180),
    ("system_suspend_helper_48013ee8_full", 0x48013ee8, 0x180),
    ("system_suspend_helper_48011b38", 0x48011b38, 0x18),
    ("system_suspend_helper_48011920", 0x48011920, 0x180),
    ("system_suspend_helper_48011b10", 0x48011b10, 0x30),
    ("system_suspend_helper_48011b30", 0x48011b30, 0x20),
    ("system_suspend_helper_48012070", 0x48012070, 0x3b0),
    ("system_suspend_helper_48012170_targets", 0x48012170, 0x210),
    ("system_suspend_helper_480126b0", 0x480126b0, 0x100),
    ("system_suspend_helper_48012868", 0x48012868, 0x100),
    ("system_suspend_helper_48013490", 0x48013490, 0x100),
    ("system_suspend_helper_480125d0", 0x480125d0, 0x100),
    ("system_suspend_helper_48013620", 0x48013620, 0x100),
    ("system_suspend_helper_48013738", 0x48013738, 0x100),
    ("system_suspend_helper_480131b8", 0x480131b8, 0x100),
    ("system_suspend_helper_48013588", 0x48013588, 0x100),
    ("system_suspend_helper_480135d8", 0x480135d8, 0x80),
    ("system_suspend_helper_48012510", 0x48012510, 0x100),
    ("system_suspend_helper_48013190", 0x48013190, 0x80),
    ("system_suspend_helper_48011ba8_complete", 0x48011ba8, 0x280),
    ("system_suspend_helper_48011df8_complete", 0x48011df8, 0x240),
    ("system_suspend_helper_48011d80_tail", 0x48011d80, 0x80),
    ("system_suspend_helper_48011920_complete", 0x48011920, 0x220),
    ("system_suspend_helper_48013df0_complete", 0x48013df0, 0x180),
    ("system_suspend_helper_480131b8_ir_capture", 0x480131b8, 0x180),
    ("system_suspend_helper_48013588_gpio_name", 0x48013588, 0x60),
    ("system_suspend_helper_480135d8_gpio_read", 0x480135d8, 0x60),
    ("system_suspend_helper_48013620_gpio_test", 0x48013620, 0x120),
    ("system_suspend_helper_480129f0", 0x480129f0, 0x100),
    ("system_suspend_helper_48012a08", 0x48012a08, 0x100),
    ("system_suspend_helper_48012aa0", 0x48012aa0, 0x100),
    ("system_suspend_helper_48012ab8", 0x48012ab8, 0x100),
    ("system_suspend_helper_48012b60", 0x48012b60, 0x100),
    ("system_suspend_helper_48012ce0", 0x48012ce0, 0x100),
    ("system_suspend_helper_48013a48", 0x48013a48, 0x100),
    ("system_suspend_helper_48013b98", 0x48013b98, 0x280),
    ("system_suspend_helper_480137c8_timer", 0x480137c8, 0x100),
    ("system_suspend_helper_48012fa8", 0x48012fa8, 0x100),
    ("normal_suspend_powerdown_helper", 0x48015d70, 0x80),
    ("system_suspend_cache_teardown_and_trampoline", 0x48015fb8, 0x270),
    ("system_suspend_caller_full", 0x480096f8, 0xa0),
    ("system_suspend_descriptor_writer", 0x480022fc, 0x20),
    ("arm_svc_checksum_descriptor_handler", 0x480035d0, 0x6b0),
    ("system_suspend_setup_caller", 0x48002400, 0x80),
    ("system_suspend_descriptor_handoff", 0x48002284, 0x40),
    ("bl31_boot_memory_map_setup", 0x48003374, 0xb0),
    ("system_suspend_retention_helper_48011710", 0x48011710, 0x210),
    ("retention_bank_selector_helper", 0x4800c730, 0x70),
    ("retention_msi_ctrl_setup_fallback_helper", 0x4800c7a8, 0x1bc),
    ("retention_dram_ctrl_mode_setup_helper", 0x4800c9e8, 0x514),
    ("retention_dram_phy_mode_setup_helper", 0x4800dfe8, 0x2f8),
    ("retention_restore_gate_helper", 0x48011320, 0x40),
    ("retention_restore_dram_clock_helper", 0x480111a0, 0x180),
    ("retention_restore_dram_state_helper", 0x480115c0, 0x150),
    ("retention_restore_lower_helper_48010f98", 0x48010f98, 0x208),
    ("retention_restore_lower_helper_48011360", 0x48011360, 0x1d0),

    ("ccu_save_helper", 0x48001790, 0x100),
    ("ccu_restore_helper", 0x480018d8, 0x100),
    ("restore_callsite_context", 0x48002838, 0x80),
    ("save_callsite_context", 0x48002978, 0x80),
    ("psci_dispatch_cpu_on_primary", 0x480085e0, 0x90),
    ("psci_dispatch_cpu_on_secondary", 0x48008690, 0x80),
    ("psci_dispatch_smc_range", 0x48007f00, 0x900),
    ("psci_suspend_dispatch_tail", 0x480087f4, 0x500),
    ("psci_post_suspend_dispatch_and_helpers", 0x48008cf0, 0x10d0),
    ("psci_platform_registration", 0x48009dc0, 0x80),
    ("power_system_off_helper", 0x48001ec8, 0x60),
    ("power_cpu_off_helper", 0x48001ed8, 0x60),
)

def retention_midpoint_address(capacity_mib: int) -> int:
    """Return the second snapshot window address from DRAM capacity in MiB."""
    if isinstance(capacity_mib, bool) or not isinstance(capacity_mib, int):
        raise ValueError("capacity_mib must be an integer")
    if capacity_mib <= 0:
        raise ValueError("capacity_mib must be positive")
    return RETENTION_FIXED_DRAM_BASE + ((capacity_mib >> 1) << RETENTION_BANK_STRIDE_SHIFT)


def read_word(raw: bytes, address: int) -> int:
    offset = address - BASE
    if offset < 0 or offset + 4 > len(raw):
        raise RuntimeError("address outside payload: 0x%08x" % address)
    return struct.unpack_from("<I", raw, offset)[0]

def bl31_cpu_on_rvbar_base(selector_low3: int) -> int:
    """Return matched BL31 CPU_ON helper RVBAR base for VER_REG[2:0]."""
    if isinstance(selector_low3, bool) or not isinstance(selector_low3, int):
        raise ValueError("selector_low3 must be an integer")
    if not 0 <= selector_low3 <= 7:
        raise ValueError("selector_low3 must be in the range 0..7")
    return 0x09010040 if selector_low3 == 0 else 0x08100040


def native_spl_primary_rvbar_base(selector_low3: int) -> int:
    """Return pinned native SPL primary RVBAR base for VER_REG[2:0]."""
    if isinstance(selector_low3, bool) or not isinstance(selector_low3, int):
        raise ValueError("selector_low3 must be an integer")
    if not 0 <= selector_low3 <= 7:
        raise ValueError("selector_low3 must be in the range 0..7")
    return 0x08100040 if selector_low3 == 2 else 0x09010040


def rvbar_selector_parity() -> dict[str, list[int]]:
    """Classify all VER_REG low-three-bit values using both pinned rules."""
    matching = []
    mismatching = []
    for value in range(8):
        if bl31_cpu_on_rvbar_base(value) == native_spl_primary_rvbar_base(value):
            matching.append(value)
        else:
            mismatching.append(value)
    return {"matching": matching, "mismatching": mismatching}


def decode_bl_target(pc: int, instruction: int) -> int:
    if (instruction & 0xfc000000) != 0x94000000:
        raise RuntimeError("expected AArch64 BL at 0x%08x" % pc)
    immediate = instruction & 0x03ffffff
    if immediate & (1 << 25):
        immediate -= 1 << 26
    return pc + (immediate << 2)

def decode_imm19_branch_target(pc: int, instruction: int) -> int:
    if (instruction & 0x7E000000) != 0x34000000:
        raise RuntimeError("instruction at 0x%08x is not CBZ/CBNZ" % pc)
    immediate = (instruction >> 5) & 0x7FFFF
    if immediate & (1 << 18):
        immediate -= 1 << 19
    return (pc + (immediate << 2)) & 0xFFFFFFFF


def decode_cond_branch_target(pc: int, instruction: int) -> int:
    if (instruction & 0xFF000010) != 0x54000000:
        raise RuntimeError("instruction at 0x%08x is not B.cond" % pc)
    immediate = (instruction >> 5) & 0x7FFFF
    if immediate & (1 << 18):
        immediate -= 1 << 19
    return (pc + (immediate << 2)) & 0xFFFFFFFF


def decode_test_branch_target(pc: int, instruction: int) -> int:
    # TBZ/TBNZ share this class mask; bit 24 distinguishes nonzero.
    if (instruction & 0x7E000000) != 0x36000000:
        raise RuntimeError("instruction at 0x%08x is not TBZ/TBNZ" % pc)
    immediate = (instruction >> 5) & 0x3FFF
    if immediate & (1 << 13):
        immediate -= 1 << 14
    return pc + (immediate << 2)


def decode_test_branch_bit(instruction: int) -> int:
    if (instruction & 0x7E000000) != 0x36000000:
        raise RuntimeError("instruction is not TBZ/TBNZ")
    return (instruction >> 19) & 0x1F


def decode_test_branch_nonzero(instruction: int) -> bool:
    if (instruction & 0x7E000000) != 0x36000000:
        raise RuntimeError("instruction is not TBZ/TBNZ")
    return bool(instruction & (1 << 24))


def decode_b_target(pc: int, instruction: int) -> int:
    if (instruction & 0xfc000000) != 0x14000000:
        raise RuntimeError("expected AArch64 B at 0x%08x" % pc)
    immediate = instruction & 0x03ffffff
    if immediate & (1 << 25):
        immediate -= 1 << 26
    return pc + (immediate << 2)

def render_disassembly(raw: bytes) -> str:
    try:
        from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
    except ImportError as exc:
        raise RuntimeError("Capstone is required for callback disassembly") from exc
    decoder = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    lines = [
        "# Matched BL31 PSCI/CCU callback windows",
        "Slot semantics are mapped only where table offsets, dispatcher callsites, embedded strings and behavior provide binary evidence.",
        "",
    ]
    for label, start, length in DISASSEMBLY_WINDOWS:
        offset = start - BASE
        if offset < 0 or offset + length > len(raw):
            raise RuntimeError("disassembly window outside monitor: %s" % label)
        lines.append("## %s [0x%08x, 0x%08x)" % (label, start, start + length))
        for insn in decoder.disasm(raw[offset:offset + length], start):
            operands = (" " + insn.op_str) if insn.op_str else ""
            lines.append("0x%08x: %-8s%s" % (insn.address, insn.mnemonic, operands))
        lines.append("")
    return "\n".join(lines) + "\n"

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--monitor", type=Path, required=True)
    parser.add_argument("--dtb", type=Path, required=True)
    parser.add_argument("--baseos-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    raw = args.monitor.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if len(raw) != SIZE or digest != SHA:
        raise RuntimeError("BL31 identity mismatch; refusing PSCI audit")

    for address, expected in WORDS.items():
        actual = read_word(raw, address)
        if actual != expected:
            raise RuntimeError(
                "instruction mismatch at 0x%08x: got 0x%08x expected 0x%08x"
                % (address, actual, expected)
            )

    offset = TABLE - BASE
    table = list(struct.unpack_from("<9Q", raw, offset))
    if table != EXPECTED_TABLE:
        raise RuntimeError("platform ops table changed: %s" %
                           [hex(value) for value in table])
    if 0x4801b684 - BASE < len(raw):
        raise RuntimeError("TWI slave-address global unexpectedly overlaps monitor payload")

    twi_script = Path(__file__).with_name("audit-rg34xx-bl31-twi-relocation.py")
    twi_spec = importlib.util.spec_from_file_location("rg34xx_twi_relocation", twi_script)
    if twi_spec is None or twi_spec.loader is None:
        raise RuntimeError("cannot load matched TOC1 FDT parser")
    twi_module = importlib.util.module_from_spec(twi_spec)
    twi_spec.loader.exec_module(twi_module)
    dtb_raw = args.dtb.read_bytes()
    dtb_digest = hashlib.sha256(dtb_raw).hexdigest()
    if len(dtb_raw) != twi_module.DTB_SIZE or dtb_digest != twi_module.DTB_SHA256:
        raise RuntimeError("original TOC1 DTB identity mismatch; refusing PMU/TWI provenance audit")
    pmu_bus = twi_module.derive_pmu_bus_config(dtb_raw)
    if raw[0x163ee:0x163f3] != b"pmu0\0" or raw[0x16417:0x1641b] != b"reg\0":
        raise RuntimeError("matched BL31 PMU alias/reg property keys changed")
    if pmu_bus["pmu_slave_address"] != 0x34:
        raise RuntimeError("TOC1 pmu0/reg no longer resolves to PMU address 0x34")
    if pmu_bus["controller_base"] != 0x07081400 or pmu_bus["controller_device_type"] != "twi5":
        raise RuntimeError("TOC1 pmu0 parent no longer resolves to R-TWI0 at 0x07081400")
    if pmu_bus["pmu_path"] != "/soc@03000000/twi@0x07081400/pmu":
        raise RuntimeError("TOC1 pmu0 alias path changed")
    if len(table) != len(OPS_MEMBER_NAMES):
        raise RuntimeError("legacy PSCI platform-ops member count changed")
    if table[8] != 0x48002544:
        raise RuntimeError("get_sys_suspend_power_state slot 8 pointer changed")

    # The AArch64 fast-call dispatcher routes PSCI_AFFINITY_INFO (0xc4000004)
    # through fast-table index 3 to 0x48009980 -> 0x480097e0. That handler
    # calls the CPU-state helper through a branch trampoline at 0x480029b8.
    affinity_index = (PSCI_AFFINITY_INFO_AARCH64 + 0x3BFFFFFF) & 0xFFFFFFFF
    if affinity_index != PSCI_AFFINITY_INFO_FAST_TABLE_INDEX:
        raise RuntimeError("PSCI_AFFINITY_INFO fast-table index changed")
    affinity_table_offset = PSCI_AFFINITY_INFO_FAST_TABLE - BASE
    if raw[affinity_table_offset + affinity_index] != 0x04:
        raise RuntimeError("PSCI_AFFINITY_INFO fast-table byte changed")
    if decode_bl_target(PSCI_AFFINITY_INFO_DISPATCH_ENTRY,
                        read_word(raw, PSCI_AFFINITY_INFO_DISPATCH_ENTRY)) != PSCI_AFFINITY_INFO_HANDLER:
        raise RuntimeError("PSCI_AFFINITY_INFO dispatch target changed")
    if decode_bl_target(0x48009830, read_word(raw, 0x48009830)) != 0x480029B8:
        raise RuntimeError("PSCI_AFFINITY_INFO CPU-state helper call changed")
    handler_argument_words = {
        0x480098B0: 0x2A0003E4,  # copy function ID to w4
        0x480098B4: 0xAA0103E0,  # move SMC X1 target affinity to handler X0
        0x480098B8: 0xAA0203E1,  # move SMC X2 lowest affinity level to handler X1
        0x480098BC: 0xAA0303E2,
        0x4800982C: 0x53001E80,  # extract target MPIDR Aff0 to w0
    }
    for address, expected in handler_argument_words.items():
        if read_word(raw, address) != expected:
            raise RuntimeError("PSCI_AFFINITY_INFO handler argument flow changed at 0x%08x" % address)
    if decode_b_target(0x480029B8, read_word(raw, 0x480029B8)) != PSCI_AFFINITY_INFO_CPU_STATE_HELPER:
        raise RuntimeError("PSCI_AFFINITY_INFO CPU-state helper trampoline changed")
    affinity_cpu_state_register_sites = {
        0x48002ED0: 0xB9400061,  # load C0_CPU_STATUS at 0x09010080
        0x48002EFC: 0xB9400061,  # load DBG_REG0 at 0x090100c0
        0x48002F04: 0xB9000061,  # write DBG_REG0
        0x48002F20: 0xB9400023,  # load C0_RST_CTRL at 0x09010000
        0x48002F28: 0xB9000020,  # write C0_RST_CTRL
        0x48002F10: 0xB9400061,  # read AON clamp-side register
        0x48002F18: 0xB9000061,  # write AON clamp-side register
        0x48002F30: 0x52880300,  # start of auxiliary per-core address calculation
        0x48002F40: 0xB9400060,  # read 0x09010060 + 4*core
        0x48002F48: 0xB9000060,  # write 0x09010060 + 4*core
        0x48002F58: 0xB9400001,  # read 0x07000470 + 4*core
        0x48002F5C: 0x321F0021,  # set bit1 in the per-core AON word
        0x48002F60: 0xB9000001,  # write 0x07000470 + 4*core
        0x48002F64: 0xB9400060,  # second read of 0x09010060 + 4*core
        0x48002F6C: 0xB9000060,  # set bit0 in 0x09010060 + 4*core
        0x48002F80: 0xB9400001,  # read 0x70000450 + 4*core
        0x48002F90: 0xB9000001,  # conditional write 0x70000450 + 4*core
    }
    for address, expected in affinity_cpu_state_register_sites.items():
        if read_word(raw, address) != expected:
            raise RuntimeError("PSCI_AFFINITY_INFO CPUCFG helper changed at 0x%08x" % address)
    # DMA-controller IRQ programming is performed by PSCI power callbacks.
    # The DMA base is passed interprocedurally in w0; these helpers target the
    # DMA_IRQ_EN words, not the channel ENABLE/LLI registers.
    dma_pm_call_targets = {
        0x48002670: 0x48002A04,  # pwr_domain_off -> DMA IRQ_EN(0) RMW
        0x480028AC: 0x48002A04,  # pwr_domain_suspend -> DMA IRQ_EN(0) RMW
        0x480026A8: 0x480029E8,  # pwr_domain_on_finish -> IRQ_EN(1/0) restore
        0x480026F0: 0x48002BD0,  # pwr_domain_suspend_finish -> DMA/SoC resume init
        0x48002BE0: 0x48002B24,  # resume init -> DMA IRQ_EN(0) clear + SoC setup
    }
    for call_pc, target in dma_pm_call_targets.items():
        if decode_bl_target(call_pc, read_word(raw, call_pc)) != target:
            raise RuntimeError("PSCI DMA PM helper call changed at 0x%08x" % call_pc)
    dma_base_materializers = {
        0x48002668: 0x52840000, 0x4800266C: 0x72A06040,
        0x480028A4: 0x52840000, 0x480028A8: 0x72A06040,
        0x480026A0: 0x52840000, 0x480026A4: 0x72A06040,
        0x48002BD4: 0x52840000, 0x48002BD8: 0x72A06040,
    }
    for address, expected in dma_base_materializers.items():
        if read_word(raw, address) != expected:
            raise RuntimeError("DMA controller base materialization changed at 0x%08x" % address)
    if decode_cond_branch_target(0x480028A0, read_word(raw, 0x480028A0)) != 0x480028C4:
        raise RuntimeError("pwr_domain_suspend DMA IRQ path state gate changed")
    if decode_cond_branch_target(0x48002664, read_word(raw, 0x48002664)) != 0x48002674:
        raise RuntimeError("pwr_domain_off DMA IRQ path error gate changed")
    if decode_cond_branch_target(0x48002698, read_word(raw, 0x48002698)) != 0x480026B8:
        raise RuntimeError("pwr_domain_on_finish DMA IRQ path error gate changed")
    if decode_cond_branch_target(0x480026E4, read_word(raw, 0x480026E4)) != 0x4800285C:
        raise RuntimeError("pwr_domain_suspend_finish state gate changed")
    if decode_imm19_branch_target(0x480026EC, read_word(raw, 0x480026EC)) != 0x4800285C:
        raise RuntimeError("pwr_domain_suspend_finish core0 gate changed")
    if decode_b_target(0x48002BF0, read_word(raw, 0x48002BF0)) != 0x48002A1C:
        raise RuntimeError("suspend resume SoC setup tail branch changed")
    dma_pm_words = {
        0x48002A08: 0xB9400001,  # ldr w1,[x0] => DMA_IRQ_EN(0)
        0x48002A0C: 0x121E7421,  # and w1,w1,#0xfffffffc
        0x48002A10: 0x321B0C21,  # orr w1,w1,#0x1e0
        0x48002A14: 0xB9000001,  # str w1,[x0] => DMA_IRQ_EN(0)
        0x480029E8: 0x11001001,  # add w1,w0,#4 => DMA_IRQ_EN(1)
        0x480029F4: 0xB9000022,  # write 0xff to DMA_IRQ_EN(1)
        0x480029F8: 0x52803D21,  # mov w1,#0x1e9
        0x480029FC: 0xB9000001,  # write 0x1e9 to DMA_IRQ_EN(0)
        0x48002B38: 0xB900003F,  # transient write 0 to DMA_IRQ_EN(0)
        0x48002B48: 0x529FFFE2,  # mov w2,#0xffff for 0x03001100
        0x48002B4C: 0xB9000002,  # store 0xffff to 0x03001100
        0x48002B80: 0xD2840080,  # construct DMA_IRQ_EN(1) address
        0x48002B84: 0xF2A06040,
        0x48002B8C: 0xB9000002,  # write 0xf0 to DMA_IRQ_EN(1)
        0x48002B94: 0xB9000020,  # write 0x0b to DMA_IRQ_EN(0)
        0x48002B98: 0xD65F03C0,  # resume IRQ reset helper return
    }
    for address, expected in dma_pm_words.items():
        if read_word(raw, address) != expected:
            raise RuntimeError("PSCI DMA IRQ instruction changed at 0x%08x" % address)
    dma_pm_info = {
        "controller_base": "0x%08x" % DMA_CONTROLLER_BASE,
        "family_register_contract": {
            "DMA_IRQ_EN(x)": "base + 0x000 + 4*x (interrupt enable register)",
            "DMA_ENABLE(channel)": "base + 0x100 + 0x40*channel (channel enable register)",
            "DMA_LLI_ADDR(channel)": "base + 0x108 + 0x40*channel (descriptor address register)",
            "family_source": "qiaoweibiao/T507_Kernel@98fcc7d3f112e51b0edfb71536da89cb2115106f:drivers/dma/sunxi-dma.c; CONFIG_ARCH_SUN50IW9 branch",
            "source_scope": "H700-family reference; not a byte-identical source match for the stock RG34XX kernel",
        },
        "callbacks": {
            "slot2_pwr_domain_off": {"entry": "0x4800264c", "helper_call_pc": "0x48002670", "helper": "0x48002a04", "condition": "common off helper result != -35"},
            "slot3_pwr_domain_suspend": {"entry": "0x48002878", "helper_call_pc": "0x480028ac", "helper": "0x48002a04", "condition": "affinity level matches and target state != 2"},
            "slot4_pwr_domain_on_finish": {"entry": "0x48002680", "helper_call_pc": "0x480026a8", "helper": "0x480029e8", "condition": "common on-finish helper result != -35"},
            "slot5_pwr_domain_suspend_finish": {"entry": "0x480026c4", "helper_call_pc": "0x480026f0", "helper": "0x48002bd0", "condition": "target state == 2 and Aff0 == 0"},
        },
        "writes": {
            "0x48002a04": {"target": "DMA_IRQ_EN(0)", "address": "0x%08x" % DMA_IRQ_EN0, "sequence": "read old; AND 0xfffffffc; OR 0x1e0; write back"},
            "0x480029e8": {"targets": ["DMA_IRQ_EN(1)", "DMA_IRQ_EN(0)"], "addresses": ["0x%08x" % DMA_IRQ_EN1, "0x%08x" % DMA_IRQ_EN0], "values": ["0xff", "0x1e9"]},
            "0x48002b24": {"sequence": [{"target": "DMA_IRQ_EN(0)", "address": "0x%08x" % DMA_IRQ_EN0, "value": "0", "effect": "transient initial clear"}, {"target": "DMA_IRQ_EN(1)", "address": "0x%08x" % DMA_IRQ_EN1, "value": "0xf0"}, {"target": "DMA_IRQ_EN(0)", "address": "0x%08x" % DMA_IRQ_EN0, "value": "0x0b", "effect": "final write"}]},
            "0x48002b24_other_writes": {"addresses": ["0x03001180", "0x03001100", "0x03001400..0x0300141c"], "note": "adjacent SoC control/clock-window writes; not classified as DMA registers here"},
        },
        "channel_registers": {
            "DMA_ENABLE": "no access observed in the pinned callback/helper windows",
            "DMA_LLI_ADDR": "no access observed in the pinned callback/helper windows",
            "interpretation": "These traced PM paths modify DMA interrupt-enable words only; the suspend-finish helper transiently clears IRQ_EN0 and later writes 0x0b. They do not show an LLI submission or channel START write.",
        },
        "limits": [
            "The whole-image scanner did not propagate the caller-supplied DMA base through these helper calls; its zero channel-address count did not include these dynamic-base IRQ_EN accesses.",
            "The family driver defines offsets 0x000/0x004 as IRQ enable registers; exact target silicon bit semantics and masks 0x1e0/0x1e9/0xf0/0x0b are not independently qualified for this monitor.",
            "No DMA transfer, descriptor ownership, BL33-extent access, or callback invocation during initial handoff is established.",
        ],
    }

    suspend_level_table = list(struct.unpack_from(
        "<3Q", raw, SUSPEND_LEVEL_TABLE - BASE
    ))
    if suspend_level_table != list(SUSPEND_LEVEL_CALLBACKS):
        raise RuntimeError("PSCI suspend affinity-level callback map changed")

    pmu_reg_calls = {
        0x48001de0: 0x48000b98, 0x48001dfc: 0x48000e60,
        0x48000e74: 0x48000974, 0x48001e0c: 0x48000b98,
        0x48001e1c: 0x48000cb8, 0x48001e3c: 0x48000f18,
        0x48000f30: 0x48000974, 0x48000f64: 0x48000508,
        0x48001e50: 0x48001024,
        0x48001ed0: 0x48001db8, 0x48001f08: 0x48001db8,
        0x480020e4: 0x48001db8,
    }
    for call_pc, target in pmu_reg_calls.items():
        if decode_bl_target(call_pc, read_word(raw, call_pc)) != target:
            raise RuntimeError("PSCI PMU FDT discovery call changed at 0x%08x" % call_pc)
    if decode_bl_target(0x48009dec, read_word(raw, 0x48009dec)) != 0x480029bc:
        raise RuntimeError("platform ops registration call changed")
    suspend_dispatch_words = {
        0x48008a18: 0x71000a9f,  # afflvl2 wrapper checks affinity level 2
        0x48008a84: 0xf9400c26,  # platform ops +0x18
        0x48008a90: 0xd63f00c0,  # call affinst_suspend
        0x48008ad0: 0x7100069f,  # afflvl1 wrapper checks affinity level 1
        0x48008b34: 0xf9400c26,
        0x48008b40: 0xd63f00c0,
        0x48008c20: 0xf9400c36,  # afflvl0 wrapper platform ops +0x18
        0x48008c54: 0xd63f02c0,
        0x48008e4c: 0xf0000077,  # callback table base page
        0x48008e54: 0x9135c2f7,  # callback table +0xd70
        0x48008e64: 0x0b160281,  # current level = start + index
        0x48008e68: 0x6b0102bf,  # compare current level with end
        0x48008e70: 0xf8767b60,  # state record for current level
        0x48008e74: 0xb4000100,  # skip null state record
        0x48008e78: 0xf861dae4,  # callback_table[current_affinity]
        0x48008e88: 0xd63f0080,  # indirect wrapper call
        0x48008e94: 0x910006d6,  # increment index
        0x48008e98: 0x17fffff3,  # loop
        0x4800299c: 0x12800060,  # affinst_suspend returns -4 after save path
        0x48009768: 0x3100101f,  # compare return against -4
        0x48009770: 0x54000081,  # branch if not equal
        0x48009774: 0x97ffe0a4,  # -4 path -> 0x48001a04
    }
    for address, expected in suspend_dispatch_words.items():
        actual = read_word(raw, address)
        if actual != expected:
            raise RuntimeError(
                "SYSTEM_SUSPEND transition mismatch at 0x%08x: got 0x%08x expected 0x%08x"
                % (address, actual, expected)
            )
    if decode_bl_target(0x48009774, read_word(raw, 0x48009774)) != 0x48001a04:
        raise RuntimeError("SYSTEM_SUSPEND -4 power-entry target changed")
    copy_length = SRAM_SUSPEND_COPY_END - SRAM_SUSPEND_COPY_SOURCE
    mapped_entry = SRAM_SUSPEND_COPY_DEST + (
        SRAM_SUSPEND_ENTRY_SOURCE - SRAM_SUSPEND_COPY_SOURCE
    )
    mapped_stack_setup = SRAM_SUSPEND_COPY_DEST + (
        SRAM_SUSPEND_STACK_SETUP_SOURCE - SRAM_SUSPEND_COPY_SOURCE
    )
    scratch_start = SRAM_SUSPEND_COPY_DEST + (
        SRAM_SUSPEND_SCRATCH_SOURCE_START - SRAM_SUSPEND_COPY_SOURCE
    )
    scratch_end_exclusive = SRAM_SUSPEND_COPY_DEST + (
        SRAM_SUSPEND_SCRATCH_SOURCE_LAST - SRAM_SUSPEND_COPY_SOURCE
    ) + 1
    if copy_length != 0x9410:
        raise RuntimeError("SRAM standby image copy length changed")
    if mapped_entry != SRAM_SUSPEND_ENTRY:
        raise RuntimeError("SRAM standby entry/source mapping changed")
    if mapped_stack_setup != 0x27e80:
        raise RuntimeError("SRAM standby stack-setup mapping changed")
    if (scratch_start, scratch_end_exclusive) != (0x291f0, 0x29349):
        raise RuntimeError("relocated SRAM scratch/BSS range changed")
    copy_calls = (
        (0x48001a2c, 0x4800aa80),
        (0x48001a48, 0x4800aa80),
        (0x48001aa8, 0x4800aa80),
        (0x48001b10, 0x4800aa80),
        (0x48001b30, 0x4800aa80),
    )
    for call_pc, target in copy_calls:
        if decode_bl_target(call_pc, read_word(raw, call_pc)) != target:
            raise RuntimeError("SRAM image/context memcpy target changed at 0x%08x" % call_pc)
    copy_instruction_words = {
        0x48001a08: 0xf0000041,  # ADRP source page
        0x48001a0c: 0x900000a2,  # ADRP source end page
        0x48001a10: 0x91088021,  # source +0x220
        0x48001a14: 0x9118c042,  # end +0x630
        0x48001a1c: 0xcb010042,  # end - source
        0x48001a20: 0xd2a00040,  # destination 0x20000
        0x48001a28: 0xd2a00053,  # retained SRAM base
        0x48001a34: 0xf00001c1,  # auxiliary source page 0x4803c000
        0x48001a38: 0xd2801000,  # copy size 0x80 low bits
        0x48001a3c: 0x912e4021,  # source +0xb90
        0x48001a40: 0xd2800602,  # copy length 0x30
        0x48001a44: 0xf2a00040,  # destination 0x20080
        0x48001a90: 0xd2800601,  # header source offset 0x30
        0x48001a94: 0xd2801002,  # copy length 0x80
        0x48001a98: 0xb9436a80,  # context global
        0x48001a9c: 0xf2a90001,  # source base 0x48000000
        0x48001aa4: 0xaa1303e0,  # destination retained x19=0x20000
        0x48001aac: 0xd2802081,  # RTC/entry address offset setup
        0x48001ab4: 0xf2a0e001,  # 0x07000104
        0x48001b00: 0xd2802680,  # conditional destination 0x20134
        0x48001b04: 0x910e0021,  # conditional source +0x380
        0x48001b08: 0xd2801002,  # conditional copy length 0x80
        0x48001b0c: 0xf2a00040,  # destination high half
        0x48001b18: 0xd00000c1,  # second conditional data source
        0x48001b1c: 0x910c2021,  # source +0x308
        0x48001b20: 0xd2800c02,  # second conditional copy length 0x60
        0x48001b28: 0xd2801a80,  # destination low 0xd4
        0x48001b2c: 0xf2a00040,  # destination high half
    }
    for address, expected in copy_instruction_words.items():
        if read_word(raw, address) != expected:
            raise RuntimeError("SRAM copy/context instruction changed at 0x%08x" % address)
    if read_word(raw, 0x48001a54) != 0xb900c660:
        raise RuntimeError("saved BL31 wake-return address store changed")
    if decode_bl_target(0x4800c3fc, read_word(raw, 0x4800c3fc)) != 0x480140a0:
        raise RuntimeError("relocated SRAM stack-setup call changed")
    if decode_bl_target(0x4800c400, read_word(raw, 0x4800c400)) != 0x4800c418:
        raise RuntimeError("relocated SRAM RTC/context setup call changed")
    if decode_bl_target(0x4800c404, read_word(raw, 0x4800c404)) != 0x4800c4d0:
        raise RuntimeError("relocated SRAM powerdown helper call changed")
    if decode_bl_target(0x4800c408, read_word(raw, 0x4800c408)) != 0x4800c618:
        raise RuntimeError("relocated SRAM final standby helper call changed")
    stack_literal = struct.unpack_from("<Q", raw, SRAM_SUSPEND_STACK_SETUP_SOURCE - BASE + 0x10)[0]
    if stack_literal != SRAM_SUSPEND_STACK_TOP:
        raise RuntimeError("relocated SRAM stack-top literal changed")
    if decode_bl_target(0x4800c53c, read_word(raw, 0x4800c53c)) != 0x48013df0:
        raise RuntimeError("SRAM secondary WFI path helper changed")
    if decode_bl_target(0x4800c568, read_word(raw, 0x4800c568)) != 0x48013ee8:
        raise RuntimeError("SRAM WFI return-check helper changed")

    # Decode the exact runtime sleep-mode selector; values are read from the
    # BL31 context but are intentionally not sampled from hardware here.
    flags_branch = read_word(raw, 0x4800c4ec)
    if decode_test_branch_target(0x4800c4ec, flags_branch) != 0x4800c530:
        raise RuntimeError("sleep flags bit0 dispatch branch changed")
    if decode_test_branch_bit(flags_branch) != 0 or decode_test_branch_nonzero(flags_branch):
        raise RuntimeError("sleep flags first dispatch is no longer TBZ bit0")
    if decode_imm19_branch_target(0x4800c4f4, read_word(raw, 0x4800c4f4)) != 0x4800c600:
        raise RuntimeError("context+0xc8 nonzero branch changed")
    second_flags_branch = read_word(raw, 0x4800c530)
    if decode_test_branch_target(0x4800c530, second_flags_branch) != 0x4800c580:
        raise RuntimeError("sleep flags bit1 RTC soft-entry branch changed")
    if decode_test_branch_bit(second_flags_branch) != 1 or not decode_test_branch_nonzero(second_flags_branch):
        raise RuntimeError("sleep flags second dispatch is no longer TBNZ bit1")
    if decode_imm19_branch_target(0x4800c56c, read_word(raw, 0x4800c56c)) != 0x4800c540:
        raise RuntimeError("wake polling zero-result loop changed")
    if decode_b_target(0x4800c5fc, read_word(raw, 0x4800c5fc)) != 0x48012670:
        raise RuntimeError("RTC soft-entry continuation changed")
    if decode_b_target(0x4800c610, read_word(raw, 0x4800c610)) != 0x48014078:
        raise RuntimeError("context+0xc8 counted-delay loop target changed")

    # RTC soft-entry TWI-style master: static checks only, no target transaction.
    if decode_bl_target(0x480129f8, read_word(raw, 0x480129f8)) != 0x48013ac8:
        raise RuntimeError("RTC soft-entry TWI initializer edge changed")
    if decode_bl_target(0x48013bac, read_word(raw, 0x48013bac)) != 0x48013a48:
        raise RuntimeError("TWI transfer bus-idle helper edge changed")
    if decode_bl_target(0x48012380, read_word(raw, 0x48012380)) != 0x480137c8:
        raise RuntimeError("RTC GP_DATA2 timer helper edge changed")
    twi_words = {
        0x48013be8: 0x321b0042, 0x48013c04: 0x361fffa2,
        0x48013c1c: 0x531f78a5, 0x48013c2c: 0xb9000824,
        0x48013c64: 0xb9000827, 0x48013c98: 0x7100a01f,
        0x48013cc0: 0x710004df,
        0x480122a0: 0xb90002c2, 0x48012338: 0xb90002c3,
        0x48012354: 0xb90002c3, 0x48012370: 0xb90002c3,
        0x4801238c: 0xb90002c0,
        0x480137f0: 0x9bc37c23, 0x4801381c: 0xb9000043,
        0x48013824: 0xb9000024,
    }
    for address, expected in twi_words.items():
        if read_word(raw, address) != expected:
            raise RuntimeError("RTC soft-entry TWI instruction changed at 0x%08x" % address)
    if decode_test_branch_target(0x48013c04, read_word(raw, 0x48013c04)) != 0x48013bf8:
        raise RuntimeError("TWI INT_FLAG poll target changed")
    if decode_test_branch_bit(read_word(raw, 0x48013c04)) != 3:
        raise RuntimeError("TWI INT_FLAG bit changed")
    if decode_test_branch_nonzero(read_word(raw, 0x48013c04)):
        raise RuntimeError("TWI INT_FLAG wait is no longer TBZ")
    if decode_bl_target(0x480126a0, read_word(raw, 0x480126a0)) != 0x48012070:
        raise RuntimeError("RTC soft-entry context-dispatch helper call changed")
    if decode_b_target(0x480126a4, read_word(raw, 0x480126a4)) != 0x480126a4:
        raise RuntimeError("RTC soft-entry post-dispatch fail-stop loop changed")
    # The H616 reference manual names 0x03001500 CPUX_AXI_CFG_REG,
    # with CLK_SRC_SEL at bits 26:24. This image modifies only bits 25:24.
    cpux_axi_reg = (0x300 << 16) | 0x1500
    if cpux_axi_reg != 0x03001500:
        raise RuntimeError("CPUX_AXI_CFG_REG address construction changed")
    cpux_clock_words = {
        0x4800c460: 0xd282a002,  # mov x2, #0x1500
        0x4800c468: 0xf2a06002,  # movk x2, #0x300, lsl #16
        0x4800c470: 0xb9400041,  # ldr w1, [x2]
        0x4800c474: 0x12067421,  # and w1, w1, #0xfcffffff
        0x4800c478: 0xb9000041,  # str w1, [x2]
        0x4800c47c: 0x940016df,  # bl 0x48011ff8
        0x4800c680: 0xd282a002,  # mov x2, #0x1500
        0x4800c684: 0xf2a06002,  # movk x2, #0x300, lsl #16
        0x4800c690: 0xb9400041,  # ldr w1, [x2]
        0x4800c694: 0x32080421,  # orr w1, w1, #0x03000000
        0x4800c698: 0xb9000041,  # str w1, [x2]
        0x4800c69c: 0x94001657,  # bl 0x48011ff8
        0x4800c6a8: 0xd63f02c0,  # blr x22, RTC-saved resume PC
    }
    for address, expected in cpux_clock_words.items():
        if read_word(raw, address) != expected:
            raise RuntimeError("CPUX_AXI clock switch instruction changed at 0x%08x" % address)
    # Clock/context save path: CCU fields, PLL_CPUX factors and opaque AON tag.
    suspend_clock_save_words = {
        0x48011bb0: 0xf2a06005, 0x48011bc4: 0xb94000a7,
        0x48011bd4: 0x0a0100e1, 0x48011be0: 0xb9041441,
        0x48011c28: 0x528063e2, 0x48011c2c: 0x72a06002,
        0x48011c54: 0x12067463, 0x48011c5c: 0x32080063,
        0x48011c64: 0xb9000103, 0x48011c68: 0xd2804888,
        0x48011c6c: 0xf2a0e028, 0x48011c70: 0x52b4e003,
        0x48011c90: 0xb94000a1, 0x48011c94: 0x12067421,
        0x48011c98: 0x32080021, 0x48011c9c: 0xb90000a1,
        0x48011ca8: 0x0a040021, 0x48011cac: 0x120078a5,
        0x48011cb0: 0xb9000045, 0x48011cb4: 0xb9001c01,
        0x48011cbc: 0x12027800, 0x48011cc0: 0xb9000040,
        0x48011cc4: 0xb9400100, 0x48011cc8: 0x12005c00,
        0x48011ccc: 0x2a030000, 0x48011cd0: 0xb9000100,
        0x48011d88: 0xd282a205, 0x48011da8: 0x12067421,
        0x48011dac: 0x32070021, 0x48011db0: 0xb90000a1,
        0x48011dd8: 0x32010021, 0x48011ddc: 0xb9000041,
        0x48011de4: 0x121e7821, 0x48011de8: 0xb9000041,
        0x48011df0: 0x17ffffc0,
    }
    for address, expected in suspend_clock_save_words.items():
        if read_word(raw, address) != expected:
            raise RuntimeError("suspend clock-save instruction changed at 0x%08x" % address)
    if decode_bl_target(0x48011d2c, read_word(raw, 0x48011d2c)) != 0x48013620:
        raise RuntimeError("suspend GPIO configuration call A changed")
    if decode_bl_target(0x48011d6c, read_word(raw, 0x48011d6c)) != 0x48013620:
        raise RuntimeError("suspend GPIO configuration call B changed")
    # Resume path restores PLL factor bits, enables it and polls LOCK bit28.
    pll_resume_words = {
        0x48011e10: 0x9400089a,
        0x48011e48: 0x12027884,
        0x48011e54: 0x0a030083, 0x48011e58: 0x2a020062,
        0x48011e5c: 0xb9000002, 0x48011e64: 0x32010042,
        0x48011e68: 0xb9000002, 0x48011e70: 0x32030042,
        0x48011e74: 0xb9000002, 0x48011e78: 0xb9400020,
        0x48011e7c: 0x36e7ffe0, 0x48011e94: 0x52800280,
        0x48011ec0: 0x9400004e,
    }
    for address, expected in pll_resume_words.items():
        if read_word(raw, address) != expected:
            raise RuntimeError("PLL resume instruction changed at 0x%08x" % address)
    if decode_bl_target(0x48011e10, read_word(raw, 0x48011e10)) != 0x48014078:
        raise RuntimeError("PLL resume pre-delay target changed")
    # The OEM mode==2 branch selects the low-power mux encoding and edits RTC XO_CTRL.
    mode2_address_words = {
        0x48011d88: 0xd282a205,  # x5 = 0x1510
        0x48011d8c: 0xd2a0e024,  # x4 = 0x07010000
        0x48011d90: 0xf2a06005,  # x5 = 0x03001510
        0x48011d94: 0xd2800203,  # x3 = 0x10
        0x48011d98: 0xf2a0e023,  # x3 = 0x07010010
        0x48011d9c: 0xd2802c02,  # x2 = 0x160
        0x48011da0: 0xf2a0e002,  # x2 = 0x07000160
        0x48011da4: 0xb94000a1,
        0x48011da8: 0x12067421, 0x48011dac: 0x32070021,
        0x48011db0: 0xb90000a1,  # CPUX_AXI[25:24] = 10
        0x48011db4: 0xb9400081,
        0x48011db8: 0x12067421, 0x48011dbc: 0x32070021,
        0x48011dc0: 0xb9000081,  # R_PRCM+0x000[25:24] = 10
        0x48011dc4: 0xb9400061,
        0x48011dc8: 0x12067421, 0x48011dcc: 0x32070021,
        0x48011dd0: 0xb9000061,  # R_PRCM+0x010[25:24] = 10
        0x48011dd4: 0xb9400041,
        0x48011dd8: 0x32010021,  # XO_CTRL bit31 set
        0x48011ddc: 0xb9000041,
        0x48011de0: 0xb9400041,
        0x48011de4: 0x121e7821,  # XO_CTRL bit1 clear
        0x48011de8: 0xb9000041,
    }
    for address, expected in mode2_address_words.items():
        if read_word(raw, address) != expected:
            raise RuntimeError("standby mode-2 clock/XO instruction changed at 0x%08x" % address)
    if ((0x300 << 16) | 0x1510) != 0x03001510:
        raise RuntimeError("CPUX/PSI bus-clock register address decode changed")
    if ((0x701 << 16) | 0x10) != 0x07010010:
        raise RuntimeError("R_PRCM+0x010 register address decode changed")
    if ((0x700 << 16) | 0x160) != 0x07000160:
        raise RuntimeError("RTC XO_CTRL register address decode changed")
    # Cross-referenced same-family register labels: R_PRCM +0x244 PLL LDO key;
    # RTC +0x160 XO_CTRL. These names are not an OEM source-provenance claim.
    aon_key_address = (0x701 << 16) | 0x244
    if aon_key_address != 0x07010244:
        raise RuntimeError("R_PRCM PLL LDO key address decode changed")
    if read_word(raw, 0x48011c70) != 0x52b4e003:
        raise RuntimeError("PLL LDO key high-byte immediate changed")
    if read_word(raw, 0x48011c80) != 0x12067421 or read_word(raw, 0x48011c88) != 0x32080021:
        raise RuntimeError("PLL LDO key high-byte merge changed")
    if decode_bl_target(0x48011ec0, read_word(raw, 0x48011ec0)) != 0x48011ff8:
        raise RuntimeError("PLL resume settle-delay target changed")
    if decode_bl_target(0x48011ec0, read_word(raw, 0x48011ec0)) != 0x48011ff8:
        raise RuntimeError("PLL resume settle-delay target changed")
    # H616-compatible GICD_ISPENDR, IR FIFO/status and GPIO pin helpers.
    wake_source_words = {
        0x48013194: 0xd2824003, 0x4801319c: 0xf2a06043,
        0x480131a0: 0x531e7401, 0x480131a4: 0x52800022,
        0x480131a8: 0x1ac42040, 0x480131ac: 0xb8614861,
        0x480131b0: 0x0a010000, 0x480131b4: 0xd65f03c0,
        0x480131c8: 0xf2a0e089, 0x480131cc: 0xf2a0e086,
        0x480131d8: 0xb9400128, 0x480131dc: 0x12001d05,
        0x480131e0: 0xd3483901, 0x480131e4: 0xb9000125,
        0x48013200: 0xb94000c4, 0x4801320c: 0x39001024,
        0x48013598: 0x51010442, 0x480135a4: 0x5100c060,
        0x480135b4: 0x2a024000, 0x480135d8: 0x53107c01,
        0x480135e0: 0x7100283f, 0x480135f0: 0x72a06002,
        0x480135f8: 0x1a843042, 0x48013600: 0x531e7421,
        0x48013608: 0x0b020021, 0x4801360c: 0xb9400021,
        0x48013610: 0x6a01001f, 0x48013614: 0x1a9f07e0,
        0x48013654: 0x53107c26, 0x48013660: 0x72a06003,
        0x48013668: 0x710028df, 0x48013674: 0x1a883068,
        0x4801367c: 0x531e7444, 0x480136c4: 0x0a250085,
        0x480136d4: 0xb90000e5, 0x480136dc: 0xb9401007,
        0x480136f4: 0xb9000044, 0x48013714: 0xb90000c2,
        0x48013724: 0xb9000060,
    }
    for address, expected in wake_source_words.items():
        if read_word(raw, address) != expected:
            raise RuntimeError("wake-source helper instruction changed at 0x%08x" % address)
    wake_call_edges = {
        0x48013e88: 0x48013620, 0x48013ec8: 0x48013620,
        0x48013f14: 0x480131b8, 0x48013f48: 0x48013588,
        0x48013f54: 0x480135d8, 0x48013f8c: 0x48013588,
        0x48013f94: 0x480135d8, 0x48013fe4: 0x48013190,
        0x48014050: 0x480131b8,
    }
    for call_pc, expected_target in wake_call_edges.items():
        if decode_bl_target(call_pc, read_word(raw, call_pc)) != expected_target:
            raise RuntimeError("wake-source helper call target changed at 0x%08x" % call_pc)
    if decode_bl_target(0x4800c47c, read_word(raw, 0x4800c47c)) != 0x48011ff8:
        raise RuntimeError("CPUX_AXI standby transition helper changed")
    if decode_bl_target(0x4800c69c, read_word(raw, 0x4800c69c)) != 0x48011ff8:
        raise RuntimeError("CPUX_AXI resume transition helper changed")
    wait_loop_words = {
        0x48011ff8: 0x531e7400,  # lsl w0, w0, #2
        0x48011ffc: 0x1400081f,  # b 0x48014078
        0x48014078: 0xf1000400,  # subs x0, x0, #1
        0x4801407c: 0x54ffffe8,  # b.hi 0x48014078
        0x48014080: 0xd65f03c0,  # ret
    }
    for address, expected in wait_loop_words.items():
        if read_word(raw, address) != expected:
            raise RuntimeError("CPUX_AXI wait-loop instruction changed at 0x%08x" % address)
    if decode_b_target(0x48011ffc, read_word(raw, 0x48011ffc)) != 0x48014078:
        raise RuntimeError("CPUX_AXI wait wrapper target changed")
    if decode_cond_branch_target(0x4801407c, read_word(raw, 0x4801407c)) != 0x48014078:
        raise RuntimeError("CPUX_AXI wait loop branch target changed")
    if read_word(raw, 0x4800c464) != 0x52800140:
        raise RuntimeError("CPUX_AXI standby wait argument changed")
    if read_word(raw, 0x4800c688) != 0x52800140:
        raise RuntimeError("CPUX_AXI resume wait argument changed")
    if (0xfcffffff & 0x03000000) != 0:
        raise RuntimeError("CPUX_AXI clear-mask bit range changed")
    if (0x03000000 & 0x04000000) != 0:
        raise RuntimeError("CPUX_AXI transition mask unexpectedly changes bit 26")
    if (0x03000000 & 0x03000000) != 0x03000000:
        raise RuntimeError("CPUX_AXI transition mask no longer sets bits 25:24")
    wake_return_words = {
        0x48015d14: 0x1000fb77,  # adr x23, #0x48017c80
        0x48015d18: 0xd2820141,  # mov x1, #0x100a
        0x48015d1c: 0xd53e1000,  # mrs x0, SCTLR_EL3
        0x48015d20: 0xaa010000,  # orr x0, x0, x1
        0x48015d24: 0xd51e1000,  # msr SCTLR_EL3, x0
        0x48015d28: 0xd5033fdf,  # isb
        0x48015d30: 0x10019680,  # adr x0, #0x48019000
        0x48015d34: 0xd51ec000,  # msr VBAR_EL3, x0
        0x48015d38: 0xd5033fdf,  # isb
        0x48015d3c: 0xd50344ff,  # msr DAIFClr, #4
        0x48015d40: 0xd50040bf,  # msr SPSel, #0
        0x48015d44: 0xd53800a0,  # mrs x0, MPIDR_EL1
        0x48015d48: 0x97ffd930,  # restore context helper
        0x48015d68: 0x97ffcdd9,  # restore scheduler/PSCI continuation
        0x48015d6c: 0x17fffed7,  # b to BL31 handoff continuation
    }
    for address, expected in wake_return_words.items():
        if read_word(raw, address) != expected:
            raise RuntimeError("BL31 wake-return continuation changed at 0x%08x" % address)
    rtc_instruction_words = {
        0x4800c580: 0xd2803f00,  # 0x1f8
        0x4800c584: 0x52a00023,  # standby flag 0x10000
        0x4800c588: 0xf2a0e000,  # 0x07000000 high half
        0x4800c598: 0xb9000003,  # write standby flag
        0x4800c594: 0xd2803f84,  # 0x1fc
        0x4800c59c: 0xf2a0e004,  # 0x07000000 high half
        0x4800c5a8: 0xb940c426,  # saved return address from context +0xc4
        0x4800c5b8: 0xb9000086,  # write return address
    }
    for address, expected in rtc_instruction_words.items():
        if read_word(raw, address) != expected:
            raise RuntimeError("SRAM RTC standby instruction changed at 0x%08x" % address)
    if read_word(raw, 0x4800c50c) != 0xd503207f or read_word(raw, 0x4800c550) != 0xd503207f:
        raise RuntimeError("relocated SRAM WFI path changed")
    # Optional additive checksum protects selected SRAM standby contents.
    checksum_words = {
        0x48011b78: 0x29560c01,  # ldp w1,w3,[x0,#0xb0]
        0x48011b7c: 0x52800000,  # mov w0,#0
        0x48011b80: 0x0b030023,  # add w3,w1,w3
        0x48011b84: 0x2a0103e1,  # mov w1,w1 (zero-extend)
        0x48011b88: 0xeb01007f,  # cmp x3,x1
        0x48011b8c: 0x540000c9,  # b.ls return zero
        0x48011b90: 0xb8404422,  # ldr w2,[x1],#4
        0x48011b94: 0xeb01007f,  # cmp x3,x1
        0x48011b98: 0x0b020000,  # add w0,w0,w2
        0x48011b9c: 0x54ffffa8,  # b.hi word loop
        0x48011ba0: 0xd65f03c0,
        0x4800c43c: 0xb940c260,  # load checksum enable flag at context +0xc0
        0x4800c440: 0x34000080,  # cbz skip initial checksum
        0x4800c444: 0xaa1303e0,  # x0 = standby context
        0x4800c448: 0x940015cc,  # bl checksum
        0x4800c44c: 0xb900ba60,  # store checksum at context +0xb8
        0x4800c6c0: 0xaa1503e0,  # x0 = context
        0x4800c6c4: 0x9400152d,  # bl checksum after wake
        0x4800c6cc: 0xb940b822,  # load saved checksum at +0xb8
        0x4800c6d0: 0xb900bea0,  # store resumed checksum at +0xbc
        0x4800c6d4: 0xb940bc20,  # load resumed checksum
        0x4800c6d8: 0x6b00005f,  # cmp
        0x4800c6dc: 0x54fffcc0,  # b.eq continue
        0x4800c6e0: 0x52800020,  # mov w0,#1
        0x4800c6e4: 0x72b10000,  # movk w0,#0x8800,lsl #16
        0x4800c6e8: 0xb9000280,  # write fail code to RTC scratch/status
        0x4800c6ec: 0x14000000,  # self-loop; fail-stop
    }
    for address, expected in checksum_words.items():
        if read_word(raw, address) != expected:
            raise RuntimeError("standby checksum instruction changed at 0x%08x" % address)

    # The standby context's +0xb0/+0xb4/+0xc0 fields are copied from this
    # embedded descriptor. Keep payload literals separate from instruction
    # words so the test distinguishes data identity from code-flow evidence.
    checksum_config = (
        read_word(raw, SUSPEND_CHECKSUM_CONFIG_BASE_ADDR),
        read_word(raw, SUSPEND_CHECKSUM_CONFIG_LENGTH_ADDR),
        read_word(raw, SUSPEND_CHECKSUM_CONFIG_ENABLE_ADDR),
    )
    if checksum_config != (
        SUSPEND_CHECKSUM_INITIAL_BASE,
        SUSPEND_CHECKSUM_INITIAL_LENGTH,
        SUSPEND_CHECKSUM_INITIAL_ENABLE,
    ):
        raise RuntimeError("standby checksum descriptor payload values changed")
    label_offset = SUSPEND_CHECKSUM_CONFIG_LABEL_ADDR - BASE
    if raw[label_offset:label_offset + 7] != b"chipid" + bytes((0,)):
        raise RuntimeError("standby checksum descriptor adjacent label changed")
    if SUSPEND_CHECKSUM_INITIAL_LENGTH % 4:
        raise RuntimeError("standby checksum range is not word aligned")
    if read_word(raw, ARM_SVC_NAME_POINTER_ADDRESS) != ARM_SVC_NAME_ADDRESS:
        raise RuntimeError("arm_svc runtime-service name pointer changed")
    if read_word(raw, ARM_SVC_HANDLER_RECORD_ADDRESS) != ARM_SVC_HANDLER_ADDRESS:
        raise RuntimeError("arm_svc runtime-service handler pointer changed")
    arm_svc_name_offset = ARM_SVC_NAME_ADDRESS - BASE
    if raw[arm_svc_name_offset:arm_svc_name_offset + 8] != b"arm_svc" + bytes((0,)):
        raise RuntimeError("arm_svc runtime-service name string changed")

    if decode_cond_branch_target(0x4800372c, read_word(raw, 0x4800372c)) != 0x48003b8c:
        raise RuntimeError("SMC32 arm_svc checksum command dispatch changed")
    if decode_cond_branch_target(0x48003a04, read_word(raw, 0x48003a04)) != 0x48003b8c:
        raise RuntimeError("SMC64 arm_svc checksum command dispatch changed")
    if decode_bl_target(0x48003b94, read_word(raw, 0x48003b94)) != 0x480022fc:
        raise RuntimeError("arm_svc checksum descriptor writer call changed")

    # The standby entry stores a runtime scratch pointer in RTC GP_DATA1.
    if read_word(raw, 0x48001abc) != 0xb9000020:
        raise RuntimeError("RTC GP_DATA1 retention-buffer pointer store changed")
    if RETENTION_BUFFER_ADDRESS != 0x4801b400 or RETENTION_BUFFER_END != 0x4801b680:
        raise RuntimeError("retention scratch-buffer bounds changed")
    if not (RETENTION_BUFFER_ADDRESS >= BASE + len(raw) and RETENTION_BUFFER_END > RETENTION_BUFFER_ADDRESS):
        raise RuntimeError("retention scratch buffer unexpectedly overlaps monitor file payload")
    if RETENTION_WORD_COUNT != 0xa0 or RETENTION_SEGMENT_WORDS != 0x50:
        raise RuntimeError("retention snapshot word counts changed")
    if decode_bl_target(0x4800c490, read_word(raw, 0x4800c490)) != 0x48011b40:
        raise RuntimeError("pre-suspend retention snapshot callsite changed")
    if decode_bl_target(0x48011b48, read_word(raw, 0x48011b48)) != 0x48011b38:
        raise RuntimeError("pre-suspend retention wrapper call changed")
    if decode_b_target(0x48011b50, read_word(raw, 0x48011b50)) != 0x48011920:
        raise RuntimeError("pre-suspend retention wrapper tail branch changed")
    if decode_bl_target(0x48011928, read_word(raw, 0x48011928)) != 0x48011710:
        raise RuntimeError("pre-suspend retention worker call changed")
    if decode_bl_target(0x4800c658, read_word(raw, 0x4800c658)) != 0x48011b58:
        raise RuntimeError("post-resume retention restore callsite changed")
    if decode_bl_target(0x48011b60, read_word(raw, 0x48011b60)) != 0x48011b10:
        raise RuntimeError("post-resume retention wrapper call changed")
    if decode_bl_target(0x48011b20, read_word(raw, 0x48011b20)) != 0x48011938:
        raise RuntimeError("post-resume retention worker call changed")
    if decode_bl_target(0x48011974, read_word(raw, 0x48011974)) != 0x48011320:
        raise RuntimeError("post-resume retention preparation helper changed")
    if decode_bl_target(0x48011990, read_word(raw, 0x48011990)) != 0x4800c730:
        raise RuntimeError("post-resume retention selector helper changed")
    if decode_bl_target(0x48011ae0, read_word(raw, 0x48011ae0)) != 0x4800c7a8:
        raise RuntimeError("post-resume retention fallback helper changed")
    if decode_cond_branch_target(0x48011754, read_word(raw, 0x48011754)) != 0x480118d0:
        raise RuntimeError("pre-copy alternate first-segment branch changed")
    if decode_cond_branch_target(0x48011788, read_word(raw, 0x48011788)) != 0x480118f8:
        raise RuntimeError("pre-copy alternate second-segment branch changed")
    if decode_cond_branch_target(0x4801176c, read_word(raw, 0x4801176c)) != 0x480117a4:
        raise RuntimeError("pre-copy 0xa0-word loop exit changed")
    if decode_cond_branch_target(0x48011774, read_word(raw, 0x48011774)) != 0x48011740:
        raise RuntimeError("pre-copy first-segment loop changed")
    if decode_cond_branch_target(0x480117a0, read_word(raw, 0x480117a0)) != 0x48011770:
        raise RuntimeError("pre-copy second-segment loop changed")
    if decode_imm19_branch_target(0x4801197c, read_word(raw, 0x4801197c)) != 0x48011a70:
        raise RuntimeError("post-resume retention preparation skip branch changed")
    if decode_cond_branch_target(0x48011a1c, read_word(raw, 0x48011a1c)) != 0x48011a80:
        raise RuntimeError("post-copy alternate first-segment branch changed")
    if decode_cond_branch_target(0x48011a50, read_word(raw, 0x48011a50)) != 0x48011aa8:
        raise RuntimeError("post-copy alternate second-segment branch changed")
    if decode_cond_branch_target(0x48011a3c, read_word(raw, 0x48011a3c)) != 0x48011a08:
        raise RuntimeError("post-copy first-segment loop changed")
    if decode_cond_branch_target(0x48011a68, read_word(raw, 0x48011a68)) != 0x48011a38:
        raise RuntimeError("post-copy second-segment loop changed")

    if decode_bl_target(0x48001c3c, read_word(raw, 0x48001c3c)) != 0x48001a04:
        raise RuntimeError("secondary SYSTEM_SUSPEND power-entry callsite changed")
    if decode_bl_target(0x48002440, read_word(raw, 0x48002440)) != 0x48001b74:
        raise RuntimeError("suspend setup helper caller changed")
    if decode_bl_target(0x48011928, read_word(raw, 0x48011928)) != 0x48011710:
        raise RuntimeError("suspend retention wrapper target changed")
    if decode_bl_target(0x48011b48, read_word(raw, 0x48011b48)) != 0x48011b38:
        raise RuntimeError("suspend helper no-op edge changed")
    if decode_b_target(0x48011b50, read_word(raw, 0x48011b50)) != 0x48011920:
        raise RuntimeError("suspend helper tail branch changed")
    if decode_bl_target(0x48011b60, read_word(raw, 0x48011b60)) != 0x48011b10:
        raise RuntimeError("suspend helper memory operation edge changed")
    if decode_bl_target(0x48011b64, read_word(raw, 0x48011b64)) != 0x48011b30:
        raise RuntimeError("suspend helper trailing edge changed")

    if decode_bl_target(0x4800c448, read_word(raw, 0x4800c448)) != 0x48011b78:
        raise RuntimeError("standby pre-entry checksum call changed")
    if decode_bl_target(0x4800c6c4, read_word(raw, 0x4800c6c4)) != 0x48011b78:
        raise RuntimeError("wake resume checksum call changed")
    if decode_imm19_branch_target(0x4800c440, read_word(raw, 0x4800c440)) != 0x4800c450:
        raise RuntimeError("checksum disabled skip branch changed")
    if decode_cond_branch_target(0x4800c6dc, read_word(raw, 0x4800c6dc)) != 0x4800c674:
        raise RuntimeError("checksum success branch target changed")
    if decode_b_target(0x4800c6ec, read_word(raw, 0x4800c6ec)) != 0x4800c6ec:
        raise RuntimeError("checksum mismatch fail-stop loop changed")
    if decode_bl_target(0x48001b5c, read_word(raw, 0x48001b5c)) != 0x48016128:
        raise RuntimeError("SYSTEM_SUSPEND trampoline preparation helper changed")
    cache_control_words = {
        0x4801612c: 0xd53e1000,  # mrs x0, SCTLR_EL3
        0x48016130: 0x8a210000,  # bic x0, x0, #5 (clear M and C)
        0x48016134: 0xd51e1000,  # msr SCTLR_EL3, x0
        0x48016138: 0xd5033fdf,  # isb
        0x4801613c: 0xd2800020,  # mov x0, #1: select the CISW set/way opcode block
        0x48016140: 0x17ffffda,  # enter CLIDR-based cache-level maintenance
        0x480160a8: 0xd5390029,  # mrs x9, CLIDR_EL1 (LoC)
        0x48015fb8: 0xb40003e3,  # cache-level loop
        0x48015fc0: 0x100003ce,  # adr x14, 0x48016038 (set/way opcode blocks)
        0x48015fc4: 0x8b0015ce,  # add x14, x14, x0, lsl #5
        0x48016014: 0xd5033f9f,  # dsb sy before selected set/way operation
        0x48016018: 0xd61f01c0,  # br x14
        0x4801602c: 0xd5033f9f,  # dsb sy after set/way loops
        0x48016030: 0xd5033fdf,  # isb after cache-level maintenance
        0x48015fe4: 0xd51a000a,  # msr CSSELR_EL1, x10
        0x48015fec: 0xd5390001,  # mrs x1, CCSIDR_EL1
        0x48016040: 0xd508764b,  # dc isw, x11
        0x48016060: 0xd5087e4b,  # dc cisw, x11
        0x48016080: 0xd5087a4b,  # dc csw, x11
    }
    for address, expected in cache_control_words.items():
        if read_word(raw, address) != expected:
            raise RuntimeError("SCTLR/cache maintenance instruction changed at 0x%08x" % address)
    if read_word(raw, 0x48001b64) != 0xd2803700:
        raise RuntimeError("SYSTEM_SUSPEND SRAM target MOV changed")
    if read_word(raw, 0x48001b6c) != 0xf2a00040:
        raise RuntimeError("SYSTEM_SUSPEND SRAM target MOVK changed")
    if read_word(raw, 0x48001b70) != 0xd61f0000:
        raise RuntimeError("SYSTEM_SUSPEND indirect SRAM branch changed")
    sram_target = 0x1b8 | (0x2 << 16)
    if sram_target != 0x000201b8:
        raise RuntimeError("SYSTEM_SUSPEND SRAM target arithmetic changed")
    normal_powerdown_words = {
        0x48015d70: 0xd5033f9f,  # dsb sy
        0x48015d74: 0xd503207f,  # wfi
        0x48015d78: 0x17ffffff,  # b 0x48015d74
    }
    for address, expected in normal_powerdown_words.items():
        if read_word(raw, address) != expected:
            raise RuntimeError("ordinary suspend DSB/WFI loop changed at 0x%08x" % address)
    dispatch_words = {
        0x48009684: 0xf947e021,  # global ops pointer load
        0x48009688: 0xf9400021,  # slot 0 (+0x00)
        0x48009690: 0xd63f0020,  # slot 0 indirect call
        0x48008608: 0xf9400433,  # slot 1 (+0x08)
        0x480080f8: 0xf9400835,  # slot 2 (+0x10)
        0x48008118: 0xd63f02a0,
        0x48008a84: 0xf9400c26,  # slot 3 (+0x18)
        0x48008a90: 0xd63f00c0,
        0x4800854c: 0xf9401003,  # slot 4 (+0x20)
        0x48008560: 0xd63f0060,
        0x48008918: 0xf9401421,  # slot 5 (+0x28)
        0x4800893c: 0xd63f0060,
        0x48009718: 0xf947e000,  # SYSTEM_SUSPEND global ops pointer load
        0x4800971c: 0xf9402000,  # slot 8 (+0x40)
        0x48009720: 0xb5000120,  # null check
        0x48009744: 0xd63f0000,  # indirect getter call
        0x48002544: 0x52a04020,  # mov w0, #0x02010000
        0x48002548: 0xd65f03c0,
        0x48002588: 0x97fffe50,  # system_reset -> helper
        0x480025a8: 0x97fffe4c,  # system_off -> helper
        0x4800975c: 0x97fffd8f,  # getter result -> suspend transition
    }
    for address, expected in dispatch_words.items():
        actual = read_word(raw, address)
        if actual != expected:
            raise RuntimeError(
                "legacy PSCI dispatch mismatch at 0x%08x: got 0x%08x expected 0x%08x"
                % (address, actual, expected)
            )
    if decode_bl_target(0x48002588, read_word(raw, 0x48002588)) != 0x48001ec8:
        raise RuntimeError("system_reset helper target changed")
    if decode_bl_target(0x480025a8, read_word(raw, 0x480025a8)) != 0x48001ed8:
        raise RuntimeError("system_off helper target changed")
    if decode_bl_target(0x4800975c, read_word(raw, 0x4800975c)) != 0x48008d98:
        raise RuntimeError("SYSTEM_SUSPEND transition target changed")
    if decode_bl_target(0x4800255c, read_word(raw, 0x4800255c)) != 0x48002d78:
        raise RuntimeError("CPU_ON callback target changed")
    if table[3] != 0x48002878:
        raise RuntimeError("platform-ops slot 3 pointer changed")
    if table[4] != 0x48002680:
        raise RuntimeError("platform-ops slot 4 pointer changed")
    if table[5] != 0x480026c4:
        raise RuntimeError("platform-ops slot 5 pointer changed")
    if decode_bl_target(0x48002998, read_word(raw, 0x48002998)) != 0x48001790:
        raise RuntimeError("slot-3 CCU context-save call changed")
    if decode_bl_target(0x48002858, read_word(raw, 0x48002858)) != 0x480018d8:
        raise RuntimeError("slot-5 CCU context-restore call changed")
    if decode_b_target(0x48002874, read_word(raw, 0x48002874)) != table[4]:
        raise RuntimeError("slot-5 tail branch to slot-4 target changed")
    if decode_bl_target(0x48002d8c, read_word(raw, 0x48002d8c)) != 0x48002d30:
        raise RuntimeError("per-core RVBAR helper call changed")
    if decode_bl_target(0x48002d90, read_word(raw, 0x48002d90)) != 0x48002d18:
        raise RuntimeError("SoC selection helper call changed")

    missing = [value.decode() for value in STRINGS if value not in raw]
    if missing:
        raise RuntimeError("expected embedded TF-A PSCI strings missing: %s" % missing)

    # Compare the BL31 die selector against the exact pinned native SPL rule.
    spl_path = args.baseos_root.resolve() / "experiments/h700-boot-speed/spl/native-boot.c"
    spl_source = spl_path.read_text(encoding="utf-8")
    spl_selector = "ulong rvbar = (readl((void *)0x03000024) & 7) == 2 ? 0x08100040 : 0x09010040;"
    if spl_selector not in spl_source:
        raise RuntimeError("pinned BaseOS native SPL RVBAR selector changed")
    primary_bank = (0x01202008 << 3) & 0xffffffff
    alternate_bank = (0x01020008 << 3) & 0xffffffff
    if primary_bank != 0x09010040 or alternate_bank != 0x08100040:
        raise RuntimeError("decoded BL31 per-core RVBAR bank arithmetic changed")
    bl31_bank = {value: bl31_cpu_on_rvbar_base(value) for value in range(8)}
    spl_bank = {value: native_spl_primary_rvbar_base(value) for value in range(8)}
    parity = rvbar_selector_parity()
    matching_selector_values = parity["matching"]
    mismatching_selector_values = parity["mismatching"]
    if matching_selector_values != [0, 2] or mismatching_selector_values != [1, 3, 4, 5, 6, 7]:
        raise RuntimeError("BL31/SPL RVBAR selector parity classification changed unexpectedly")

    report = {
        "schema": "rg34xx-bl31-psci-cpu-on-static-audit-v1",
        "monitor": {"bytes": len(raw), "sha256": digest, "base": "0x48000000"},
        "pmu_twi_config": {
            "dtb": {"bytes": len(dtb_raw), "sha256": dtb_digest},
            "pmu0_alias": pmu_bus["pmu_path"],
            "pmu_compatible": pmu_bus["pmu_compatible"],
            "pmu_reg_cells": pmu_bus["pmu_reg_cells"],
            "pmu_slave_address": "0x%02x" % pmu_bus["pmu_slave_address"],
            "pmu_slave_address_global": "0x4801b684",
            "controller_path": pmu_bus["controller_path"],
            "controller_device_type": pmu_bus["controller_device_type"],
            "controller_reg_cells": pmu_bus["controller_reg_cells"],
            "controller_base": "0x%08x" % pmu_bus["controller_base"],
            "controller_size": "0x%x" % pmu_bus["controller_size"],
            "controller_base_staging_global": "0x4801b68c",
            "controller_pointer_global": "0x4801b300",
            "provenance": {
                "pmu_alias_lookup_call": "0x48001de0",
                "pmu_reg_property_copy_call": "0x48001dfc",
                "pmu_reg_destination": "0x4801b684",
                "parent_node_lookup_call": "0x48001e1c",
                "controller_reg_property_copy_call": "0x48001e3c",
                "controller_base_cell_store": "0x48001e48",
                "controller_pointer_publish_call": "0x48001e50",
                "low_level_controller_pointer_load": "0x48000fb4"
            }
        },
        "pmu_poweroff_behavior": {
            "pmu_id_detection": {
                "chip_id_register": "0x03",
                "chip_id_global": "0x4801b690",
                "axp2202_variant_a_id": "0x01",
                "extended_id_register": "0x0e",
                "extended_id_global": "0x4801b688",
                "axp2202_variant_b_extended_id": "0x02"
            },
            "battery_vbus_status": {
                "status_register": "0x00",
                "battery_present_bit": 3,
                "vbus_good_bit": 5,
                "explicit_nonzero_case": "battery present and VBUS good",
                "battery_absent_behavior": "returns 0 when status register 0x00 bit 3 is clear",
                "no_vbus_path": "read register 0x41, clear bit 7, write and read back; if bit 7 clears return 0; if it remains set, read register 0x0a and poll status register 0x00 up to 10 times for VBUS-good bit 5; return 1 if VBUS becomes good, otherwise 0",
                "vbus_irq_register_bit7": "VBUS Insert IRQ enable",
                "vbus_poll_count": 10,
                "vbus_poll_aux_register": "0x0a"
            },
            "charging_restart_branch": {
                "condition": "AXP2202 variant A/B and helper 0x48001c50 returns nonzero",
                "write_register": "0xf0",
                "write_value": "0x08",
                "write_register_0x27_bit": 1,
                "write_sites": ["0x48001f44", "0x48001f48", "0x48001f84"],
                "wfi_pc": "0x48001f94",
                "interpretation": "Allwinner AXP2202 BSP maps DATA_BUFFER3 bit 3 to SUNXI_CHARGING_FLAG; U-Boot maps this flag to charger boot reason"
            },
            "normal_soft_poweroff": {
                "condition": "AXP2202 variant A/B normal/fallback branch",
                "register": "0x27",
                "bit": 0,
                "set_bit_sites": ["0x48002060", "0x480020a4"],
                "interpretation": "X-Powers AXP717 datasheet defines bit 0 as Soft PWROFF"
            },
            "source_semantics": {
                "allwinner_axp2202_driver": "itlhd/u-boot-2018@3cb41e264f0d7a75829b5e81fd8f3ca796fa657c",
                "charging_flag": "SUNXI_CHARGING_FLAG=0x61",
                "charging_flag_decode": "DATA_BUFFER3 bit 3",
                "charger_boot_reason": "power_manage.c maps SUNXI_CHARGING_FLAG to AXP_BOOT_SOURCE_CHARGER when boot source is unknown/IRQ-low"
            },
            "transfer_helper": {
                "entry": "0x48001094",
                "arguments": {"w0": "operation (1=write, otherwise read)", "w1": "slave address", "w2": "PMIC register", "x3": "one-byte data pointer"},
                "controller_context_global": "0x4801b300",
                "controller_setup_cleanup_helper": "0x48000fb0",
                "success_return": "0",
                "nonzero_return_codes": ["0xf8", "0xff", "0xfe", "0xfd", "0xfc", "0xfb", "0xfa", "0xf9", "0x28"],
                "caller_status_check": "PSCI PMIC callsites consume the stack data byte after the call and do not branch on the helper return in w0"
            },
            "limits": [
                "The battery-present/no-VBUS branch is statically decoded through register 0x41 bit-7 cleanup and a 10-iteration VBUS-good retry; the underlying TWI transfer error return is not checked by these callsites.",
                "The 0x27 bit-1 path requests restart, not the bit-0 soft-poweroff operation.",
                "WFI returning and the subsequent fallback branch are static control-flow possibilities, not measured runtime behavior.",
                "No PMIC transaction or physical power transition was performed or observed."
            ]
        },
        "rtc_gp_data2_restart_branch": {
            "address": f"0x{RTC_GP_DATA2_ADDRESS:08x}",
            "system_off_read_pc": "0x48001eec",
            "match_value": "0x0e",
            "compare_pc": "0x48001ef4",
            "replacement_value": "0x02",
            "write_pc": "0x48001f00",
            "helper_call_pc": "0x48001f04",
            "helper_target": "0x48001d34",
            "same_helper_system_reset_call_pc": "0x48001ed4",
            "reset_helper_axp2202_action": "call status helper 0x48001c50, set PMIC register 0x27 bit 1, then WFI at 0x48001da4",
            "charging_marker_0xf0_written": False,
            "other_bl31_write_sites": ["0x4800c438", "0x4800c46c", "0x4800c644", "0x4800c650", "0x4800c668", "0x4800c68c", "0x4800c6a4", "0x4800c6e8", "0x480122a0", "0x48014040"],
            "other_bl31_write_values": ["0x11000000", "0x11000001", "0xff000004", "0xff000003", "0xff000002", "0xff000001", "0xff000000", "0x88000001", "0x22000000", "0x0000000f"],
            "resume_marker_sequence": ["0xff000004", "0xff000003", "0xff000002", "0xff000001", "0xff000000"],
            "resume_error_marker": "0x88000001",
            "dynamic_store_analysis": "0x4800c644 is a constant store: preceding MOV instructions set w0=0xff000004; no dynamic caller-supplied store is identified",
            "value_0x0e_origin": "unresolved; no immediate 0x0e store appears in the decoded BL31 access set",
            "register_identity": "RTC GP_DATA2 at SUNXI_RTC_DATA_BASE + 2*4 for the 0x07000000 RTC base lineage",
            "public_uboot_fel_use": {"source": "CrealityTech/sonic_pad_os brandy-2.0/u-boot-2018/arch/arm/mach-sunxi/rtc.c", "index": UBOOT_FEL_GP_DATA_INDEX, "magic": f"0x{UBOOT_FEL_MAGIC:08x}", "set_clear": "rtc_set_fel_flag writes EFEX_FLAG; rtc_clear_fel_flag writes 0"},
            "fel_match_assessment": "0x0e is not the public U-Boot FEL magic value; FEL-index reuse is a register-slot collision, not evidence this branch means FEL"
        },
        "non_axp2202_reset_fallback": {
            "helper": "0x480072c4",
            "call_pc_from_reset_helper": "0x48001da0",
            "caller_wfi_pc": "0x48001da4",
            "target": "Allwinner SoC watchdog block at 0x030090a0",
            "writes": [
                {"pc": "0x480072d0", "address": "0x030090b4", "name": "WDT_CFG", "value": "0x00000001"},
                {"pc": "0x480072d8", "address": "0x030090b8", "name": "WDT_MODE", "value": "0x00000011"},
                {"pc": "0x480072e0", "address": "0x030090b0", "name": "WDT_CTRL", "value": "0x000014af"}
            ],
            "role": "non-AXP2202 reset fallback; watchdog reset path, not PMIC soft-poweroff"
        },
        "platform_ops": {
            "table_address": "0x480165f8",
            "table_bytes": len(table) * 8,
            "abi_family": "legacy Allwinner TF-A plat_pm_ops_t eight-member order plus vendor get_sys_suspend_power_state extension",
            "member_order": list(OPS_MEMBER_NAMES),
            "entries": ["0x%08x" % value for value in table],
            "members": [
                {"slot": index, "byte_offset": "0x%02x" % (index * 8),
                 "name": OPS_MEMBER_NAMES[index], "address": "0x%08x" % table[index]}
                for index in range(len(table))
            ],
            "slot_0": {"name": OPS_MEMBER_NAMES[0], "address": "0x%08x" % table[0],
                       "dispatch_load_pc": "0x48009688", "indirect_call_pc": "0x48009690"},
            "slot_1": {"name": OPS_MEMBER_NAMES[1], "address": "0x%08x" % table[1],
                       "dispatch_load_pc": "0x48008608", "indirect_branch_pc": "0x48008640"},
            "slot_2": {"name": OPS_MEMBER_NAMES[2], "address": "0x%08x" % table[2],
                       "dispatch_load_pc": "0x480080f8", "indirect_call_pc": "0x48008118"},
            "slot_3": {"name": OPS_MEMBER_NAMES[3], "address": "0x%08x" % table[3],
                       "dispatch_load_pc": "0x48008a84", "indirect_call_pc": "0x48008a90"},
            "slot_4": {"name": OPS_MEMBER_NAMES[4], "address": "0x%08x" % table[4],
                       "dispatch_load_pc": "0x4800854c", "indirect_call_pc": "0x48008560"},
            "slot_5": {"name": OPS_MEMBER_NAMES[5], "address": "0x%08x" % table[5],
                       "dispatch_load_pc": "0x48008918", "indirect_call_pc": "0x4800893c"},
            "slot_6": {"name": OPS_MEMBER_NAMES[6], "address": "0x%08x" % table[6],
                       "entry_helper_call_pc": "0x480025a8", "entry_helper_target": "0x48001ed8"},
            "slot_7": {"name": OPS_MEMBER_NAMES[7], "address": "0x%08x" % table[7],
                       "reset_log_function_pc": "0x48002584",
                       "entry_helper_call_pc": "0x48002588", "entry_helper_target": "0x48001ec8"},
            "slot_8": {"name": OPS_MEMBER_NAMES[8], "address": "0x%08x" % table[8],
                       "return_pc": "0x48002544", "return_value": "0x02010000",
                       "dispatch_load_pc": "0x4800971c", "indirect_call_pc": "0x48009744"},
            "registration_function": "0x480029bc",
            "registration_callsite": "0x48009dec",
        },
        "dispatch": {
            "global_pointer_address": "0x4801bfc0",
            "global_string": "psci_plat_pm_ops",
            "member_order": list(OPS_MEMBER_NAMES),
            "member_loads": {
                "slot_0": {"offset": "0x00", "pc": "0x48009688"},
                "slot_1": {"offset": "0x08", "pc": "0x48008608"},
                "slot_2": {"offset": "0x10", "pc": "0x480080f8"},
                "slot_3": {"offset": "0x18", "pc": "0x48008a84"},
                "slot_4": {"offset": "0x20", "pc": "0x4800854c"},
                "slot_5": {"offset": "0x28", "pc": "0x48008918"},
                "slot_8": {"offset": "0x40", "pc": "0x4800971c"},
            },
            "indirect_calls": {
                "slot_0": "0x48009690",
                "slot_2": "0x48008118",
                "slot_3": "0x48008a90",
                "slot_4": "0x48008560",
                "slot_5": "0x4800893c",
                "slot_8": "0x48009744",
            },
            "slot_1_indirect_branch_pc": "0x48008640",
            "system_suspend_entry_transition_pc": "0x4800975c",
            "system_suspend_entry_transition_target": "0x48008d98",
            "psci_system_suspend_string_present": True,
            "psci_plat_pm_ops_getter_string_present": True,
        },
        "disassembly_file": "PSCI-CALLBACK-DISASSEMBLY.txt",
        "dma_pm_irq_configuration": dma_pm_info,
        "psci_affinity_info": {
            "function_id": "0x%08x" % PSCI_AFFINITY_INFO_AARCH64,
            "standard_member": "PSCI_AFFINITY_INFO (SMC64)",
            "fast_dispatch_table": "0x%08x" % PSCI_AFFINITY_INFO_FAST_TABLE,
            "dispatch_index": affinity_index,
            "dispatch_table_byte": "0x%02x" % raw[affinity_table_offset + affinity_index],
            "dispatch_target": "0x%08x" % PSCI_AFFINITY_INFO_DISPATCH_ENTRY,
            "handler": "0x%08x" % PSCI_AFFINITY_INFO_HANDLER,
            "smc_abi_arguments": {"target_affinity": "X1", "lowest_affinity_level": "X2"},
            "handler_entry_arguments": {"target_affinity": "X0", "lowest_affinity_level": "X1"},
            "handler_validation": "check requested affinity level; resolve target affinity state; on a valid path extract Aff0 with UXTB at 0x4800982c and call the per-core state helper",
            "helper_core_argument": "W0 = target_affinity[7:0] (MPIDR Aff0)",
            "cpu_state_helper_trampoline": "0x480029b8",
            "cpu_state_helper": "0x%08x" % PSCI_AFFINITY_INFO_CPU_STATE_HELPER,
            "cpu_cfg_accesses": [
                {"pc": "0x48002ed0", "operation": "read", "register": "C0_CPU_STATUS", "address": "0x09010080"},
                {"pc": "0x48002efc", "operation": "read", "register": "DBG_REG0", "address": "0x090100c0"},
                {"pc": "0x48002f04", "operation": "write", "register": "DBG_REG0", "address": "0x090100c0"},
                {"pc": "0x48002f20", "operation": "read", "register": "C0_RST_CTRL", "address": "0x09010000"},
                {"pc": "0x48002f28", "operation": "write", "register": "C0_RST_CTRL", "address": "0x09010000"},
                {"pc": "0x48002f10", "operation": "read", "register": "AON clamp-side word", "address": "0x07000444"},
                {"pc": "0x48002f18", "operation": "write", "register": "AON clamp-side word", "address": "0x07000444"},
                {"pc": "0x48002f40", "operation": "read", "register": "unclassified CPUX_CFG per-core word", "address_formula": "0x09010060 + 4*core"},
                {"pc": "0x48002f48", "operation": "write", "register": "unclassified CPUX_CFG per-core word", "address_formula": "0x09010060 + 4*core", "operation_detail": "clear bit8"},
                {"pc": "0x48002f64", "operation": "read", "register": "unclassified CPUX_CFG per-core word", "address_formula": "0x09010060 + 4*core"},
                {"pc": "0x48002f6c", "operation": "write", "register": "unclassified CPUX_CFG per-core word", "address_formula": "0x09010060 + 4*core", "operation_detail": "set bit0"},
                {"pc": "0x48002f58", "operation": "read", "register": "unclassified per-core AON word", "address_formula": "0x07000470 + 4*core"},
                {"pc": "0x48002f60", "operation": "write", "register": "unclassified per-core AON word", "address_formula": "0x07000470 + 4*core", "mask": "bit1"},
                {"pc": "0x48002f80", "operation": "read", "register": "unclassified per-core system word", "address_formula": "0x70000450 + 4*core"},
                {"pc": "0x48002f90", "operation": "conditional write", "register": "unclassified per-core system word", "address_formula": "0x70000450 + 4*core", "value": "0xff"}
            ],
            "status_poll": {"pc": "0x48002ed0", "address": "0x09010080", "mask_formula": "1 << (core + 0x10)", "behavior": "poll until the selected status bit is set"},
            "computed_per_core_words": {
                "cpux_cfg": "0x09010060 + 4*core",
                "aon_word": "0x07000470 + 4*core",
                "system_word": "0x70000450 + 4*core"
            },
            "scope": "Callable SMC request path only; not evidence of invocation during BL33 entry.",
            "safety": "Not a passive register probe: the helper polls C0_CPU_STATUS and performs read-modify-write or conditional writes to DBG_REG0, AON clamp-side state, C0_RST_CTRL and computed per-core words whose H700 semantics remain unverified."
        },
        "power_management_path_candidates": {
            "slot_3_function": {
                "entry": "0x%08x" % table[3],
                "semantic_member": OPS_MEMBER_NAMES[3],
                "save_context_callsite": "0x48002998",
                "save_context_target": "0x48001790",
                "ccu_candidates": ["0x03001000", "0x03001a78", "0x03001a8c"],
                "save_call_within_slot3_function": table[3] <= 0x48002998 < 0x480029b8,
            },
            "slot_5_function": {
                "entry": "0x%08x" % table[5],
                "semantic_member": OPS_MEMBER_NAMES[5],
                "restore_context_callsite": "0x48002858",
                "restore_context_target": "0x480018d8",
                "tail_branch_callsite": "0x48002874",
                "tail_branch_target": "0x%08x" % decode_b_target(0x48002874, read_word(raw, 0x48002874)),
                "next_member": OPS_MEMBER_NAMES[4],
                "restore_call_within_slot5_function": table[5] <= 0x48002858 < 0x48002878,
            },
            "slot8_system_suspend_getter": {
                "entry": "0x%08x" % table[8],
                "member": OPS_MEMBER_NAMES[8],
                "return_instruction_pc": "0x48002544",
                "return_value": "0x02010000",
                "caller_function": "0x480096f8",
                "global_ops_pointer_load_pc": "0x48009718",
                "member_pointer_load_pc": "0x4800971c",
                "indirect_call_pc": "0x48009744",
                "next_suspend_dispatch_pc": "0x4800975c",
                "next_suspend_dispatch_target": "0x48008d98",
            },
            "system_suspend_transition": {
                "entry": "0x48008d98",
                "start_affinity_level_register": "w3",
                "end_affinity_level_register": "w4",
                "system_suspend_start_affinity_level": 0,
                "system_suspend_end_affinity_level": 2,
                "callback_table_address": "0x48017d70",
                "callback_table": [
                    {"affinity_level": 0, "wrapper": "0x48008b84",
                     "platform_member": "affinst_suspend", "platform_slot": 3,
                     "platform_dispatch_call_pc": "0x48008c54"},
                    {"affinity_level": 1, "wrapper": "0x48008ab8",
                     "platform_member": "affinst_suspend", "platform_slot": 3,
                     "platform_dispatch_call_pc": "0x48008b40"},
                    {"affinity_level": 2, "wrapper": "0x48008a00",
                     "platform_member": "affinst_suspend", "platform_slot": 3,
                     "platform_dispatch_call_pc": "0x48008a90"},
                ],
                "loop": "ascending from start level to end level; skip null state records; indirect-call callback_table[current_level]; stop on nonzero callback result",
                "special_return": -4,
                "special_return_handler_call_pc": "0x48009774",
                "special_return_handler_target": "0x48001a04",
                "power_handler_disassembly": "included as system_suspend_power_entry",
                "final_helper_call_pc": "0x48001b5c",
                "final_helper_target": "0x48016128",
                "final_indirect_branch_pc": "0x48001b70",
                "final_indirect_branch_register": "x0",
                "final_indirect_branch_target": "0x00000000000201b8",
                "final_target_region": "within the sun50iw9p1 SRAM A1 candidate region [0x20000,0x28000); live contents and code identity remain unverified",
                "el3_control_before_branch": {
                    "sctlr_el3_read_pc": "0x4801612c",
                    "sctlr_el3_clear_mask": "0x5",
                    "sctlr_el3_write_pc": "0x48016134",
                    "isb_pc": "0x48016138",
                    "mmu_enable_bit_cleared": True,
                    "data_cache_enable_bit_cleared": True,
                    "cache_maintenance_entry": "0x480160a8",
                },
                "cache_maintenance": {
                    "clidr_read_pc": "0x480160a8",
                    "cache_level_loop_pc": "0x48015fb8",
                    "csselr_write_pc": "0x48015fe4",
                    "ccsidr_read_pc": "0x48015fec",
                    "dc_isw_pc": "0x48016040",
                    "dc_cisw_pc": "0x48016060",
                    "dc_csw_pc": "0x48016080",
                    "dispatch_index": 1,
                    "dispatch_selector_pc": "0x4801613c",
                    "dispatch_block_base": "0x48016038",
                    "dispatch_block_stride_bytes": 32,
                    "selected_block": "0x48016058",
                    "selected_operation_pc": "0x48016060",
                    "selected_operation": "DC CISW, X11 (clean + invalidate by set/way)",
                    "dsb_before_operation_pc": "0x48016014",
                    "dsb_after_loop_pc": "0x4801602c",
                    "isb_after_loop_pc": "0x48016030",
                    "interpretation": "The matched static path sets dispatch index 1, selecting the CISW opcode block. CLIDR LoC, CCSIDR geometry, cache level count and set/way iterations remain hardware-derived and were not dynamically sampled.",
                },
                "ordinary_powerdown_path": {
                    "helper": "0x48015d70",
                    "dsb_pc": "0x48015d70",
                    "wfi_pc": "0x48015d74",
                    "wfi_loop_branch_pc": "0x48015d78",
                    "sequence": "DSB SY; WFI; branch back to WFI",
                },
                "copied_sram_standby_image": {
                    "copy_regions": [
                        {"source": "[0x4800c220, 0x48015630)", "destination": "[0x20000, 0x29410)", "length": "0x9410", "condition": "always", "kind": "standby code/data image"},
                        {"source": "[0x4803cb90, 0x4803cbc0)", "destination": "[0x20080, 0x200b0)", "length": "0x30", "condition": "always", "kind": "auxiliary runtime context; source lies outside the monitor file payload"},
                        {"source": "[0x48000030, 0x480000b0)", "destination": "[0x20000, 0x20080)", "length": "0x80", "condition": "always", "kind": "BL31 header/boot-context prefix"},
                        {"source": "[0x4801b380, 0x4801b400)", "destination": "[0x20134, 0x201b4)", "length": "0x80", "condition": "conditional on saved power-mode/global state"},
                        {"source": "[0x4801b308, 0x4801b368)", "destination": "[0x200d4, 0x20134)", "length": "0x60", "condition": "conditional on saved power-mode/global state"}
                    ],
                    "memcpy_target": "0x4800aa80",
                    "memcpy_call_pcs": ["0x48001a2c", "0x48001a48", "0x48001aa8", "0x48001b10", "0x48001b30"],
                    "runtime_entry": "0x000201b8",
                    "source_entry": "0x4800c3d8",
                    "entry_source_offset": "0x1b8",
                    "scratch_source_range": "[0x48015410, 0x48015569)",
                    "scratch_runtime_range": "[0x291f0, 0x29349)",
                    "stack_setup_source": "0x480140a0",
                    "mapped_stack_setup": "0x00027e80",
                    "stack_top_literal": "0x00057ff0",
                    "saved_wakeup_return_address": "0x48015d14",
                    "saved_wakeup_return_context_offset": "0xc4",
                    "rtc_standby_flag_register": "0x070001f8",
                    "rtc_standby_flag_value": "0x00010000",
                    "rtc_soft_entry_register": "0x070001fc",
                    "rtc_soft_entry_value_source": "context + 0xc4",
                    "wfi_in_source_blob": ["0x4800c50c", "0x4800c550"],
                    "clock_save_restore": {
                        "clock_context_source": "0x48015414",
                        "saved_ccu_registers": [
                            {"address": "0x03001500", "reference_name": "CPUX_AXI_CFG_REG", "saved_mask": "0x00000303"},
                            {"address": "0x03001510", "reference_name": "PSI_AHB1_AHB2_CFG", "saved_mask": "0x0003031f"},
                            {"address": "0x0300151c", "reference_name": "AHB3_CFG", "saved_mask": "0x0003031f"},
                            {"address": "0x03001520", "reference_name": "APB1_CFG", "saved_mask": "0x00000303"},
                            {"address": "0x03001524", "reference_name": "APB2_CFG", "saved_mask": "0x00000303"}
                        ],
                        "pll_cpux": {
                            "control_register": "0x03001000",
                            "saved_factor_mask": "0x0003ff03",
                            "standby_clear_enable_bit31": True,
                            "standby_clear_lock_enable_bit29": True,
                            "resume_restore_factors": True,
                            "resume_set_enable_bit31": True,
                            "resume_set_lock_enable_bit29": True,
                            "resume_poll_lock_bit28": True
                        },
                        "r_prcm_pll_ldo_key": {
                            "address": "0x07010244",
                            "block": "R_PRCM base 0x07010000 + offset 0x244",
                            "standby_high_byte_value": "0xa7",
                            "resume_clears_high_byte": True,
                            "reference_identification": "HookedBehemoth/SenkOS sun50iw9/H616 suspend notes identify R_PRCM+0x244 as PLL LDO key 0xa7",
                            "provenance_limit": "same-family reference only; exact OEM BL31 source revision and live register response are not available"
                        },
                        "context_gpio_configuration": {
                            "pin_config_offsets": ["0xd4", "0xec"],
                            "helper": "0x48013620",
                            "calls": ["0x48011d2c", "0x48011d6c"],
                            "note": "context-provided pin configurations are statically passed to a pad configuration helper; no pad writes were performed"
                        },
                        "conditional_mode2_path": {
                            "condition": "saved mode word == 2",
                            "bus_registers": ["0x03001510", "0x07010000", "0x07010010"],
                            "bus_actions": "set bits 25:24 to 10 in all three registers",
                            "rtc_xo_control": {
                                "address": "0x07000160",
                                "block": "sun50iw9 RTC CCU",
                                "register_name": "XO_CTRL_REG",
                                "standby_actions": "set bit31; clear bit1",
                                "reference_identification": "radxa/allwinner-bsp sun50iw9 RTC CCU header names offset 0x160 XO_CTRL_REG; SenkOS suspend notes document bit31 set and bit1 clear",
                                "provenance_limit": "same-family source cross-reference, not a live RG34XX readback"
                            },
                            "interpretation": "mode-2 standby branch selects low-power bus mux fields and changes RTC XO control"
                        },
                        "resume_lock_poll_pc": "0x48011e7c",
                        "resume_post_lock_settle_call_pc": "0x48011ec0"
                    },
                    "standby_integrity_checksum": {
                        "helper": "0x48011b78",
                        "algorithm": "32-bit additive sum over 32-bit words; pointer increments by 4",
                        "range_descriptor": "context +0xb0 = start pointer; context +0xb4 = byte length",
                        "enable_flag": "context +0xc0",
                        "initial_descriptor": {
                            "payload_address": "0x4801a000",
                            "base_address": "0x40000000",
                            "length_bytes": 256,
                            "end_exclusive": "0x40000100",
                            "enabled": True,
                            "adjacent_string": "chipid",
                            "base_load_pc": "0x48001a68",
                            "base_context_store_pc": "0x48001a6c",
                            "length_load_pc": "0x48001a74",
                            "length_context_store_pc": "0x48001a78",
                            "enable_load_pc": "0x48001a5c",
                            "enable_context_store_pc": "0x48001a60",
                            "word_count": 64,
                            "payload_values_are_initial_literals": True,
                            "runtime_mutation_before_use": "not established",
                        },
                        "checked_range_bytes": 256,
                        "checked_range_word_count": 64,
                        "runtime_descriptor_writer": {
                            "service_name": "arm_svc",
                            "service_name_address": "0x48016ad9",
                            "handler_record_address": "0x48018ca8",
                            "handler_address": "0x480035d0",
                            "writer_address": "0x480022fc",
                            "writer_call_pc": "0x48003b94",
                            "smc_function_ids": ["0x80000064", "0xc0000064"],
                            "smc32_dispatch_compare_branch_pc": "0x4800372c",
                            "smc64_dispatch_compare_branch_pc": "0x48003a04",
                            "writer_argument_mapping": {
                                "smc_arg1": "enable byte at descriptor +0x8",
                                "smc_arg2": "checksum start address at descriptor +0x0",
                                "smc_arg3": "checksum length in bytes at descriptor +0x4",
                            },
                            "runtime_invocation_on_target": "not established; no EL3 SMC trace collected",
                        },
                        "initial_call_pc": "0x4800c448",
                        "saved_sum_field": "context +0xb8",
                        "resume_call_pc": "0x4800c6c4",
                        "resumed_sum_field": "context +0xbc",
                        "comparison_pc": "0x4800c6d8",
                        "success_branch_pc": "0x4800c6dc",
                        "failure_code": "0x88000001",
                        "failure_write_pc": "0x4800c6e8",
                        "failure_write_register": "RTC/system scratch at address held in x20 (base 0x07000108 in this path)",
                        "failure_path": "unconditional branch to self at 0x4800c6ec; fail-stop",
                        "range_identity_limit": "the matched payload's initial descriptor is [0x40000000,0x40000100) (256 bytes, 64 words), adjacent to the string 'chipid'. The arm_svc handler exposes writer FIDs 0x80000064 and 0xc0000064 with arguments (enable, start, length), so this descriptor can be changed before SYSTEM_SUSPEND copies it into context. Actual call occurrence, final values and live DRAM contents are unmeasured. This is not the full 0x9410-byte SRAM standby image.",
                    },
                    "dram_retention_snapshot_copy": {
                        "rtc_pointer_register": "0x07000104 (RTC GP_DATA1; same-family RTC GP_DATA register window begins at +0x100)",
                        "rtc_pointer_store_pc": "0x48001abc",
                        "sleep_path_selection": {
                            "context_pointer_slot": "0x48014668",
                            "flags_word_offset": "0xcc",
                            "count_word_offset": "0xc8",
                            "flag_bit0_dispatch": {
                                "pc": "0x4800c4ec",
                                "instruction": "TBZ W0,#0,0x4800c530",
                                "bit0_clear": "continue to bit1 dispatch",
                                "bit0_set": "read context+0xc8 and select direct WFI-or-counted-delay path"
                            },
                            "bit0_clear_modes": {
                                "bit1_clear": {
                                    "mode": "ordinary_wfi_wake_poll",
                                    "wake_setup_call_pc": "0x4800c53c",
                                    "wake_setup_helper": "0x48013df0",
                                    "scr_el3_write_pc": "0x4800c544",
                                    "wfi_pc": "0x4800c550",
                                    "wake_poll_call_pc": "0x4800c568",
                                    "wake_poll_helper": "0x48013ee8",
                                    "repeat_when": "poll helper returns W0=0; CBZ at 0x4800c56c returns to WFI at 0x4800c540",
                                    "exit_when": "poll helper returns nonzero",
                                    "runtime_selection": "not observed"
                                },
                                "bit1_set": {
                                    "mode": "rtc_soft_entry",
                                    "dispatch_pc": "0x4800c530",
                                    "rtc_standby_flag_address": "0x070001f8",
                                    "rtc_standby_flag_value": "0x00010000",
                                    "rtc_standby_flag_store_pc": "0x4800c598",
                                    "return_pc_source": "context+0xc4",
                                    "rtc_return_pc_address": "0x070001fc",
                                    "rtc_return_pc_store_pc": "0x4800c5b8",
                                    "additional_rtc_context_addresses": ["0x07000100", "0x0700010c", "0x07000118", "0x0700011c"],
                                    "continuation_branch_pc": "0x4800c5fc",
                                    "continuation_target": "0x48012670",
                                    "continuation_dispatch": {
                                        "helper": "0x48012070",
                                        "call_pc": "0x480126a0",
                                        "context_fields_combined": ["+0x80", "+0x88", "+0x8c", "+0x90", "+0x98", "+0xa4"],
                                        "post_call_pc": "0x480126a4",
                                        "post_call_behavior": "unconditional self-branch if helper returns",
                                        "interpretation_limit": "the helper's final platform action and whether it returns are not dynamically observed; do not label this as PMIC power-off or Boot0 entry without further evidence"
                                    },
                                    "runtime_selection": "not observed"
                                }
                            },
                            "bit0_set_modes": {
                                "count_zero": {
                                    "mode": "single_wfi_then_return",
                                    "count_source": "context+0xc8",
                                    "scr_el3_write_pc": "0x4800c500",
                                    "wfi_pc": "0x4800c50c",
                                    "return_pc": "0x4800c528",
                                    "runtime_selection": "not observed"
                                },
                                "count_nonzero": {
                                    "mode": "counted_delay_then_return_without_wfi",
                                    "count_source": "context+0xc8",
                                    "scale": 16,
                                    "scale_instruction_pc": "0x4800c604",
                                    "loop_branch_pc": "0x4800c610",
                                    "loop_target": "0x48014078",
                                    "loop_body": "subs x0,x0,#1; b.hi",
                                    "runtime_selection": "not observed"
                                }
                            },
                            "runtime_context_values": "not sampled; no SMC/MMIO/runtime trace issued"
                        },
                        "buffer_address": "0x4801b400",
                        "buffer_interval": "[0x4801b400,0x4801b680)",
                        "buffer_bytes": 640,
                        "buffer_words": 160,
                        "matched_monitor_payload_end": "0x%08x" % (BASE + len(raw)),
                        "buffer_outside_matched_monitor_file_payload": True,
                        "standby_snapshot": {
                            "call_chain": [
                                "0x4800c490 -> 0x48011b40",
                                "0x48011b50 -> 0x48011920",
                                "0x48011928 -> 0x48011710"
                            ],
                            "worker": "0x48011710",
                            "selector_context_offset": "0x1c",
                            "skip_when": "context +0x1c bit0 is set",
                            "fixed_dram_segment": "[0x40000000,0x40000140)",
                            "fixed_segment_saved_to": "[0x4801b400,0x4801b540)",
                            "dynamic_segment_base": "0x40000000 + ((selector_MiB >> 1) << 20) ; DRAM_BASE + total_dram_bytes/2",
                            "dynamic_segment_role": "second 0x140-byte snapshot window at the midpoint of total DRAM capacity, not an arbitrary 1-MiB bank",
                            "selector_units": "MiB of total DRAM capacity",
                            "captured_memory_map_crosscheck": {
                                "target_linux_system_ram": "[0x40000000,0x80000000)",
                                "reported_capacity_bytes": 1073741824,
                                "reported_capacity_mib": 1024,
                                "derived_second_window_candidate": "0x60000000",
                                "runtime_context_selector_read": False
                            },
                            "independent_h700_source_crosscheck": {
                                "repository": "kailashrs/H700_rocknix_enhancement",
                                "commit": "363b292f8fbb1bbce87f5738dba05641ef870e28",
                                "files": ["suspend-stub/src/main.c", "suspend-stub/src/dram/dram_dw_helpers.c"],
                                "equivalent_formula": "CFG_SYS_SDRAM_BASE + mctl_calc_size(config) / 2",
                                "saved_window_sizes": [320, 320],
                                "scope_limit": "separate custom SRAM/WFI implementation for RG34XX-SP 2-GiB LPDDR4; algorithm cross-check only, not current target runtime data or stock OEM PMIC path"
                            },
                            "selector_derivation": {
                                "helper": "0x4800c730",
                                "call_pc": "0x48011990",
                                "precomputed_override": "context +0x1c bit31 set bypasses helper",
                                "inputs": {
                                    "context_word_0x18": {
                                        "bits_4_11": "add to exponent",
                                        "bits_12_13": "add to exponent",
                                        "bits_14_15": "add to exponent",
                                        "bits_0_3": "add to exponent"
                                    },
                                    "context_word_0x1c": {
                                        "bits_12_15": "add to exponent",
                                        "bits_0_3_zero": "select exponent bias 0x12; nonzero selects 0x13"
                                    },
                                    "context_halfword_0x7a": "low three bits gate a 3/4 scaling adjustment unless context+0x1c bits31:30 encode 2",
                                    "output": "total DRAM capacity selector in MiB; caller stores it in context+0x1c bits16..30, then uses selector>>1 as the midpoint offset in MiB"
                                },
                                "controller_exception": {
                                    "register": "0x03006200",
                                    "low16_values": ["0x5c00", "0x5d00"],
                                    "size_threshold": "0x800",
                                    "behavior": "for these two controller IDs, a selector result greater than 0x800 skips rewriting context+0x1c"
                                }
                            },
                            "dynamic_segment_bytes": 320,
                            "dynamic_segment_saved_to": "[0x4801b540,0x4801b680)",
                            "copy_direction": "DRAM -> RTC-GP_DATA1-addressed scratch buffer",
                            "normal_path_words": 160,
                            "normal_path_total_bytes": 640,
                            "alternate_layout_condition": "context +0x4 == 4",
                            "alternate_layout_branch_targets": ["0x480118d0", "0x480118f8"],
                            "alternate_layout": "strided addressing path; not normalized as a contiguous memcpy"
                        },
                        "resume_restore": {
                            "call_chain": [
                                "0x4800c658 -> 0x48011b58",
                                "0x48011b60 -> 0x48011b10",
                                "0x48011b20 -> 0x48011938"
                            ],
                            "worker": "0x48011938",
                            "rtc_pointer_load": "0x07000104",
                            "restore_gate": {
                                "helper": "0x48011320",
                                "call_pc": "0x48011974",
                                "branch_pc": "0x4801197c",
                                "skip_copy_when": "helper returns zero; CBZ branches to 0x48011a70",
                                "helper_calls": [
                                    {"pc":"0x48011330","target":"0x480111a0"},
                                    {"pc":"0x48011338","target":"0x480115c0"}
                                ],
                                "return_value": "the second helper's W0 result for context+0x4 != 4; otherwise the first 32-bit word at DRAM 0x40000000",
                                "alternate_layout_probe": "context+0x4 == 4 causes helper to load [0x40000000] and use that value as the copy-enable predicate",
                                "runtime_gate_result": "not observed",
                                "status_probe": {
                                    "helper": "0x48011360",
                                    "context_flags_word_offset": "0x6c",
                                    "tested_flag_bits": [19,20,21,22,23],
                                    "individual_probe_helpers": [
                                        {"target":"0x4800e2e0","max_attempts":5},
                                        {"target":"0x4800e500","max_attempts":5},
                                        {"target":"0x4800eba0","max_attempts":5},
                                        {"target":"0x4800e720","max_attempts":5}
                                    ],
                                    "common_setup_calls": [
                                        {"pc":"0x48011370","target":"0x4800dfe8"},
                                        {"pc":"0x48011378","target":"0x4800c9e8"}
                                    ],
                                    "success_epilogue_helper": "0x4800d500",
                                    "success_epilogue_call_pc": "0x48011480",
                                    "failure_return": "W0=0 at 0x48011520",
                                    "outer_retry": {
                                        "counter_address":"0x48015410",
                                        "maximum_attempts":10,
                                        "reenter_pc":"0x480114f4",
                                        "reenter_target":"0x48011320",
                                        "failure_when_limit_reached":"0x48011520"
                                    },
                                    "flag_meaning": "context+0x6c bits control which status probes run; exact bit-to-DRAM-subsystem mapping is not yet identified",
                                    "runtime_gate_result": "not observed"
                                },
                                "subordinate_calls": [
                                    {"pc":"0x48011640","target":"0x48010f98"},
                                    {"pc":"0x4801166c","target":"0x48011360"}
                                ],
                                "preceding_dram_clock_reinitialization": {
                                    "helper":"0x480111a0",
                                    "call_pc":"0x48011330",
                                    "mmio_registers": {
                                        "0x03001540":"CCU MBUS_CFG (+0x540); helper clears clock-gating/reset bits31/30",
                                        "0x0300180c":"CCU DRAM_BGR (+0x80c); helper clears DRAM_GATING bit0 and DRAM_RST bit16 before later re-enabling",
                                        "0x03001010":"CCU PLL_DDR0_CTRL (+0x10); helper disables PLL, composes factors from context[0], re-enables and polls LOCK bit28",
                                        "0x03001800":"CCU DRAM_CLK (+0x800); helper asserts module reset and reconfigures the DRAM clock"
                                    },
                                    "family_reference": "H616 CCU register map only; H700/sun50iw9 active bit semantics require target-specific confirmation"
                                },
                                "restore_state_staging_helper": {
                                    "helper":"0x480115c0",
                                    "calls":["0x48010f98","0x48011360"],
                                    "mmio_addresses":[
                                        "0x047fa008","0x047fa014","0x047fa020","0x047fa024","0x047fa028",
                                        "0x047fa050","0x047fa500","0x047fb000","0x047fb00c","0x047fb030",
                                        "0x047fb038","0x047fb060","0x047fb180","0x047fb1a0","0x047fb1b0",
                                        "0x047fb1c0","0x047fb250","0x047fb320","0x047fb324",
                                        "0x047fd180","0x047fe180","0x047ff180"
                                    ],
                                    "address_construction": "MOVK W/X,#0x47f,LSL #16 builds base 0x047f0000; low 16-bit MOV immediates form these register addresses",
                                    "same_family_h616_memory_map": {
                                        "msi_ctrl_window":"[0x047fa000,0x047fb000)",
                                        "dram_ctrl_window":"[0x047fb000,0x04800000)",
                                        "phy_ctrl_window":"[0x04800000,0x05000000)",
                                        "source":"Allwinner H616 User Manual v1.0, system memory map page 31; family cross-reference only"
                                    },
                                    "target_limit": "H700/sun50iw9 active register aperture and per-offset semantics are not verified by a target register readback; do not classify these as DRAM RAM buffers"
                                }
                            },
                            "mode_dependent_controller_setup": {
                                "dram_ctrl_helper": {
                                    "address":"0x4800c9e8",
                                    "call_pc":"0x48011378",
                                    "window_end_exclusive":"0x4800cefc",
                                    "context_mode_offset":"0x4",
                                    "mode_branches":[3,4,7,8],
                                    "register_window":"[0x047fb000,0x04800000)",
                                    "observed_registers":["0x047fb00c","0x047fb004","0x047fb010","0x047fb014","0x047fb1b0","0x047fb1bc","0x047fb030","0x047fb320","0x047fb324"],
                                    "behavior":"writes context-supplied mode parameters to DRAM_CTRL command/config registers and polls status/busy bits; mode branches use different command values",
                                    "runtime_result":"not observed"
                                },
                                "dram_phy_helper": {
                                    "address":"0x4800dfe8",
                                    "call_pc":"0x48011370",
                                    "window_end_exclusive":"0x4800e2e0",
                                    "context_mode_offset":"0x4",
                                    "primary_registers":["0x0480003c","0x04800014","0x0480035c","0x04800360","0x04800368","0x04800374","0x0480014c","0x04800180"],
                                    "family_register_window":"[0x04800000,0x05000000) PHY_CTRL",
                                    "additional_msi_ctrl_register":"0x047fa500",
                                    "behavior":"mode-dependent PHY/control setup and status polling; some branches also alter MSI_CTRL parameter 0x047fa500",
                                    "runtime_result":"not observed"
                                }
                            },
                            "controller_configuration_fallback": {
                                "condition_pc": "0x480119d0",
                                "condition_instruction": "TBZ W0,#27; taken when context +0x1c bit27 is clear",
                                "branch_target": "0x48011ae0",
                                "helper_call_pc": "0x48011ae0",
                                "helper": "0x4800c7a8",
                                "helper_window": "[0x4800c7a8,0x4800c964)",
                                "register_window": "[0x047fa000,0x047fb000)",
                                "family_reference": "H616 memory map labels this peripheral window MSI_CTRL; H700 target-specific readback not performed",
                                "writes": "multiple constant STR writes to MSI_CTRL register offsets, including 0x00c, 0x200, 0x210, 0x244, 0x260, 0x270, 0x290, 0x370, 0x3a0, 0x3a4, 0x460, 0x480 and 0x484",
                                "purpose": "fallback controller configuration path; exact meaning of each register field is not inferred"
                            },
                            "copy_direction": "scratch buffer -> DRAM",
                            "fixed_dram_segment": "[0x40000000,0x40000140)",
                            "dynamic_segment_base": "0x40000000 + ((selector_MiB >> 1) << 20) ; DRAM_BASE + total_dram_bytes/2",
                            "dynamic_segment_role": "second 0x140-byte snapshot window at the midpoint of total DRAM capacity",
                            "dynamic_segment_bytes": 320,
                            "normal_path_total_bytes": 640,
                            "alternate_layout_condition": "context +0x4 == 4",
                            "alternate_layout_branch_targets": ["0x48011a80", "0x48011aa8"]
                        },
                        "relationship_to_default_checksum": "default checksum interval [0x40000000,0x40000100) lies within the first 0x140-byte snapshot segment; this overlap does not establish firmware design intent or the final SMC-overridden checksum range",
                        "runtime_limits": "RTC GP_DATA1 live value, dynamic selector, scratch-buffer ownership/content and actual pre/post-suspend execution are not measured; no SMC or MMIO was issued"
                    },
                    "wake_source_helpers": {
                        "aggregate_function": "0x48013ee8",
                        "gpio_configuration_function": "0x48013df0",
                        "gic_pending_query": {
                            "function": "0x48013190",
                            "register_base": "0x03021200",
                            "register": "GICD_ISPENDR",
                            "operation": "word_index = irq >> 5; bit_index = irq & 31; read pending bit from ISPENDR[word_index]"
                        },
                        "ir_fifo_drain": {
                            "function": "0x480131b8",
                            "status_register": "0x07040030",
                            "fifo_register": "0x07040020",
                            "status_ack": "writes low status byte back to status register",
                            "fifo_limit": "0xff entries",
                            "queue_context": "0x48016438",
                            "meaning": "drains IR receive FIFO bytes into standby context queue"
                        },
                        "gpio_pin_name_decoder": {
                            "function": "0x48013588",
                            "format": "ASCII bank letter followed by one or two decimal digits; return bank<<16 | pin; empty name -> -1"
                        },
                        "gpio_read": {
                            "function": "0x480135d8",
                            "data_register_offset": "0x10 + bank * 9 * 4",
                            "normal_pio_base": "0x0300b000 for bank < 10",
                            "r_pio_base": "0x07022000 for bank >= 10",
                            "operation": "read DAT and test requested pin bit"
                        },
                        "gpio_pad_config": {
                            "function": "0x48013620",
                            "register_families": ["PIO CFG", "PIO DAT", "PIO drive", "PIO pull"],
                            "operation": "decode bank/pin and apply context-supplied mux, pull, drive and data fields",
                            "meaning": "static helper contains writes; no target call was executed"
                        },
                        "wake_poll_edges": [
                            {"pc": "0x48013f14", "target": "0x480131b8", "kind": "IR FIFO capture"},
                            {"pc": "0x48013f48", "target": "0x48013588", "kind": "parse GPIO name"},
                            {"pc": "0x48013f54", "target": "0x480135d8", "kind": "sample GPIO DAT"},
                            {"pc": "0x48013fe4", "target": "0x48013190", "kind": "query GIC pending bit"}
                        ],
                        "runtime_limit": "static matching-binary paths only; no IR FIFO, GIC pending, GPIO data or pinmux register was probed on device"
                    },
                    "cpux_axi_clock_source_transition": {
                        "register_candidate": "0x03001500",
                        "register_name_reference": "CPUX_AXI_CFG_REG (H616 reference manual / Linux CCU description)",
                        "standby_callsite": "0x4800c47c",
                        "resume_callsite": "0x4800c69c",
                        "helper_target": "0x48011ff8",
                        "busy_wait": {
                            "wrapper": "0x48011ff8",
                            "wrapper_shift": "lsl w0, w0, #2",
                            "loop_target": "0x48014078",
                            "loop_body": "subs x0, x0, #1; b.hi 0x48014078; ret",
                            "standby_argument": 10,
                            "resume_argument": 10,
                            "effective_iterations_each_call": 40,
                            "time_unit": "unknown; no clock-frequency/calibration conversion asserted",
                        },
                        "standby_read_pc": "0x4800c470",
                        "standby_clear_pc": "0x4800c474",
                        "standby_write_pc": "0x4800c478",
                        "standby_mask": "0xfcffffff",
                        "resume_read_pc": "0x4800c690",
                        "resume_set_pc": "0x4800c694",
                        "resume_write_pc": "0x4800c698",
                        "resume_mask": "0x03000000",
                        "field_reference": "H616 manual lists CLK_SRC_SEL bits 26:24",
                        "bit26": "preserved by both standby and resume masks",
                        "interpretation_limit": "bits 25:24 are cleared on standby and set on resume; exact mux value/source cannot be inferred without live bit26 and register readback; this does not prove CPU DVFS",
                    },
                    "wakeup_return": {
                        "saved_context_offset": "0xc4",
                        "saved_return_pc": "0x48015d14",
                        "rtc_soft_entry_register": "0x070001fc",
                        "rtc_store_pc": "0x4800c5b8",
                        "restore_load_pc": "0x4800c5a8",
                        "resume_blr_pc": "0x4800c6a8",
                        "resume_blr_register": "x22",
                        "continuation": "restore SCTLR_EL3, VBAR_EL3, DAIF and stack selection, then branch back into BL31 PSCI continuation",
                    },
                    "sram_map_note": "main image spans SRAM A1 and the start of SRAM C; the mapped stack top is in SRAM C",
                    "runtime_caveat": "copy destinations and relocated entry are statically reconstructed; live SRAM_C ownership, conditional context source values, RTC behavior and successful suspend/wakeup are not measured"
                },
            },
            "interpretation": "eight legacy affinst/system power callbacks followed by a vendor get_sys_suspend_power_state extension; dispatch offsets and the exact embedded getter string identify slot 8",
        },
        "callback": {
            "address": "0x4800254c",
            "call_pc": "0x4800255c",
            "low_level_target": "0x48002d78",
            "condition": "W3 == 0 reaches low-level CPU_ON sequence; W3 != 0 skips it",
        },
        "low_level_cpu_on": {
            "address": "0x48002d78",
            "argument_use": "W0 target core index; X1 non-secure entry address",
            "rvbar_helper": "0x48002d30",
            "soc_selector": "0x48002d18",
            "rvbar_selection": {
                "selector_register": "0x03000024 (SYS_CFG VER_REG; H616 family reference)",
                "selector_mask": "0x7",
                "bl31_rule": "low3 == 0 -> 0x09010040 + core*8; low3 != 0 -> 0x08100040 + core*8",
                "native_spl_rule": "low3 == 2 -> 0x08100040; otherwise -> 0x09010040",
                "matching_low3_values": matching_selector_values,
                "mismatching_low3_values": mismatching_selector_values,
                "compatibility_status": "UNRESOLVED_UNTIL_SELECTOR_READBACK",
                "mismatch_implication": "For low3 values 1,3,4,5,6,7, the native SPL primary RVBAR base differs from the BL31 later CPU_ON helper base; this is a potential cross-stage incompatibility, not proof that the tested device has one of these values.",
                "device_low3_value": "UNKNOWN; userspace /dev/mem read failed with EFAULT; requires a trusted read-only path",
                "native_spl_source_commit": "cbe253a43f46cf551cc9a6c79a84015bde3686cf",
            },
            "registers": {
                "C0_RST_CTRL": "0x09010000",
                "C0_CTRL_REG0": "0x09010010",
                "AON_POWERON_RESET": "0x07000440",
                "AON_CLAMP": "0x07000444",
                "DBG_REG0": "0x090100c0",
            },
            "sequence": [
                "program per-core RVBAR low and clear high word",
                "assert target core reset",
                "assert target power-on reset",
                "set target AArch64 mode",
                "apply target power",
                "release target output clamp",
                "deassert target power-on reset",
                "deassert target core reset",
                "assert target DBGPWRUPD",
            ],
        },
        "embedded_strings": [value.decode() for value in STRINGS],
        "interpretation": [
            "The matched BL31 registers a nine-entry platform-ops table at 0x480165f8 through 0x48009dec -> 0x480029bc.",
            "The first eight entries match the legacy Allwinner TF-A plat_pm_ops_t order: affinst_standby, affinst_on, affinst_off, affinst_suspend, affinst_on_finish, affinst_suspend_finish, system_off and system_reset.",
            "The ninth entry is the vendor get_sys_suspend_power_state extension: the exact member string is present, SYSTEM_SUSPEND loads table byte offset +0x40 and indirectly calls the function at 0x48002544.",
            "The getter returns encoded power state 0x02010000 and its caller passes that value to transition function 0x48008d98.",
            "Slots 0-5 are independently selected by matching table byte offsets and indirect call sites; slot 7 references Sunxi System Reset messages and calls reset helper 0x48001ec8, while slot 6 calls power-off helper 0x48001ed8.",
            "Slot 1 affinst_on reaches CPU_ON helper 0x48002d78; that later callback path is not evidence of automatic secondary release at initial BL31-to-BL33 handoff.",
            "The pinned SPL and BL31 CPU_ON helper RVBAR selector rules agree only for VER_REG[2:0] values 0 and 2; values 1,3,4,5,6,7 select different RVBAR banks. The live selector is unknown, so target compatibility remains unresolved.",
            "Slot 3 affinst_suspend contains the conditional CCU/AON save helper; slot 5 affinst_suspend_finish contains the conditional restore helper and tail-branches to slot 4 affinst_on_finish.",
            "These are static binary ABI/control-flow findings. They do not prove suspend/resume, CPU_ON, system-off or system-reset execution on the tested device.",
            "CCU save/restore helpers do not establish a BL33 startup PLL transition or an exposed CPU DVFS API.",
            "The exact vendor TF-A source commit is not recovered; effective callback semantics are identified from table order, dispatcher offsets, embedded strings and function behavior.",
            "The live VER_REG selector value, secondary A53 reset/hold state and BL31-to-BL33 memory ownership remain runtime questions.",
            "No hardware MMIO, flash, boot-media write or payload execution was performed.",
        ],
    }

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n",
                        encoding="utf-8")
    disassembly_path = args.out.parent / "PSCI-CALLBACK-DISASSEMBLY.txt"
    disassembly_path.write_text(render_disassembly(raw), encoding="utf-8")
    markdown = [
        "# Matched BL31 legacy nine-member PSCI platform-ops audit", "",
        "- Monitor: 107,216 bytes; SHA-256 `%s`." % digest,
        "- Platform-ops table `0x480165f8` has nine 64-bit entries: affinst_standby, affinst_on, affinst_off, affinst_suspend, affinst_on_finish, affinst_suspend_finish, system_off, system_reset, get_sys_suspend_power_state.",
        "- Slots 0–5 are selected by dispatcher loads at table offsets +0x00, +0x08, +0x10, +0x18, +0x20 and +0x28; their load/call sites are pinned in the JSON report.",
        "- SMC64 FID `0xC4000004` maps through the fast-call table to `PSCI_AFFINITY_INFO` handler `0x480097e0` (the standard PSCI SMC64 function ID). The common dispatcher maps SMC `X1/X2` to handler `X0/X1`; after affinity validation, the handler truncates target MPIDR Aff0 at `0x4800982c` and passes that core index to CPU-state helper `0x48002eb8` via trampoline `0x480029b8`. The helper polls `C0_CPU_STATUS` at `0x09010080`, then reads/writes `DBG_REG0` (`0x090100c0`), AON clamp-side state (`0x07000444`) and `C0_RST_CTRL` (`0x09010000`). It also clears bit 8 and later sets bit 0 in a per-core word at `0x09010060 + 4*core`, sets bit 1 at `0x07000470 + 4*core`, and conditionally writes `0xff` at `0x70000450 + 4*core`; the H700 field semantics of these per-core words are not established. This is a callable SMC path, not initial-handoff activity, and it is not a passive register probe.",
        "- Slot 1 affinst_on reaches CPU_ON helper `0x48002d78`; slot 3 affinst_suspend saves CCU state through `0x48001790`; slot 5 affinst_suspend_finish restores via `0x480018d8` and tail-branches to slot 4 affinst_on_finish.",
        "- Slot 7 system_reset references `Sunxi System Reset` messages and calls helper `0x48001ec8`; slot 6 system_off calls helper `0x48001ed8`.",
        "- Both PSCI power paths call `0x48001db8`, which resolves `/aliases/pmu0`, reads its `reg` property into runtime global `0x4801b684`, resolves the parent TWI node, reads its `reg` property and publishes the controller base via `0x4801b68c` → `0x4801b300`.",
        "- The exact matched TOC1 DTB resolves PMU `reg=0x34` for `x-powers,axp2202`; its parent node is `twi5` with `reg` cells `[0,0x07081400,0,0x400]`. The controller base is therefore `0x07081400` (R-TWI0), and the low-level helper loads that base from `0x4801b300`. This is static FDT/dataflow evidence, not a live TWI transaction.",
        "- PMIC transfer helper `0x48001094` takes operation in w0 (1=write, otherwise read), slave address in w1, register in w2 and a one-byte buffer pointer in x3; it uses the FDT-derived controller context at `0x4801b300` and returns status in w0 (0 success, nonzero error codes). The inspected PSCI PMIC callsites do not branch on that return before consuming the data buffer, so transaction success/error propagation is not established by the caller path.",
        "- AXP2202 variant detection reads PMU chip-ID register `0x03` (variant-A ID `0x01`) and extended-ID register `0x0e` (variant-B ID `0x02`). The system-off helper checks PMU status register `0x00`; battery-present bit 3 plus VBUS-good bit 5 returns the charger branch immediately. If battery is present but VBUS is not good, it clears bit 7 of register `0x41` (VBUS Insert IRQ enable), reads it back, and when bit 7 remains set polls register `0x00` up to 10 times (with an auxiliary read of register `0x0a`) for VBUS-good bit 5. It returns to normal shutdown if VBUS does not become good.",
        "- In that special branch the matched BL31 writes `0x08` to register `0xf0` (Allwinner AXP2202 BSP calls this DATA_BUFFER3 / SUNXI_CHARGING_FLAG), then sets bit 1 of register `0x27` and executes WFI. Allwinner U-Boot maps the charging flag to charger boot reason. This is a charger-mode restart path, not the ordinary soft-poweroff bit.",
        "- The normal/fallback AXP2202 branches set bit 0 of register `0x27`; the X-Powers AXP717 datasheet defines bit 0 as Soft PWROFF. The battery-present/no-VBUS register-0x41 cleanup and 10-iteration VBUS retry are statically decoded; WFI return/fallback is not runtime-proven, and TWI helper return status is not checked by the PSCI callsites.",
        "- A separate SYSTEM_OFF branch reads RTC GP_DATA2 at `0x07000108`; if it equals `0x0e`, it writes `0x02` and calls the same PMIC reset helper used by SYSTEM_RESET. Public Allwinner U-Boot source uses RTC GP_DATA2/index 2 for the FEL marker `0x5aa5a55a`, not `0x0e`; this is only a register-slot reuse clue and does not identify the origin or meaning of `0x0e`. The AXP2202 helper sets register `0x27` bit 1 and WFI, without writing the `0xf0=0x08` charger marker. The writer of `0x0e` remains unresolved.",
        "- If the PMU ID does not match AXP2202, the shared reset helper calls `0x480072c4`, which programs the SoC watchdog at `0x030090a0` (CFG=1, MODE=0x11, CTRL=0x14af); the caller then executes WFI. This is a watchdog reset fallback, not a PMIC poweroff path.",
        "- SYSTEM_SUSPEND loads slot 8 at byte offset +0x40 (PC `0x4800971c`), calls it indirectly (PC `0x48009744`), receives `0x02010000`, then enters transition `0x48008d98`.",
        "- Transition `0x48008d98` iterates affinity levels from start to end through callback map `0x48017d70`; the three wrappers `0x48008b84/0x48008ab8/0x48008a00` dispatch platform slot 3 `affinst_suspend`.",
        "- For system state `0x02010000`, slot 3's CCU-save branch returns `-4`; caller checks that sentinel and invokes power-entry target `0x48001a04` at `0x48009774`.",
        "- Ordinary suspend uses `0x48015d70`: `DSB SY` → `WFI` → branch back to WFI.",
        "- The special handler `0x48001a04` copies the 0x9410-byte standby image from `[0x4800c220,0x48015630)` to SRAM `[0x20000,0x29410)`, plus auxiliary/context blocks at SRAM offsets `0x80`, `0xd4`, and `0x134` (the latter two are conditional). Its optional integrity checksum is separate: the static default descriptor is a 256-byte range at `[0x40000000,0x40000100)`, adjacent to the string `chipid`; arm_svc SMC FIDs `0x80000064` / `0xc0000064` can override its enable/start/length before use.",
        "- The copied image entry at source `0x4800c3d8` maps exactly to branch target `0x201b8`; copied helper `0x480140a0` maps to `0x27e80` and loads SP `0x57ff0`.",
        "- The SRAM sleep dispatcher at `0x4800c4d0` selects modes from context `+0xcc`: bit0=0/bit1=0 configures wake sources and loops WFI→wake-poll (zero poll result repeats); bit0=0/bit1=1 enters RTC soft-entry, stores standby flag `0x10000` at `0x070001f8`, saves context `+0xc4` to `0x070001fc`, and branches to `0x48012670`; bit0=1 with context `+0xc8=0` performs one WFI; bit0=1 with `+0xc8!=0` executes a `+0xc8 × 16` counted busy loop without WFI. The runtime context values and selected branch remain unknown.",
        "- The RTC soft-entry continuation at `0x48012670` combines context fields `+0x80/+0x88/+0x8c/+0x90/+0x98/+0xa4`, calls helper `0x48012070`, and enters an unconditional self-loop at `0x480126a4` if that helper returns. The helper's final platform action is not yet identified; this branch must not be called PMIC power-off or Boot0 entry solely from its shape.",
        "- The relocated entry zeros its in-image scratch range `[0x291f0,0x29349)`, records wake-return address `0x48015d14` at context offset `0xc4`, and the copied RTC path writes flag `0x10000` to `0x070001f8` plus the saved return address to `0x070001fc`.",
        "- The main copy spans the SRAM A1 range and extends into SRAM C; the SP is also in SRAM C. This is a static copy/map reconstruction, not a live SRAM ownership or wakeup measurement.",
        "- The copied code changes `0x03001500` around standby/resume: it clears bits 25:24 with `0xfcffffff` before standby and sets `0x03000000` on resume, calling helper `0x48011ff8` on both paths. The H616 reference map describes offset `0x500` as CPUX_AXI_CFG_REG and CLK_SRC_SEL bits 26:24; bit 26 is preserved here, so the actual mux source remains unknown without live readback.",
        "- Wait helper `0x48011ff8` shifts its argument left by two and branches to `0x48014078`, whose body is `subs x0, x0, #1; b.hi` back to itself; standby and resume pass 10, yielding 40 decrement iterations each. This is a count-based busy wait, not a timer-backed delay; duration is unknown.",
        "- The clock-save path snapshots masked fields from `0x03001500/1510/151c/1520/1524` into PSCI context; H616 CCU references name these CPUX_AXI, PSI_AHB1_AHB2, AHB3, APB1 and APB2 configuration registers. It also saves PLL_CPUX factor bits with mask `0x0003ff03`, clears PLL enable bit31 and lock-enable bit29, and stages high byte `0xa7` at `0x07010244` (R_PRCM+0x244). Same-family H616/sun50iw9 suspend notes identify this as the PLL LDO key; this is a cross-reference, not live readback or exact OEM-source proof.",
        "- In the saved mode==2 branch the matched binary sets bits25:24 to `10b` in `0x03001510`, `0x07010000` and `0x07010010`, and sets bit31/clears bit1 at `0x07000160`. The sun50iw9 RTC CCU header names offset +0x160 `XO_CTRL_REG`; same-family suspend notes describe this bit31/bit1 operation. This remains family-reference identification, not device register verification.",
        "- Resume restores PLL_CPUX factors, sets enable bit31 and lock-enable bit29, polls lock bit28, then restores saved CCU fields. A mode==2 branch also touches `0x07010000`, `0x07010010` and `0x07000160`; the latter's exact standby role remains unknown.",
        "- Wake-source aggregation statically calls IR receive FIFO/status drain `0x480131b8`, GPIO name/read helpers `0x48013588/0x480135d8`, GPIO pad-config helper `0x48013620`, and GIC pending helper `0x48013190`. The latter reads GICD_ISPENDR at `0x03021200`, not an enable register. IR offsets `0x07040020/0x07040030` are in the H616 IR block; GPIO read/config use PIO `0x0300b000` or R_PIO `0x07022000`.",
        "- These are matched-binary wake-source preparation/polling paths; no pending interrupt, IR FIFO, GPIO level or pin configuration was probed or written on hardware.",
        "- Integrity helper `0x48011b78` calculates a wrapping 32-bit additive sum over caller-selected 32-bit words (pointer increments by 4). The static default descriptor at `0x4801a000` is start `0x40000000`, length `0x100`, enable `1`; the adjacent embedded string is `chipid`. An arm_svc-named handler at `0x480035d0` dispatches both SMC FIDs `0x80000064` and `0xc0000064` to writer `0x480022fc`, which stores SMC arguments 1/2/3 as enable/start/length. The special power-entry `0x48001a04` reads the descriptor into context before checksum. Consequently the 256-byte interval is only the static default; the final range can be overridden through SMC. No runtime SMC invocation or final target value has been captured. This checksum remains separate from the full `0x9410`-byte SRAM standby image.",
        "- The RTC soft-entry stores saved return PC `0x48015d14`; resume code loads it from context `+0xc4` and indirect-branches through x22 at `0x4800c6a8`. The return continuation restores SCTLR_EL3, VBAR_EL3, DAIF and stack selection before returning into BL31.",
        "- The effective ABI is the legacy Allwinner `plat_pm_ops_t` order with a vendor getter extension; the exact source commit is not identified.",

        "- Slot 1 affinst_on calls CPU_ON helper `0x48002d78` at `0x4800255c` when `W3 == 0`.",
        "- The exact embedded strings `psci_plat_pm_ops->get_sys_suspend_power_state` and `psci_system_suspend` are present in the matched monitor.",
        "- Raw slot 3 entry 0x48002878 contains the conditional CCU save call at 0x48002998 -> 0x48001790. Separate raw slot 5 entry 0x480026c4 contains the conditional CCU restore call at 0x48002858 -> 0x480018d8; its epilogue at 0x48002874 branches to raw slot 4 entry 0x48002680.",
        "- Full disassembly windows for all table entries and both CCU helpers are saved in PSCI-CALLBACK-DISASSEMBLY.txt for function-boundary/CFG review.",
        "- Slot 3 and slot 5 are identified as affinst_suspend and affinst_suspend_finish by the legacy dispatcher offsets; their branches are conditional and runtime execution/cold-boot reachability remain unproven. No BL33 startup clock transition or CPU DVFS support is established.",
        "- Low-level routine writes a per-core RVBAR and contains a CPU power/reset sequence; one SoC-selected variant uses `0x09010000`, `0x09010010`, `0x07000440`, `0x07000444` and `0x090100c0`.",
        "- RVBAR selector cross-check: BL31 uses VER_REG low3==0 for base 0x09010040, otherwise 0x08100040; pinned native SPL uses low3==2 for the alternate bank. Both agree only for selector values 0 and 2; the target value must be read.",
        "",
        "- Power-entry stores scratch-buffer pointer 0x4801b400 in RTC GP_DATA1 0x07000104. Before DRAM retraining, the matched BL31 copies 160 words (0x280 bytes) from two 0x140-byte source windows into this buffer; after retraining/resume, it copies them back. The first source is [0x40000000,0x40000140); the second begins at DRAM_BASE + total_DRAM_capacity/2. The capacity selector is stored in context +0x1c bits16..30; the copy code uses selector>>1 in MiB units. This exactly matches the independent H700 source formula CFG_SYS_SDRAM_BASE + mctl_calc_size(config)/2 and its two 0x140-byte save arrays (kailashrs/H700_rocknix_enhancement, commit 363b292f; custom SRAM/WFI implementation, RG34XX-SP 2-GiB LPDDR4 only). Current captured target System RAM is 1 GiB, giving a candidate midpoint 0x60000000, but the actual selector has not been read. context +0x4 == 4 selects alternate strided-copy branches; the scratch buffer is in the reserved monitor carveout and outside the matched monitor file payload.",

        "- The second DRAM window is not selected from a literal bank ID: unless context +0x1c bit31 is preset, caller 0x48011938 invokes geometry helper 0x4800c730 at 0x48011990. The helper derives a power-of-two-like selector from context DRAM-geometry fields (context words +0x18/+0x1c and halfword +0x7a), which the caller stores in context +0x1c bits16..30. Controller IDs 0x5c00/0x5d00 read from 0x03006200 add a 0x800 threshold exception. Resume is gated by 0x48011320: zero skips copy; it calls 0x480111a0 and 0x480115c0. The first disables/reconfigures/re-enables the DRAM PLL, DRAM clock, DRAM bus gate/reset and MBUS using context[0]; the second stages state through addresses formed from 0x047f0000 plus low offsets (for example 0x047fa008, 0x047fb320, 0x047fd180) and calls 0x48010f98/0x48011360. This is peripheral MMIO, not DRAM RAM: the H616 same-family memory map places 0x047fa000 in MSI_CTRL and 0x047fb000–0x047fffff in DRAM_CTRL; the mapping is a family cross-reference, not H700 target readback. For context +0x4 == 4, the gate instead reads [0x40000000] as the copy-enable predicate; the copy workers use alternate strided paths. Both gate outcomes and selector inputs remain runtime-unknown.",
        "- Fallback controller-configuration branch: TBZ at 0x480119d0 tests context +0x1c bit27; when clear it branches to 0x48011ae0, calls 0x4800c7a8, and writes constants into [0x047fa000,0x047fb000). The H616 same-family map labels this aperture MSI_CTRL; this is peripheral MMIO, not DRAM RAM, and exact H700 per-register semantics remain unverified.",
        "- Restore-gate setup also calls two mode-dependent helpers: 0x48011378 -> 0x4800c9e8 writes context-supplied parameters to the DRAM_CTRL window [0x047fb000,0x04800000) and polls status/busy bits for context modes 3/4/7/8; 0x48011370 -> 0x4800dfe8 configures PHY_CTRL registers in [0x04800000,0x05000000), with one path also touching MSI_CTRL 0x047fa500. Their active mode/values and completion result have not been observed on H700.",
        "## Interpretation", "",
        "- The effective callback ABI is the legacy Allwinner `plat_pm_ops_t` order plus the vendor `get_sys_suspend_power_state` extension; do not apply modern `plat_psci_ops_t` slot offsets.",
        "- Callback semantics are mapped from binary table entries, dispatcher byte offsets, indirect calls, embedded strings and helper behavior; the exact vendor source commit remains unknown.",
        "- This proves the matched BL31 exposes a CPU_ON-capable callback. It does **not** prove the path runs automatically at initial BL31-to-BL33 handoff.",
        "- The exact SoC variant selected by `0x03000024 & 7` was not read on-device. Do not assume the H616-named register branch is the RG34XX H700 active branch.",
        "- The effective nine-member legacy callback layout is identified from this exact binary; the exact vendor TF-A source commit/build revision remains unknown.",
        "- Initial CPU1-CPU3 reset state and the moment Linux/Linkslot requests CPU_ON remain runtime questions.",
        "- No hardware MMIO, flash, boot-media write or payload execution occurred.", "",
    ]
    (args.out.parent / "PSCI-CPU-ON.md").write_text("\n".join(markdown), encoding="utf-8")
    print("PASS: PSCI checksum default/SMC override, helper edges, PLL/XO restore and wake-source audit")
    print("  table[1] = 0x%08x -> low-level 0x48002d78" % table[1])
    print("  callback disassembly = %s" % disassembly_path)
    print("  monitor SHA-256 = %s" % digest)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
