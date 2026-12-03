"""Exercise the portable CLI against a synthetic evidence chain."""

from copy import deepcopy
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

    def add_paired_hg_panels(self):
        membership = (
            b'unit_id\tgroup_id\tlocus_id\tcoding_state\n'
            b'synthetic_A\tG1\tgene_1\tdisrupted\n'
            b'synthetic_A\tG1\tgene_2\tdisrupted\n'
            b'synthetic_A\tG2\tgene_3\tintact\n'
        )
        calls = (
            b'unit_id\tgroup_id\tendpoint\tstate\n'
            b'synthetic_A\tG1\tobserved_homology_group\tdetected\n'
            b'synthetic_A\tG1\tintact_homology_group\tnot_detected\n'
            b'synthetic_B\tG1\tobserved_homology_group\tnot_detected\n'
            b'synthetic_B\tG1\tintact_homology_group\tnot_detected\n'
            b'synthetic_A\tG2\tobserved_homology_group\tdetected\n'
            b'synthetic_A\tG2\tintact_homology_group\tdetected\n'
        )
        self.replace_asset('denominator', calls)
        self.replace_asset('member', membership)
        observed = self.manifest['panels'][0]
        observed.update(group_id='G1', hg_member_asset='member')
        observed['counts'] = dict(detected=1, callable=2, eligible=2, unknown=0, excluded=0)
        intact = deepcopy(observed)
        intact.update(id='A_intact', endpoint='intact_homology_group')
        intact['counts']['detected'] = 0
        self.manifest['panels'].append(intact)
        return calls, membership

    def test_hg_counts_preserve_observed_and_intact_endpoints(self):
        self.add_paired_hg_panels()
        result = self.run_audit()
        self.assertEqual(result.returncode, 0, result.stderr)
        panels = json.loads(result.stdout)['panels']
        self.assertEqual(panels['A']['counts']['detected'], 1)
        self.assertEqual(panels['A_intact']['counts']['detected'], 0)
        self.assertEqual(panels['A_intact']['counts']['callable'], 2)

    def test_hg_endpoint_overwrite_fails_even_after_rehash_and_recount(self):
        calls, _ = self.add_paired_hg_panels()
        # A join on material and group alone can replace the observed call with the intact call.
        corrupted = calls.replace(b'G1\tobserved_homology_group\tdetected',
                                  b'G1\tobserved_homology_group\tnot_detected')
        self.replace_asset('denominator', corrupted)
        self.manifest['panels'][0]['counts']['detected'] = 0
        self.rejected('Observed HG call disagrees with accepted member evidence')

        corrupted = calls.replace(b'synthetic_A\tG1\tintact_homology_group\tnot_detected\n', b'', 1)
        self.replace_asset('denominator', corrupted)
        self.rejected('Missing paired observed/intact HG endpoint')

    def test_hg_unknown_is_distinct_from_zero_intact(self):
        calls, membership = self.add_paired_hg_panels()
        self.replace_asset('member', membership.replace(b'gene_1\tdisrupted', b'gene_1\tunknown'))
        self.rejected('Intact HG call requires unknown coding state')
        calls = calls.replace(b'synthetic_A\tG1\tintact_homology_group\tnot_detected',
                              b'synthetic_A\tG1\tintact_homology_group\tunknown')
        self.replace_asset('denominator', calls)
        self.manifest['panels'][1]['counts'].update(callable=1, unknown=1)
        result = self.run_audit()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_duplicate_hg_join_key_fails_closed(self):
        calls, _ = self.add_paired_hg_panels()
        duplicate = b'synthetic_A\tG1\tintact_homology_group\tdetected\n'
        self.replace_asset('denominator', calls + duplicate)
        self.rejected('Repeated HG material/group/endpoint key')


if __name__ == '__main__':
    unittest.main()
