# Plant pan-gene-family helpers

Requires Python 3.9 or later. Run from this skill directory. The synthetic example represents three independent target materials at two physical loci.

```sh
python3 -I scripts/occupancy.py examples/panel.txt examples/calls.tsv
python3 -I tests/test_behavior.py
python3 -I tests/test_occupancy.py
```

At L1, one material is present, one is confidently absent and one is unknown. The callable frequency is 1/2 and the possible full-panel range is [1/3, 2/3]. At L2 all three calls are unknown, giving an undefined callable frequency and the full range [0, 1]. Include an explicit state for each registered material and locus. Compare the represented loci to the independently registered locus list before interpreting a study.

Use `python3 scripts/pan_family.py --help` for the input-audit and backend commands. The tests create synthetic FASTA, GFF3 and domain tables in temporary directories and exercise mapping, role handling, backend failure and stale-output detection. For a new study, supply your own matched genome, annotation, proteome, domain evidence and analysis backend. See the [configuration contract](references/config-contract.md) and [release procedure](references/reproducible-delivery.md).

Verify the synthetic reference-to-deliverable chain and rebuild its figure from distinct-material evidence:

```sh
python3 -I scripts/pan_family.py audit-delivery --manifest examples/delivery/manifest.json --rebuild
python3 -I tests/test_delivery_audit.py -v
```
