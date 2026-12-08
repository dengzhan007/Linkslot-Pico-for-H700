#!/usr/bin/env python3
"""Regression guard for the selected stock SPL2 runtime VMA."""

import re
import unittest
from pathlib import Path


class StockSpl2VmaTests(unittest.TestCase):
    def test_selected_spl2_uses_0x20000_not_outer_trampoline(self):
        source = Path(__file__).with_name("audit-h700-stock-spl2.py").read_text(
            encoding="utf-8"
        )
        match = re.search(r"^COMPONENT_VMA\\s*=\\s*(0x[0-9a-fA-F]+)\\s*$",
                          source, re.MULTILINE)
        self.assertIsNotNone(match)
        self.assertEqual(int(match.group(1), 16), 0x20000)
        self.assertIn("temporary trampoline", source)


if __name__ == "__main__":
    unittest.main()
