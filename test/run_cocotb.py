#!/usr/bin/env python3
"""Run Cocotb on real Icarus, propagating any regression failure."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import sys
import xml.etree.ElementTree as ET
from cocotb_tools.runner import get_runner

TEST = Path(__file__).resolve().parent
sys.path[:0] = [str(TEST), str(TEST.parent)]
with TemporaryDirectory(prefix="protocol-cocotb-") as temp:
    build = Path(temp)
    runner = get_runner("icarus")
    top = "tb_protocol_cocotb"
    runner.build(sources=[TEST.parent / "src" / "project.v",
                          TEST / "tb_protocol_cocotb.v"],
                 build_args=["-Wall"], hdl_toplevel=top, build_dir=build)
    results = runner.test(
        test_module="test_protocol_cocotb",
        test_dir=build,
        seed=20261223,
        hdl_toplevel=top,
        extra_env={"PYTHONPATH": str(TEST) + os.pathsep + os.environ.get("PYTHONPATH", ""),
                   "PYTHONDONTWRITEBYTECODE": "1"},
        results_xml=str(build / "results.xml"),
    )
    tree = ET.parse(results)
    cases = tree.findall(".//testcase")
    bad = [case.attrib["name"] for case in cases
           if any(case.find(tag) is not None for tag in ("failure", "error", "skipped"))]
    if len(cases) != 5 or bad:
        raise SystemExit(f"Cocotb regression failed: {len(cases)} executed; failed/skipped {bad}")
    print(f"COCOTB RESULT {len(cases)} passed")
