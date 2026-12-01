#!/usr/bin/env python3
"""End-to-end host tests for candidate/control RG34XX test-image assembly."""
import hashlib
import importlib.util
import json
import pathlib
import struct
import tempfile
import unittest
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def load(name, relpath):
    spec = importlib.util.spec_from_file_location(name, ROOT / relpath)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


asm = load("h700_image", "scripts/build-h700-test-tf-image.py")
ver = load("h700_verify", "scripts/verify-h700-source-image.py")
cmp_mod = load("h700_compare", "scripts/compare-h700-test-images.py")
prof = load("h700_profile", "scripts/make-h700-image-profile.py")

SECTOR = 512
BOOT0_PRIMARY_LBA = 16
BOOT0_BACKUP_LBA = 512
CAPSULE_BYTES = 131072
FIRMWARE_BYTES = 287232
BOOT_START = 303104 * SECTOR
FIRMWARE_OFFSET = 40 * 1024 * 1024
IMAGE_OFFSET = 48 * 1024 * 1024
SECTORS = 450000


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def seal_egon(blob):
    """Stamp a valid eGON header + checksum over an already populated buffer."""
    blob = bytearray(blob)
    size = len(blob)
    struct.pack_into("<I", blob, 0, 0xEA0000FE)
    blob[4:12] = b"eGON.BT0"
    struct.pack_into("<I", blob, 0x10, size)
    struct.pack_into("<I", blob, 12, 0x5F0A6C39)
    words = struct.unpack(f"<{size // 4}I", bytes(blob))
    struct.pack_into("<I", blob, 12, sum(words) & 0xFFFFFFFF)
    return bytes(blob)


def make_egon(size, fill=0):
    blob = bytearray([fill]) * size if fill else bytearray(size)
    return seal_egon(blob)


def make_gpt(path):
    with path.open("wb") as stream:
        stream.truncate(SECTORS * SECTOR)
    entry = bytearray(128)
    entry[:16] = bytes.fromhex("28732ac11ff8d211ba4b00a0c93ec93b")
    entry[16:32] = bytes.fromhex("01000000000000000000000000000000")
    struct.pack_into("<QQQ", entry, 32, 303104, 434175, 0)
    entry[56:64] = "boot".encode("utf-16-le")
    table = bytes(entry) + bytes(3 * 128)
    table_crc = zlib.crc32(table) & 0xFFFFFFFF
    header = bytearray(512)
    header[:8] = b"EFI PART"
    struct.pack_into("<I", header, 8, 0x00010000)
    struct.pack_into("<I", header, 12, 92)
    struct.pack_into("<QQQQ", header, 24, 1, SECTORS - 1, 34, SECTORS - 34)
    header[56:72] = bytes.fromhex("00112233445566778899aabbccddeeff")
    struct.pack_into("<Q", header, 72, 2)
    struct.pack_into("<III", header, 80, 4, 128, table_crc)
    check = bytearray(header[:92])
    struct.pack_into("<I", check, 16, 0)
    struct.pack_into("<I", header, 16, zlib.crc32(check) & 0xFFFFFFFF)
    backup_lba = SECTORS - 33
    backup = bytearray(header)
    struct.pack_into("<QQ", backup, 24, SECTORS - 1, 1)
    struct.pack_into("<Q", backup, 72, backup_lba)
    check = bytearray(backup[:92])
    struct.pack_into("<I", check, 16, 0)
    struct.pack_into("<I", backup, 16, zlib.crc32(check) & 0xFFFFFFFF)
    with path.open("r+b") as stream:
        stream.seek(512)
        stream.write(header)
        stream.seek(1024)
        stream.write(table)
        stream.seek(backup_lba * SECTOR)
        stream.write(table)
        stream.seek((SECTORS - 1) * SECTOR)
        stream.write(backup)


def firmware_bytes(loader, tag):
    blob = bytearray(FIRMWARE_BYTES)
    blob[0:len(loader)] = loader
    blob[32768:32768 + 32] = tag.ljust(32, b"\0")[:32]
    return bytes(blob)


