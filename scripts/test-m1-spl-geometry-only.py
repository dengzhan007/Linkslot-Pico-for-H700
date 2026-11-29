#!/usr/bin/env python3
"""Regression tests for the M1 geometry-only SPL execution-isolation audit."""
import importlib.util
import unittest
from pathlib import Path

MODULE = Path(__file__).with_name("audit-m1-spl-geometry-only.py")
SPEC = importlib.util.spec_from_file_location("m1_geometry_audit", MODULE)
MOD = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MOD)

DISASM = """0000000000020060 <board_init_f>:
   20060: 14000000 b 20060 <board_init_f>
"""
NM = """0000000000020060 T board_init_f
0000000000030340 00001000 b m1_package_scratch
0000000000031340 000003c0 b m1_boot_partitions
0000000000020100 T h700_m1_spl_geometry_anchor
"""


class GeometryOnlyAuditTests(unittest.TestCase):
    def setUp(self):
        self.manifest = {
            "geometry_only": True,
            "board_init_f_behavior": "non-returning inert loop; no initialization or device I/O",
            "candidate_eligible": False, "hardware_qualified": False,
            "device_io_performed": False, "media_write_performed": False,
            "firmware_flash_performed": False, "payload_executed": False,
            "firmware_payload_read_at_runtime": False,
        }
        self.callgraph = {
            "root": "board_init_f",
            "reachable_functions": ["board_init_f"],
            "reachable_store_instruction_count": 0,
            "reachable_store_instructions": [],
            "known_initialization_or_device_io_paths_reachable": [],
            "execution_safe": False, "execution_authorized": False,
        }

    def test_accepts_inert_geometry_link(self):
        result = MOD.audit(self.manifest, self.callgraph, NM, DISASM)
        self.assertEqual(result["result"], "PASS_INERT_ENTRY_AND_LINKED_M1_GEOMETRY")
        self.assertFalse(result["execution_authorized"])

    def test_rejects_reachable_mmc_path(self):
        graph = dict(self.callgraph)
        graph["reachable_functions"] = ["baseos_early_mmc", "board_init_f"]
        with self.assertRaisesRegex(ValueError, "non-root reachable"):
            MOD.audit(self.manifest, graph, NM, DISASM)

    def test_rejects_store_instruction(self):
        graph = dict(self.callgraph)
        graph["reachable_store_instruction_count"] = 1
        graph["reachable_store_instructions"] = [{"mnemonic": "str"}]
        with self.assertRaisesRegex(ValueError, "store instructions"):
            MOD.audit(self.manifest, graph, NM, DISASM)

    def test_rejects_non_loop_entry(self):
        bad = DISASM.replace("b 20060 <board_init_f>", "bl 20100 <mmc_initialize>")
        with self.assertRaisesRegex(ValueError, "only unconditional branch"):
            MOD.audit(self.manifest, self.callgraph, NM, bad)

    def test_rejects_execution_authorization(self):
        graph = dict(self.callgraph)
        graph["execution_authorized"] = True
        with self.assertRaisesRegex(ValueError, "never authorize"):
            MOD.audit(self.manifest, graph, NM, DISASM)

    def test_rejects_missing_geometry_anchor(self):
        with self.assertRaisesRegex(ValueError, "missing required linked symbols"):
            MOD.audit(self.manifest, self.callgraph, NM.replace("h700_m1_spl_geometry_anchor", "missing_anchor"), DISASM)


if __name__ == "__main__":
    unittest.main()
