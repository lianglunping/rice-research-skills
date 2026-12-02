"""Behavioral integration tests; writes only an isolated temporary directory."""
import csv
import gzip
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT=Path(__file__).resolve().parents[1]/'scripts/pan_family.py'

class WorkflowBehavior(unittest.TestCase):
    def test_mapping_roles_and_failure_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'genome.fa').write_text('>chrX\n'+'A'*90+'\n')
            (root/'annotation.gff3').write_text('##gff-version 3\nchrX\tx\tgene\t1\t90\t.\t+\t.\tID=gene:G1\nchrX\tx\tmRNA\t1\t90\t.\t+\t.\tID=transcript:T1;Parent=gene:G1\nchrX\tx\tCDS\t1\t90\t.\t+\t0\tID=CDS:T1;Parent=transcript:T1;protein_id=P1\n')
            (root/'protein.fa').write_text('>P1 transcript:T1\n'+'M'*30+'\n>unmapped\nMMM\n')
            (root/'domains.tsv').write_text('P1\tPF00010\nP1\tPF00010\nunmapped\tPF00010\n')
            material={'id':'species_A','species':'Plant A','subgroup':'rare_group','role':'target','genome':'genome.fa','gff':'annotation.gff3','protein':'protein.fa','pfam':{'path':'domains.tsv','format':'columns','columns':{'protein':0,'accession':1}}}
            config={'run_id':'test','target_species':'Plant A','family':{'name':'test_family','pfam_accessions':['PF00010']},'materials':[material,{**material,'id':'reference_B','species':'Plant B','subgroup':'external','role':'comparison'}]}
            cfg=root/'config.json';cfg.write_text(json.dumps(config))
            def call(command,out):return subprocess.run([sys.executable,str(SCRIPT),command,'--config',str(cfg),'--out',str(root/out)],capture_output=True,text=True)
            result=call('map','mapped');self.assertEqual(result.returncode,0,result.stderr)
            status=json.loads((root/'mapped/status.json').read_text())
            self.assertEqual(status['N'],1);self.assertEqual(status['mapped_candidate_loci'],2)
            self.assertEqual(status['mapped_domain_records'],4);self.assertEqual(status['unresolved_domain_records'],2)
            self.assertNotEqual(call('map','mapped').returncode,0) # no overwrite
            artifact=root/'backend.tsv'
            config['backend']={'argv':[sys.executable,'-c','from pathlib import Path; Path('+repr(str(artifact))+').write_text("gene\\nG1\\n")'],'expected_outputs':[str(artifact)]}
            cfg.write_text(json.dumps(config));self.assertEqual(call('run','backend_ok').returncode,0)
            config['backend']['argv']=[sys.executable,'-c','pass']
            cfg.write_text(json.dumps(config));self.assertNotEqual(call('run','backend_stale').returncode,0)
            stale=json.loads((root/'backend_stale/status.json').read_text());self.assertEqual(stale['stale_outputs'],[str(artifact)])
            config['backend']['expected_outputs']=[str(root/'missing.tsv')]
            cfg.write_text(json.dumps(config));self.assertNotEqual(call('run','backend_missing').returncode,0)
            self.assertEqual(json.loads((root/'backend_missing/status.json').read_text())['status'],'FAILED')