REGIONS = [
    {"name": "loader", "offset": 0, "bytes": 32768, "destination": 0x4A000000},
    {"name": "vectors", "offset": 32768, "bytes": 32768, "destination": 0x4A008000},
    {"name": "data", "offset": 65536, "bytes": 65536, "destination": 0x4A010000},
    {"name": "bss", "offset": 131072, "bytes": 131072, "destination": 0x4A020000},
]


class Fixture:
    """Build one self-consistent generation plus a matching source disk image."""

    def __init__(self, root: pathlib.Path, mode: str):
        self.root = root
        self.mode = mode
        self.stock = make_egon(65536, 0x11)
        self.spl = make_egon(49152, 0x22)
        self.loader = make_egon(32768, 0x33)
        self.r6k = make_egon(6252, 0x44)
        self.raw = self.r6k  # candidate LK raw, arbitrary valid length
        self.bol4 = bytes(8_556_544) if False else bytes([0x55]) * (8556544)
        self.gen = "a" * 64

        self.capsule = self._capsule()
        self.firmware = firmware_bytes(self.loader, b"control-tag" if mode == "control" else b"candidate")
        # A BaseOS-built source image carries the stock native release, so the
        # reproduced firmware always replaces it, in both modes.
        self.source_firmware = firmware_bytes(self.loader, b"stock")

        self.paths = {}
        self._write_blobs()
        self._write_manifests()
        self._write_source()

    def _capsule(self):
        blob = bytearray(CAPSULE_BYTES)
        blob[0x1000:0x11000] = self.stock
        blob[0x11000:0x1D000] = self.spl
        return seal_egon(blob)

    def _write_blobs(self):
        for name, blob in (("capsule", self.capsule), ("firmware", self.firmware),
                           ("raw", self.raw), ("source", self.source_firmware)):
            path = self.root / f"{name}.bin"
            path.write_bytes(blob)
            self.paths[name] = path

    def _write_manifests(self):
        native = {
            "target": "rg34xx",
            "generation": self.gen,
            "source_boot0_sha256": sha(self.stock),
            "loader_bytes": 32768,
            "loader_sha256": sha(self.loader),
            "firmware_bytes": FIRMWARE_BYTES,
            "firmware_sha256": sha(self.firmware),
            "firmware_fnv": asm.fnv1a(self.firmware),
            "firmware_regions": REGIONS,
            "image_sha256": sha(self.bol4),
            "image_bytes": len(self.bol4),
            "boot_partition_lba": 303104,
            "raw_capsule": True,
        }
        if self.mode == "candidate":
            native["lk_bl33_override"] = {
                "raw_bytes": len(self.raw),
                "raw_sha256": sha(self.raw),
                "loader_extent_bytes": 32768,
                "loader_extent_preserved": True,
                "device_execution_verified": False,
            }
        native_path = self.root / "native.json"
        native_path.write_text(json.dumps(native))
        self.paths["native"] = native_path

        spl = {
            "spl_bytes": 49152,
            "spl_sha256": sha(self.spl),
            "generation": self.gen,
            "native_dram": True,
            "inner_mode": "adopt-only",
            "protocol_version": 2,
            "raw_capsule": True,
        }
        spl_path = self.root / "spl.json"
        spl_path.write_text(json.dumps(spl))
        self.paths["spl"] = spl_path

        cap = {
            "raw_image_bytes": CAPSULE_BYTES,
            "raw_image_sha256": sha(self.capsule),
            "generation": self.gen,
            "native_sha256": sha(self.spl),
            "stock_sha256": sha(self.stock),
            "native_fnv": asm.fnv1a(self.spl),
            "stock_fnv": asm.fnv1a(self.stock),
            "native_manifest_sha256": sha(native_path.read_bytes()),
            "inner_manifest_sha256": sha(spl_path.read_bytes()),
            "diagnostic": False,
            "durable_install_eligible": False,
            "hardware_qualified": False,
        }
        cap_path = self.root / "capsule.json"
        cap_path.write_text(json.dumps(cap))
        self.paths["capsule_manifest"] = cap_path

    def _write_source(self):
        image = self.root / "source.img"
        make_gpt(image)
        with image.open("r+b") as stream:
            stream.seek(BOOT0_PRIMARY_LBA * SECTOR)
            stream.write(make_egon(CAPSULE_BYTES, 0x66))
            stream.seek(BOOT0_BACKUP_LBA * SECTOR)
            stream.write(make_egon(65536, 0x11))
            stream.seek(BOOT_START + FIRMWARE_OFFSET)
            stream.write(self.source_firmware)
            stream.seek(BOOT_START + IMAGE_OFFSET)
            stream.write(self.bol4)
        self.paths["image"] = image

    def profile(self):
        native = json.loads(self.paths["native"].read_text())
        spl = json.loads(self.paths["spl"].read_text())
        cap = json.loads(self.paths["capsule_manifest"].read_text())
        return prof.build_profile(self.mode, native, spl, cap,
                                  self.paths["raw"] if self.mode == "candidate" else None,
                                  self.paths["capsule"], self.paths["firmware"])

    def assemble(self, out: pathlib.Path, profile_patch=None):
        profile = self.profile()
        if profile_patch:
            profile_patch(profile)
        profile_path = self.root / f"profile-{out.name}.json"
        profile_path.write_text(json.dumps(profile))
        return asm.build(self.paths["image"], self.paths["capsule"], self.paths["firmware"],
                         self.paths["native"], self.paths["spl"], self.paths["capsule_manifest"],
                         profile_path, out,
                         self.paths["raw"] if self.mode == "candidate" else None)


