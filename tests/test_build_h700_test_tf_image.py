#!/usr/bin/env python3
import importlib.util
import pathlib
import struct
import tempfile
import unittest
import zlib

SCRIPT = pathlib.Path(__file__).resolve().parents[1] / "scripts/build-h700-test-tf-image.py"
spec = importlib.util.spec_from_file_location("build_h700_test_tf_image", SCRIPT)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def make_egon(size):
    blob = bytearray(size)
    struct.pack_into("<I", blob, 0, 0xEA0000FE)
    blob[4:12] = b"eGON.BT0"
    struct.pack_into("<I", blob, 0x10, size)
    struct.pack_into("<I", blob, 12, 0x5F0A6C39)
    words = struct.unpack(f"<{size // 4}I", blob)
    struct.pack_into("<I", blob, 12, sum(words) & 0xFFFFFFFF)
    return bytes(blob)


def make_gpt(path):
    sectors = 450000
    with path.open("wb") as stream:
        stream.truncate(sectors * 512)
    entry = bytearray(128)
    entry[:16] = bytes.fromhex("28732ac11ff8d211ba4b00a0c93ec93b")
    entry[16:32] = bytes.fromhex("01000000000000000000000000000000")
    struct.pack_into("<QQQ", entry, 32, 303104, 434175, 0)
    entry[56:64] = "boot".encode("utf-16-le")
    table = bytes(entry) + bytes(127 * 128)
    table_crc = zlib.crc32(table) & 0xFFFFFFFF
    header = bytearray(512)
    header[:8] = b"EFI PART"
    struct.pack_into("<I", header, 8, 0x00010000)
    struct.pack_into("<I", header, 12, 92)
    struct.pack_into("<QQQQ", header, 24, 1, sectors - 1, 34, sectors - 34)
    header[56:72] = bytes.fromhex("00112233445566778899aabbccddeeff")
    struct.pack_into("<Q", header, 72, 2)
    struct.pack_into("<III", header, 80, 128, 128, table_crc)
    check = bytearray(header[:92])
    struct.pack_into("<I", check, 16, 0)
    struct.pack_into("<I", header, 16, zlib.crc32(check) & 0xFFFFFFFF)
    backup_lba = sectors - 33
    backup = bytearray(header)
    struct.pack_into("<QQ", backup, 24, sectors - 1, 1)
    struct.pack_into("<Q", backup, 72, backup_lba)
    check = bytearray(backup[:92])
    struct.pack_into("<I", check, 16, 0)
    struct.pack_into("<I", backup, 16, zlib.crc32(check) & 0xFFFFFFFF)
    with path.open("r+b") as stream:
        stream.seek(512); stream.write(header)
        stream.seek(1024); stream.write(table)
        stream.seek(backup_lba * 512); stream.write(table)
        stream.seek((sectors - 1) * 512); stream.write(backup)


class TestImagePreflight(unittest.TestCase):
    def test_spl_generation_nested_native_loader_field(self):
        generation = "7f27078b518cd6ec7853b6c3715fe9d8bf7e9d1ca8d5e3d4d59722b52b51c3d7"
        self.assertEqual(mod.spl_generation({"native_loader": {"generation": generation}}), generation)
        self.assertIsNone(mod.spl_generation({"native_loader": {}}))

    def test_egon_header_and_checksum(self):
        self.assertTrue(mod.egon_valid(make_egon(65536), 65536))
        invalid = bytearray(make_egon(65536))
        invalid[100] ^= 1
        self.assertFalse(mod.egon_valid(bytes(invalid), 65536))

    def test_valid_128k_baseos_primary_boot0(self):
        boot0 = make_egon(mod.CAPSULE_BYTES)
        self.assertTrue(mod.valid_source_primary_boot0(boot0))
        corrupted = bytearray(boot0)
        corrupted[0x100] ^= 1
        self.assertFalse(mod.valid_source_primary_boot0(bytes(corrupted)))

    def test_gpt_primary_backup_geometry(self):
        with tempfile.TemporaryDirectory() as tmp:
            image = pathlib.Path(tmp) / "disk.img"
            make_gpt(image)
            sectors, parts = mod.gpt_partitions(image)
            self.assertEqual(sectors, 450000)
            self.assertEqual(parts["boot"], (303104, 131072))

    def test_primary_gpt_crc_corruption_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            image = pathlib.Path(tmp) / "disk.img"
            make_gpt(image)
            with image.open("r+b") as stream:
                stream.seek(512 + 16); stream.write(b"\0\0\0\0")
            with self.assertRaisesRegex(ValueError, "header CRC"):
                mod.gpt_partitions(image)

    def test_backup_gpt_crc_corruption_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            image = pathlib.Path(tmp) / "disk.img"
            make_gpt(image)
            with image.open("r+b") as stream:
                stream.seek(image.stat().st_size - 512 + 16); stream.write(b"\0\0\0\0")
            with self.assertRaisesRegex(ValueError, "backup GPT header CRC"):
                mod.gpt_partitions(image)

    def test_compare_outside_ranges_detects_unexpected_change(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = pathlib.Path(tmp) / "a"
            b = pathlib.Path(tmp) / "b"
            a.write_bytes(bytes(range(256)) * 8)
            b.write_bytes(a.read_bytes())
            self.assertTrue(mod.compare_outside_ranges(a, b, [(100, 40)]))
            changed = bytearray(b.read_bytes()); changed[10] ^= 1; b.write_bytes(changed)
            self.assertFalse(mod.compare_outside_ranges(a, b, [(100, 40)]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