class InputValidation(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.genome = self.root / 'genome.fa.gz'
        self.gff = self.root / 'annotation.gff3'
        self.protein = self.root / 'proteins.fa'
        self.domains = self.root / 'domains.tsv'
        self.config = self.root / 'config.json'
        self.genome.write_bytes(gzip.compress(b'>chrX description\r\n' + b'A' * 131077 + b'\r\n>other\r\nNN'))
        self.gff.write_text(self.feature(1, 131077))
        self.protein.write_text('>P1 gene:G1\nMMA*\n')
        self.domains.write_text('P1\tPF00010\n')
        self.material = {
            'id': 'A', 'role': 'target', 'species': 'Plant A', 'subgroup': 'study_group',
            'genome': self.genome.name, 'gff': self.gff.name, 'protein': self.protein.name,
            'pfam': {'path':self.domains.name, 'format':'columns', 'columns':{'protein':0,'accession':1}},
        }
        self.write_config()

    def write_config(self):
        self.config.write_text(json.dumps({
            'run_id': 'validation_test', 'target_species': 'Plant A',
            'family': {'name':'bHLH', 'pfam_accessions':['PF00010']},
            'materials': [self.material],
        }))

    @staticmethod
    def feature(start, end, seqid='chrX', kind='gene', attrs='ID=G1'):
        return f'{seqid}\ttest\t{kind}\t{start}\t{end}\t.\t+\t.\t{attrs}\n'

    def call(self, command, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), command, '--config', str(self.config), *map(str,args)],
            capture_output=True, text=True,
        )

    def table(self, path):
        with path.open() as handle:
            return list(csv.DictReader(handle, delimiter='\t'))

    def test_circular_landmark_after_feature_and_streamed_fasta(self):
        self.gff.write_text(
            '##gff-version 3\n##sequence-region chrX 1 131077\n'
            + self.feature(131070, 131085)
            + self.feature(1, 131077, kind='chromosome', attrs='Is_circular=true')
            + '##FASTA\n>embedded\nACGT\n'
        )
        validated = self.call('validate')
        self.assertEqual(validated.returncode, 0, validated.stderr)
        expected = {
            'genome_sequences': 2, 'genome_bases': 131079, 'protein_records': 1,
            'gff_features': 2, 'gff_sequence_regions': 1, 'circular_seqids':['chrX'],
            'wrapped_features': {'chrX':1},
        }
        self.assertEqual(json.loads(validated.stdout)['input_validation']['A'], expected)
        for command in ('map', 'audit'):
            with self.subTest(command=command):
                output = self.root / command
                mapped = self.call(command, '--out', output)
                self.assertEqual(mapped.returncode, 0, mapped.stderr)
                self.assertEqual(json.loads(mapped.stdout)['input_validation']['A'], expected)
                self.assertEqual(self.table(output/'protein_gene_map.tsv')[0]['protein_length'], '3')
                self.assertEqual(self.table(output/'domain_candidates.tsv')[0]['gene_id'], 'G1')

    def test_rejects_malformed_gff_in_validate_and_map(self):
        cases = {
            'comments': ('##gff-version 3\n##FASTA\n>chrX\nAAC\n', 'no GFF3 feature rows'),
            'empty': ('', 'no GFF3 feature rows'),
            'columns': ('chrX\tbare', 'requires nine columns'),
            'seqid': (self.feature(1,2,seqid='typo'), 'missing from genome FASTA'),
            'integer': (self.feature('1.5',10), 'coordinates must be integers'),
            'non_gff_integer': (self.feature('1_0',20), 'coordinates must be integers'),
            'start_zero': (self.feature(0,10), 'invalid one-based GFF3 interval'),
            'reversed': (self.feature(10,9), 'invalid one-based GFF3 interval'),
            'start_outside': (self.feature(131078,131078), 'exceeds FASTA length 131077'),
            'linear_overflow': (self.feature(131077,131078), 'without a full-length Is_circular=true landmark'),
            'overwrap': (self.feature(8,131085), 'even for a single circular wrap'),
            'fake_circular': (self.feature(131070,131085,attrs='ID=G1;Is_circular=true'), 'requires a full-length landmark'),
            'region_subset': ('##sequence-region chrX 10 20\n'+self.feature(9,11), 'outside declared sequence-region'),
            'region_outside': ('##sequence-region chrX 1 131078\n'+self.feature(1,2), 'sequence-region'),
        }
        self.check_corruptions(self.gff, cases)

    def test_rejects_empty_and_ambiguous_fasta_in_validate_and_map(self):
        self.check_corruptions(self.genome, {
            'empty': ('', 'no FASTA records'),
            'unlabelled': ('ACTG\n>chrX\nA\n', 'sequence before first header'),
            'missing_id': ('>\nA\n', 'missing FASTA ID'),
            'empty_record': ('>chrX\n>other\nA\n', "empty FASTA record 'chrX'"),
            'duplicate_seqid': ('>chrX\nA\n>chrX second description\nAC\n', "duplicate FASTA ID 'chrX'"),
        })
        self.check_corruptions(self.protein, {
            'empty_protein': ('>P1\n', "empty FASTA record 'P1'"),
            'duplicate_protein': ('>P1\nMAA\n>P1 duplicate\nKQ\n', "duplicate FASTA ID 'P1'"),
        })

    def check_corruptions(self, source, cases):
        original = source.read_bytes()
        backup = source.with_suffix('.backup')
        backup.write_bytes(original)
        for name, (corrupted, diagnostic) in cases.items():
            with self.subTest(name=name):
                source.write_text(corrupted)
                failed = self.call('validate')
                self.assertEqual(failed.returncode, 2, failed.stderr)
                self.assertIn(diagnostic, failed.stderr)
                failed_dir = self.root / name
                failed_map = self.call('map', '--out', failed_dir)
                self.assertEqual(failed_map.returncode, 2, failed_map.stderr)
                self.assertIn(diagnostic, failed_map.stderr)
                self.assertEqual(json.loads((failed_dir/'status.json').read_text())['status'], 'FAILED')
                self.assertFalse((failed_dir/'domain_candidates.tsv').exists())
                self.assertEqual(backup.read_bytes(), original)
        source.write_bytes(backup.read_bytes())
        self.assertEqual(self.call('validate').returncode, 0)

    def test_existing_output_and_input_backup_are_unchanged(self):
        output = self.root / 'previous'
        output.mkdir()
        old_table = output / 'domain_candidates.tsv'
        old_table.write_bytes(b'previous results\n')
        old_status = output / 'status.json'
        old_status.write_bytes(b'{"status":"MAPPING_COMPLETED"}\n')
        backup = self.gff.with_suffix('.backup')
        backup.write_bytes(self.gff.read_bytes())
        self.gff.write_text(self.feature(131077,131078))
        rejected = self.call('map', '--out', output)
        self.assertEqual(rejected.returncode, 2, rejected.stderr)
        self.assertEqual(old_table.read_bytes(), b'previous results\n')
        self.assertEqual(old_status.read_bytes(), b'{"status":"MAPPING_COMPLETED"}\n')
        self.assertEqual(backup.read_text(), self.feature(1,131077))

    def test_hmmer_direction(self):
        for program in ("hmmscan", "hmmsearch"):
            protein = ["P1", "-", "3"]
            model = ["profile", "PF00010.1", "3"]
            target, query = (model, protein) if program == "hmmscan" else (protein, model)
            fields = target + query + "1e-5 10 0 1 1 1e-4 1e-5 10 0 1 3 1 3 1 3 0.9 demo".split()
            self.domains.write_text(f"# Program: {program}\n" + " ".join(fields) + "\n")
            self.material["pfam"] = {"path":self.domains.name,"format":"domtblout","program":program}
            self.write_config()
            out = self.root / program
            mapped = self.call("map", "--out", out)
            self.assertEqual(mapped.returncode, 0, mapped.stderr)
            row, = self.table(out / "domain_candidates.tsv")
            self.assertEqual((row["gene_id"], row["accession"], row["domain_end"]), ("G1","PF00010","3"))
        self.material["pfam"]["program"] = "hmmscan"
        self.write_config()
        self.assertNotEqual(self.call("map", "--out", self.root / "mismatch").returncode, 0)


if __name__ == "__main__":
    unittest.main()
