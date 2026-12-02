"""Tests for decoding the running kernel GNU build-id note."""

from __future__ import annotations

import struct
import unittest

from inspect_linux_kernel_notes import parse_kernel_notes_report


def make_note(name: bytes, note_type: int, descriptor: bytes) -> bytes:
    name_area = name + b"\0"
    name_area += b"\0" * ((-len(name_area)) % 4)
    descriptor_area = descriptor + b"\0" * ((-len(descriptor)) % 4)
    return (
        struct.pack("<III", len(name) + 1, len(descriptor), note_type)
        + name_area
        + descriptor_area
    )


def make_report(notes: bytes) -> str:
    rows = [notes[i:i + 16].hex(" ") for i in range(0, len(notes), 16)]
    return "\n".join([
        "Linux rg34xx 4.9.170 #19 SMP PREEMPT Tue May 26 13:58:08 CST 2026 aarch64 Linux",
        "6065c1a7ae894047f0e902551811b39d0c5a11b5afd894083eae46497d56e12d  /sys/kernel/notes",
        "[kernel_notes_first_256_bytes_hex]",
        *rows,
        "NOT_PRESENT: /sys/kernel/build_id",
        "",
    ])


class KernelNotesBuildIdTests(unittest.TestCase):
    def test_decodes_gnu_build_id_from_actual_note_layout(self):
        build_id = bytes.fromhex("a1d211f847a5fb69fe9898e15fbccdd3ea8d7b68")
        result = parse_kernel_notes_report(make_report(make_note(b"GNU", 3, build_id)))
        self.assertEqual(result["status"], "decoded")
        self.assertEqual(result["build_id"], build_id.hex())
        self.assertEqual(result["kernel_notes_sha256"],
                         "6065c1a7ae894047f0e902551811b39d0c5a11b5afd894083eae46497d56e12d")
        self.assertEqual(result["build_id_note"]["type_name"], "NT_GNU_BUILD_ID")
        self.assertEqual(result["build_id_note"]["descriptor_size"], 20)
        self.assertEqual(result["kernel_release_line"],
                         "Linux rg34xx 4.9.170 #19 SMP PREEMPT Tue May 26 13:58:08 CST 2026 aarch64 Linux")

    def test_finds_gnu_build_id_after_an_unrelated_note(self):
        other = make_note(b"VENDOR", 7, b"abc")
        build_id = bytes.fromhex("00112233445566778899aabbccddeeff00112233")
        result = parse_kernel_notes_report(
            make_report(other + make_note(b"GNU", 3, build_id))
        )
        self.assertEqual(result["build_id"], build_id.hex())
        self.assertEqual(result["build_id_note"]["offset"], len(other))

    def test_missing_or_truncated_notes_fail_closed(self):
        missing = parse_kernel_notes_report("Linux rg34xx 4.9.170 #19\n")
        self.assertEqual(missing["status"], "notes_unavailable")
        truncated = make_report(struct.pack("<III", 4, 20, 3) + b"GNU\0" + b"short")
        result = parse_kernel_notes_report(truncated)
        self.assertEqual(result["status"], "gnu_build_id_not_found")
        self.assertIsNone(result["build_id"])

    def test_non_gnu_note_does_not_become_a_build_id(self):
        result = parse_kernel_notes_report(make_report(make_note(b"VENDOR", 3, b"x" * 20)))
        self.assertEqual(result["status"], "gnu_build_id_not_found")
        self.assertIsNone(result["build_id"])


if __name__ == "__main__":
    unittest.main()