class image_patch:
    """Temporarily overwrite a byte range of an image file."""

    def __init__(self, path, offset, blob):
        self.path, self.offset, self.blob = path, offset, blob

    def __enter__(self):
        with self.path.open("r+b") as stream:
            stream.seek(self.offset)
            stream.write(self.blob)
        return self

    def __exit__(self, *exc):
        return False


class TestImageComparison(unittest.TestCase):
    """The control claim is only real if the two images differ in one place."""

    def _twin(self, root, mode, loader_fill, tag):
        (root / mode).mkdir(parents=True, exist_ok=True)
        fx = Fixture(root / mode, mode)
        fx.loader = make_egon(32768, loader_fill)
        fx.firmware = firmware_bytes(fx.loader, tag)
        fx.paths["firmware"].write_bytes(fx.firmware)
        fx._write_manifests()
        fx.assemble(root / f"out-{mode}")
        return root / f"out-{mode}" / "preflight.json"

    def test_control_and_candidate_differ_only_in_loader(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            control = self._twin(root, "control", 0x33, b"twin")
            candidate = self._twin(root, "candidate", 0x77, b"twin")
            report = cmp_mod.compare(cmp_mod.load_preflight(control),
                                     cmp_mod.load_preflight(candidate), 32768, 0)
            self.assertTrue(report["capsule_identical"])
            self.assertTrue(report["firmware_differs_only_in_loader"])
            self.assertTrue(report["differences_confined_to_capsule_and_loader"], report["failures"])
            self.assertFalse(report["device_io_performed"])

    def test_comparison_rejects_more_than_the_loader(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            control = self._twin(root, "control", 0x33, b"twin")
            candidate = self._twin(root, "candidate", 0x77, b"other")
            report = cmp_mod.compare(cmp_mod.load_preflight(control),
                                     cmp_mod.load_preflight(candidate), 32768, 0)
            self.assertFalse(report["differences_confined_to_capsule_and_loader"])
            self.assertFalse(report["firmware_differs_only_in_loader"])


class TestControlImage(unittest.TestCase):
    def test_control_writes_capsule_and_firmware(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            fx = Fixture(root, "control")
            report = fx.assemble(root / "out")
            self.assertEqual(report["mode"], "control")
            self.assertEqual(len(report["output_changes"]), 2)
            self.assertTrue(all(report["readback_checks"].values()))
            self.assertTrue(report["readback_checks"]["firmware_exact"])
            self.assertEqual(report["override"]["lk_replaces_vendor_loader"], False)
            self.assertTrue(report["override"]["loader_extent_matches_source"])
            self.assertEqual(report["bootable"], False)
            self.assertEqual(report["installable"], False)
            self.assertEqual(report["output_image"], "rg34xx-h700-control.img")

    def test_control_accepts_byte_exact_rebuild(self):
        """A rebuild identical to the vendor release makes the firmware write a no-op."""
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            fx = Fixture(root, "control")
            fx.firmware = fx.source_firmware
            fx.paths["firmware"].write_bytes(fx.firmware)
            fx._write_manifests()
            report = fx.assemble(root / "out")
            self.assertTrue(report["override"]["firmware_matches_source"])
            self.assertTrue(report["readback_checks"]["firmware_untouched"]
                            if "firmware_untouched" in report["readback_checks"]
                            else report["readback_checks"]["firmware_exact"])

    def test_control_rejects_unchanged_capsule(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            fx = Fixture(root, "control")
            with image_patch(fx.paths["image"], BOOT0_PRIMARY_LBA * SECTOR, fx.capsule):
                with self.assertRaisesRegex(ValueError, "nothing would be tested"):
                    fx.assemble(root / "out")

    def test_control_rejects_lk_override_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            fx = Fixture(root, "control")
            native = json.loads(fx.paths["native"].read_text())
            native["lk_bl33_override"] = {"raw_bytes": 6252, "raw_sha256": sha(fx.raw)}
            fx.paths["native"].write_text(json.dumps(native))
            with self.assertRaisesRegex(ValueError, "control profile must not carry"):
                fx.profile()

    def test_candidate_requires_lk_raw(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            fx = Fixture(root, "candidate")
            with self.assertRaisesRegex(ValueError, "--lk-raw"):
                prof.build_profile("candidate", json.loads(fx.paths["native"].read_text()),
                                   json.loads(fx.paths["spl"].read_text()),
                                   json.loads(fx.paths["capsule_manifest"].read_text()),
                                   None, fx.paths["capsule"], fx.paths["firmware"])

    def test_candidate_writes_capsule_and_firmware(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            fx = Fixture(root, "candidate")
            report = fx.assemble(root / "out")
            self.assertEqual(len(report["output_changes"]), 2)
            self.assertTrue(report["readback_checks"]["firmware_exact"])
            self.assertTrue(report["readback_checks"]["all_outside_declared_ranges_unchanged"])
            self.assertEqual(report["raw_lk_sha256"], sha(fx.raw))

    def test_profile_mismatch_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            fx = Fixture(root, "control")
            with self.assertRaisesRegex(ValueError, "capsule"):
                fx.assemble(root / "out", lambda p: p["capsule"].update({"sha256": "0" * 64}))

    def test_loader_extent_must_match_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            fx = Fixture(root, "control")
            with self.assertRaisesRegex(ValueError, "loader extent"):
                fx.assemble(root / "out",
                            lambda p: p["loader"].update({"sha256": "1" * 64}))

    def test_source_verifier_accepts_pinned_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            fx = Fixture(root, "control")
            saved = dict(ver.PINNED)
            try:
                ver.PINNED.update({
                    "stock_boot0_sha256": sha(fx.stock),
                    "firmware_sha256": sha(fx.source_firmware),
                    "firmware_bytes": FIRMWARE_BYTES,
                    "bol4_sha256": sha(fx.bol4),
                    "bol4_bytes": len(fx.bol4),
                })
                report = ver.verify(fx.paths["image"])
            finally:
                ver.PINNED.clear()
                ver.PINNED.update(saved)
            self.assertTrue(report["usable_as_source"], report["failures"])
            self.assertEqual(report["failures"], [])
            self.assertFalse(report["device_io_performed"])

    def test_source_verifier_rejects_firmware_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            fx = Fixture(root, "control")
            saved = dict(ver.PINNED)
            try:
                ver.PINNED.update({
                    "stock_boot0_sha256": sha(fx.stock),
                    "firmware_sha256": sha(firmware_bytes(fx.loader, b"drifted")),
                    "firmware_bytes": FIRMWARE_BYTES,
                    "bol4_sha256": sha(fx.bol4),
                    "bol4_bytes": len(fx.bol4),
                })
                report = ver.verify(fx.paths["image"])
            finally:
                ver.PINNED.clear()
                ver.PINNED.update(saved)
            self.assertFalse(report["usable_as_source"])
            self.assertIn("firmware", " ".join(report["failures"]))

    def test_profile_loader_extent_enforced(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            fx = Fixture(root, "control")
            profile = fx.profile()
            profile["loader"]["bytes"] = 65536
            path = root / "bad-profile.json"
            path.write_text(json.dumps(profile))
            with self.assertRaisesRegex(ValueError, "32 KiB"):
                asm.load_profile(path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
