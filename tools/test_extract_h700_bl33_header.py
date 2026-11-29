#!/usr/bin/env python3
"""Host regressions for extracting the pinned H700 BL33 vendor header from TOC1."""
import importlib.util
import hashlib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SPEC = importlib.util.spec_from_file_location("extract_h700_bl33_header", ROOT / "extract_h700_bl33_header.py")
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)

FIXTURE_SPEC = importlib.util.spec_from_file_location("test_parse_h700_toc1", ROOT / "test_parse_h700_toc1.py")
assert FIXTURE_SPEC and FIXTURE_SPEC.loader
FIXTURES = importlib.util.module_from_spec(FIXTURE_SPEC)
FIXTURE_SPEC.loader.exec_module(FIXTURES)


def synthetic_toc1():
    payload = bytearray(0x1000)
    expected = b"uboot" + bytes((index * 17) & 0xFF for index in range(MODULE.HEADER_BYTES - 5))
    payload[MODULE.HEADER_START:MODULE.HEADER_END] = expected
    package = FIXTURES.make_package([
        ("u-boot", bytes(payload)),
        ("monitor", b"monitor"),
        ("dtbo", b"overlay"),
        ("dtb", b"device-tree"),
    ])
    return package, expected


class Bl33HeaderExtractionTests(unittest.TestCase):
    def test_extracts_exact_u_boot_payload_slice(self):
        package, expected = synthetic_toc1()
        header, manifest = MODULE.extract_vendor_header(
            package, expected_toc1_sha256=None, expected_uboot_sha256=None
        )
        self.assertEqual(header, expected)
        self.assertEqual(len(header), 0x63C)
        self.assertEqual(manifest["header_magic"], "uboot")
        self.assertEqual(manifest["header_sha256"], hashlib.sha256(expected).hexdigest())
        self.assertEqual(manifest["destination_loader_range"], ["0x4", "0x640"])

    def test_rejects_wrong_pinned_package(self):
        package, _ = synthetic_toc1()
        with self.assertRaisesRegex(MODULE.Toc1Error, "TOC1 package SHA-256 mismatch"):
            MODULE.extract_vendor_header(package)

    def test_rejects_wrong_u_boot_item_pin(self):
        package, _ = synthetic_toc1()
        with self.assertRaisesRegex(MODULE.Toc1Error, "u-boot item SHA-256 mismatch"):
            MODULE.extract_vendor_header(
                package, expected_toc1_sha256=None, expected_uboot_sha256="0" * 64
            )

    def test_rejects_header_without_magic(self):
        payload = bytearray(0x1000)
        payload[MODULE.HEADER_START:MODULE.HEADER_END] = b"wrong" + bytes(MODULE.HEADER_BYTES - 5)
        package = FIXTURES.make_package([
            ("u-boot", bytes(payload)), ("monitor", b"monitor"),
            ("dtbo", b"overlay"), ("dtb", b"device-tree"),
        ])
        with self.assertRaisesRegex(MODULE.Toc1Error, "uboot magic"):
            MODULE.extract_vendor_header(
                package, expected_toc1_sha256=None, expected_uboot_sha256=None
            )

    def test_rejects_short_u_boot_payload(self):
        with self.assertRaisesRegex(MODULE.Toc1Error, "shorter than"):
            MODULE.extract_header_from_uboot_payload(bytes(MODULE.HEADER_END - 1))


if __name__ == "__main__":
    unittest.main(verbosity=2)
