---
name: pan-gene-family
description: Audit plant pan-gene-family inputs, map Pfam candidates, distinguish sequence-group detection from physical pan-locus occupancy, and prepare reproducible figure and manuscript deliverables.
---

# Plant pan-gene-family analysis

1. Register independent target materials, comparison assemblies, species, assembly releases and annotation versions. Validate the input files and audit protein-to-gene mappings using the [CLI contract](references/config-contract.md).
2. Search complete proteomes or genomes with a caller-supplied discovery backend. Record search parameters, reference sequences, positive and negative controls, atypical members, domain architecture and evidence for each candidate. Audit unresolved mappings. Accept members using family-specific evidence. The bundled `map` command reports domain candidates.
3. Record gene locus, transcript, orthogroup, supported tree branch and physical locus as separate identifiers. Preserve conflicting assignments and distinguish duplicates from isoforms. Use independently verified flanking context for physical positions.
4. Define detection opportunity per endpoint. Count distinct materials per sequence group. For verified physical loci, retain present, callable absent and unknown states for each target. Run the [occupancy example](README.md) and apply the [frequency contract](references/group-frequency.md) to the chosen endpoint. Preserve separate calls for DNA presence and coding integrity.
5. Register a task's deliverables, required inputs, exclusions and scientific acceptance before running the backend. Keep missing-data, failed, completed and scientifically reviewed states distinct. Expression comparisons need matching assay materials. Treat sequence conservation, selection tests, domain homology and inferred loss as separate claims.
6. Prepare reproducible analysis and plotting environments, figure-level source packages, English legends and aligned Chinese/English Methods and Results. Use the [release and cold-start procedure](references/reproducible-delivery.md).
7. Audit a figure or claim from source tasks and pinned references through member and unit decisions to the plotted source, rebuild script, figures, legend and written deliverable. Run `audit-delivery` and review endpoint units, denominators, coverage, orthology ambiguities, and claim qualifiers using the [evidence manifest contract](references/delivery-audit.md).

For paired HG and OGG analyses, verify observed and intact calls against accepted member evidence and link the independent material roster. Include comparisons and outgroups explicitly in the roster. The audit receipt records the verified asset digests.
