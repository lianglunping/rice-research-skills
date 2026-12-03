"""Exercise the portable CLI against a synthetic evidence chain."""

import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SKILL = Path(__file__).resolve().parents[1]


class DeliveryAuditTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name) / 'delivery'
        shutil.copytree(SKILL / 'examples/delivery', self.root)
        self.manifest_path = self.root / 'manifest.json'
        self.manifest = json.loads(self.manifest_path.read_text())

    def run_audit(self, *args):
        self.manifest_path.write_text(json.dumps(self.manifest))
        return subprocess.run(
            [sys.executable, '-I', str(SKILL / 'scripts/pan_family.py'), 'audit-delivery',
             '--manifest', str(self.manifest_path), *args],
            capture_output=True, text=True, cwd=self.root.parent, check=False,
        )

    def replace_asset(self, name, contents):
        asset = self.manifest['assets'][name]
        (self.root / asset['path']).write_bytes(contents)
        asset['sha256'] = hashlib.sha256(contents).hexdigest()

    def rejected(self, needle, *args):
        process = self.run_audit(*args)
        self.assertEqual(process.returncode, 2, process.stderr)
        self.assertIn(needle, process.stderr)

    def test_full_chain_and_scratch_rebuild(self):
        before = {path.name: path.read_bytes() for path in self.root.iterdir()}
        process = self.run_audit('--rebuild')
        self.assertEqual(process.returncode, 0, process.stderr)
        receipt = json.loads(process.stdout)
        self.assertEqual(receipt['scientific_review'], 'REQUIRED')
        self.assertEqual(receipt['panels']['A']['counts'],
                         {'detected': 1, 'callable': 2, 'eligible': 3, 'unknown': 1, 'excluded': 1})
        self.assertEqual(receipt['panels']['A']['rebuild'], 'PASS')
        after = {path.name: path.read_bytes() for path in self.root.iterdir() if path != self.manifest_path}
        before.pop('manifest.json')
        self.assertEqual(before, after)

    def test_changed_asset_and_escaping_path(self):
        (self.root / 'legend.md').write_text('Edited legend')
        self.rejected('Checksum mismatch: legend')
        self.manifest['assets']['legend']['path'] = '../legend.md'
        self.rejected('Expected relative path')

    def test_figure_stage_and_unit_validation(self):
        panel = self.manifest['panels'][0]
        figure = panel['evidence'].pop('figure')
        self.rejected('Incomplete evidence chain')
        panel['evidence']['figure'] = figure
        panel['unit'] = 'control_case'
        self.rejected('Endpoint/unit mismatch')

    def test_repeated_units_and_denominator_drift(self):
        panel = self.manifest['panels'][0]
        panel['counts']['eligible'] = 2
        self.rejected('Numerator/denominator mismatch')
        states = (self.root / 'states.tsv').read_bytes()
        self.replace_asset('denominator', states + b'synthetic_A\tnot_detected\n')
        self.rejected('repeated or malformed unit')

    def test_fresh_rebuild_rejects_nonreproducible_figure(self):
        self.replace_asset('figure', b'<svg xmlns="http://www.w3.org/2000/svg"/>\n')
        unchecked = self.run_audit()
        self.assertEqual(json.loads(unchecked.stdout)['panels']['A']['rebuild'], 'NOT_RUN')
        self.rejected('Rebuilt output differs: panel.svg', '--rebuild')


if __name__ == '__main__':
    unittest.main()
