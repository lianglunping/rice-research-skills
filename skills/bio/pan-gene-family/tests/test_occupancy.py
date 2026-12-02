"""Cold-start the public example; exercise missing, duplicate and off-panel calls."""
import csv
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def run(calls):
    return subprocess.run([sys.executable, "-I", str(ROOT / "scripts/occupancy.py"),
                           str(ROOT / "examples/panel.txt"), str(calls)],
                          text=True, capture_output=True)


class OccupancyExample(unittest.TestCase):
    def test_counts_and_bounds(self):
        result = run(ROOT / "examples/calls.tsv")
        self.assertEqual(result.returncode, 0, result.stderr)
        first, second = list(csv.reader(io.StringIO(result.stdout), delimiter="\t"))[1:]
        self.assertEqual(first, ["L1","1","2","3","1/2","1/3","2/3"])
        self.assertEqual(second, ["L2","0","0","3","NA","0","1"])

    def test_invalid_panel_cells(self):
        valid = (ROOT / "examples/calls.tsv").read_text()
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / "bad.tsv"
            for content in (valid.replace("C\tL1\tunknown\n", ""), valid + "C\tL1\tpresent\n",
                            valid + "external\tL1\tpresent\n"):
                file.write_text(content)
                result = run(file)
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(result.stdout, "")


if __name__ == "__main__":
    unittest.main()
