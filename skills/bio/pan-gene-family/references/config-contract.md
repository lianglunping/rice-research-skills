# Configuration contract

JSON is used so the executable needs only the Python standard library. Paths in materials are relative to the configuration file or absolute. Gzip is detected from bytes, not suffix. The genome, GFF3 and protein files must belong to the same assembly/annotation release. `target_species` names the study focus; multi-species panels are allowed and each material retains its own `species`.

```json
{
  "run_id": "example_run",
  "target_species": "Plant A",
  "family": {"name": "bHLH", "pfam_accessions": ["PF00010"]},
  "materials": [{"id": "sample1", "species": "Plant A", "subgroup": "study_group", "role": "target", "genome": "/absolute/genome.fa", "gff": "/absolute/annotation.gff3", "protein": "/absolute/proteins.fa", "pfam": {"path": "/absolute/search.domtblout", "format": "domtblout", "program": "hmmsearch"}}],
  "backend": {"argv": ["python", "/absolute/backend.py", "--config", "/absolute/backend-config.json"], "cwd": "/absolute/run", "expected_outputs": ["/absolute/run/family_members.tsv"]}
}
```

For HMMER `domtblout`, set `program` to `hmmsearch` (target protein, query Pfam accession) or `hmmscan` (query protein, target Pfam accession). Omitted `program` retains the legacy `hmmsearch` default. When the table reports `# Program:`, it must agree with the configured or default program. Both directions retain the protein alignment coordinates and the independent domain E-value as reported by HMMER. E-values can differ across search spaces. For a native table use `format: "columns"`, explicit zero-based `columns: {"protein": 0, "accession": 1, "evalue": 2, "start": 3, "end": 4}`, delimiter (`\t` default or `whitespace`) and optional `header: true`. Protein/accession required; optional E-values are not synthesized. A configured E-value filter fails if a selected hit lacks a measured E-value. Domain coordinates are evidence, not a completeness decision. Prefer the search's registered gathering threshold and preserve its log. `family.max_evalue` is optional and only filters measured values.

The input checker streams genome and protein FASTA lengths. The first whitespace-delimited header token is the record ID. Each FASTA must contain at least one sequence, IDs must be unique within the file, and every record must contain sequence. The exact GFF3 sequence ID, after GFF3 percent-decoding, must match a genome FASTA ID. A genome may contain sequences without annotation.

Each GFF3 must contain at least one nine-column feature before any embedded FASTA. Coordinates are positive, one-based, inclusive, and ordered. Linear features must fit the external sequence and any declared sequence-region. For a circular sequence of length L, identify the top-level full-length landmark (1 through L) with `Is_circular=true`. A feature crossing the origin can use an end of L plus its post-origin position when the start is within the FASTA length and the feature does not exceed one turn. The declaration may follow the feature. The output `input_validation` reports the observed counts, circular sequence IDs and wrapped features per sequence ID. Invalid coordinates report the source path and line. [Sequence Ontology GFF3 specification](https://github.com/The-Sequence-Ontology/Specifications/blob/master/gff3.md#circular-genomes)

GFF gene roots and Parent links are preserved; known `gene:`/`transcript:` namespaces are normalized, but `.1` suffixes are not removed. Ensembl FASTA gene/transcript tags and GFF CDS protein_id are supported. Ambiguous or absent mappings are explicit rows. The discovery backend must check the underlying assembly/annotation pairing, translation and canonical isoform selection with its own QC.

`backend.argv` is an explicit argument array, never a shell template. `run` exports PAN_FAMILY_RUN_ID and PAN_FAMILY_CONFIG, records process exit and checks nonempty expected files and requires each to be newly created or changed in size/mtime during this invocation. Existing unchanged outputs fail; implicit resume is not supported. A future explicit resume adapter must verify input/parameter signatures before acceptance. Use absolute expected output paths. A remote backend needs a local receipt/checksum output produced by its wrapper; a remote pathname is not a local completion check. The helper does not interpret remote scientific state. Do not wrap an asynchronous submit command as completed analysis merely because submission exited zero.

For frequency analysis, use the backend configuration to register the tested unit, primary frequency scheme, alternative schemes, opportunity evidence, and requested plot families. See [example configuration and table contracts](group-frequency.md). Keep the same unit and cohort across threshold sensitivities. The portable CLI delegates scientific configuration to the backend through the existing argument array and `PAN_FAMILY_CONFIG`. The backend must implement and record the configured rules, and its result must pass the matching scientific gate.
