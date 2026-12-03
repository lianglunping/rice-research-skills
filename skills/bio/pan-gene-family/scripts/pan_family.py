#!/usr/bin/env python3
"""Portable input audit, Pfam-to-locus mapping and explicit backend launcher."""
import argparse
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from datetime import datetime, timezone
from urllib.parse import unquote

def open_text(path):
    with open(path, 'rb') as handle:
        compressed = handle.read(2) == b'\x1f\x8b'
    return gzip.open(path, 'rt') if compressed else open(path)

def key(value):
    return re.sub('^(gene|transcript|mRNA|protein|CDS):', '', value)

def load(path):
    path = Path(path).resolve()
    config = json.loads(path.read_text())
    if not (config.get('run_id') and config.get('target_species')):
        raise ValueError('run_id and target_species required')
    if not config.get('family', {}).get('name'):
        raise ValueError('family.name required')
    if not config['family'].get('pfam_accessions'):
        raise ValueError('family.pfam_accessions required')
    materials = config.get('materials', [])
    if not (materials and len({m['id'] for m in materials}) == len(materials)):
        raise ValueError('material IDs must be unique')
    if not any((m.get('role') == 'target' for m in materials)):
        raise ValueError('at least one target required')
    for m in materials:
        if not re.fullmatch('[A-Za-z0-9_.-]+', m['id']):
            raise ValueError('unsafe material ID')
        if not m.get('role') in ('target', 'comparison'):
            raise ValueError('role must be target/comparison')
        if not (m.get('species') and 'subgroup' in m):
            raise ValueError('species and subgroup required')
        for field in ('genome', 'gff', 'protein'):
            p = Path(m[field]).expanduser()
            m[field] = str((path.parent / p).resolve() if not p.is_absolute() else p.resolve())
            if not Path(m[field]).is_file():
                raise ValueError(f'missing {field}: {m[field]}')
        if m.get('pfam'):
            p = Path(m['pfam']['path']).expanduser()
            m['pfam']['path'] = str((path.parent / p).resolve() if not p.is_absolute() else p.resolve())
            if not Path(m['pfam']['path']).is_file():
                raise ValueError('missing Pfam table')
    return config

def fasta_lengths(path, trim_stop=False):
    ident, header = None, None
    length = terminal_stops = 0
    seen = set()
    at_line_start = True
    with open_text(path) as handle:
        # Bounded reads also handle a chromosome written on a single line.
        while chunk := handle.readline(65536):
            if at_line_start and chunk.startswith('>'):
                if ident is not None:
                    if not length:
                        raise ValueError(f'{path}: empty FASTA record {ident!r}')
                    yield ident, header, length - terminal_stops
                header_chunks = [chunk[1:]]
                while not chunk.endswith('\n') and (chunk := handle.readline(65536)):
                    header_chunks.append(chunk)
                header = ''.join(header_chunks).strip()
                if not header:
                    raise ValueError(f'{path}: missing FASTA ID')
                ident = header.split(maxsplit=1)[0]
                if ident in seen:
                    raise ValueError(f'{path}: duplicate FASTA ID {ident!r}')
                seen.add(ident)
                length = terminal_stops = 0
            else:
                residues = ''.join(chunk.split())
                if residues:
                    if ident is None:
                        raise ValueError(f'{path}: FASTA sequence before first header')
                    length += len(residues)
                    if trim_stop:
                        without_stops = len(residues.rstrip('*'))
                        terminal_stops = len(residues) - without_stops if without_stops else terminal_stops + len(residues)
            at_line_start = chunk.endswith('\n')
    if ident is None:
        raise ValueError(f'{path}: no FASTA records')
    if not length:
        raise ValueError(f'{path}: empty FASTA record {ident!r}')
    yield ident, header, length - terminal_stops


def annotation(path, genome_lengths, build_graph):
    parents, genes, protein_links, cds_lengths = {}, set(), {}, {}
    regions, linear_bounds, wrapped, circular = {}, {}, {}, set()
    features = 0

    def location(seqid, line_no):
        if seqid not in genome_lengths:
            raise ValueError(f'{path}:{line_no}: GFF3 seqid {seqid!r} is missing from genome FASTA')
        return genome_lengths[seqid]

    def coordinates(start_text, end_text, line_no):
        if not (start_text.isascii() and start_text.isdecimal() and end_text.isascii() and end_text.isdecimal()):
            raise ValueError(f'{path}:{line_no}: GFF3 coordinates must be integers')
        start, end = int(start_text), int(end_text)
        if not 1 <= start <= end:
            raise ValueError(f'{path}:{line_no}: invalid one-based GFF3 interval {start}–{end}')
        return start, end

    with open_text(path) as handle:
        for line_no, line in enumerate(handle, 1):
            if line.rstrip() == '##FASTA':
                break
            if line.startswith(('##sequence-region ', '##sequence-region\t', '##sequence-region\n')) or line == '##sequence-region':
                parts = line.split()
                if len(parts) != 4:
                    raise ValueError(f'{path}:{line_no}: malformed GFF3 sequence-region directive')
                _, raw_seqid, start_text, end_text = parts
                seqid = unquote(raw_seqid)
                start, end = coordinates(start_text, end_text, line_no)
                length = location(seqid, line_no)
                if end > length:
                    raise ValueError(f'{path}:{line_no}: sequence-region {seqid!r}:{start}–{end} exceeds FASTA length {length}')
                if seqid in regions:
                    raise ValueError(f'{path}:{line_no}: duplicate sequence-region for {seqid!r}')
                regions[seqid] = start, end
                continue
            if line.startswith('#') or not line.strip():
                continue
            fields = line.rstrip('\r\n').split('\t')
            if len(fields) != 9:
                raise ValueError(f'{path}:{line_no}: GFF3 requires nine columns')
            seqid = unquote(fields[0])
            length = location(seqid, line_no)
            start, end = coordinates(fields[3], fields[4], line_no)
            if start > length or end - start + 1 > length:
                raise ValueError(f'{path}:{line_no}: GFF3 interval {seqid!r}:{start}–{end} exceeds FASTA length {length} even for a single circular wrap')
            if end > length:
                # A full-length circular landmark may appear after this feature.
                count, first_line, first_start, first_end = wrapped.get(seqid, (0, line_no, start, end))
                wrapped[seqid] = count + 1, first_line, first_start, first_end
            else:
                lower, upper = linear_bounds.get(seqid, ((start, line_no), (end, line_no)))
                linear_bounds[seqid] = min(lower, (start, line_no)), max(upper, (end, line_no))
            features += 1

            if not build_graph and 'Is_circular' not in fields[8]:
                continue
            attrs = dict(x.split('=', 1) for x in fields[8].split(';') if '=' in x)
            ident = unquote(attrs.get('ID', ''))
            ps = [unquote(x) for x in attrs.get('Parent', '').split(',') if x]
            if attrs.get('Is_circular') == 'true':
                if start != 1 or end != length or ps:
                    raise ValueError(f'{path}:{line_no}: Is_circular=true requires a full-length landmark without Parent')
                circular.add(seqid)
            if not build_graph:
                continue
            if fields[2] in ('gene', 'pseudogene'):
                genes.add(ident)
            if ident and ps:
                parents.setdefault(ident, set()).update(ps)
            if fields[2] == 'CDS':
                for tx in ps:
                    cds_lengths[tx] = cds_lengths.get(tx, 0) + end - start + 1
                for prot in (attrs.get('protein_id'), attrs.get('Name')):
                    if prot:
                        protein_links.setdefault(key(unquote(prot)), set()).update(ps)

    if not features:
        raise ValueError(f'{path}: no GFF3 feature rows before embedded FASTA or end of file')
    for seqid, (_, line_no, start, end) in wrapped.items():
        if seqid not in circular:
            raise ValueError(f'{path}:{line_no}: GFF3 interval {seqid!r}:{start}–{end} exceeds FASTA length {genome_lengths[seqid]} without a full-length Is_circular=true landmark')
    for seqid, (region_start, region_end) in regions.items():
        if seqid in linear_bounds:
            (start, start_line), (end, end_line) = linear_bounds[seqid]
            if start < region_start or end > region_end:
                line_no = start_line if start < region_start else end_line
                raise ValueError(f'{path}:{line_no}: GFF3 feature outside declared sequence-region {seqid!r}:{region_start}–{region_end}')
    validation = {
        'gff_features': features,
        'gff_sequence_regions': len(regions),
        'circular_seqids': sorted(circular),
        'wrapped_features': {seqid: wrapped[seqid][0] for seqid in sorted(wrapped)},
    }

    def roots(ident, visited=None):
        visited = set() if visited is None else visited
        if ident in visited:
            raise ValueError('cyclic GFF parent graph: ' + ident)
        if ident in genes:
            return {key(ident)}
        if ident not in parents:
            candidates = [prefix + ident for prefix in ('gene:', 'transcript:', 'mRNA:', 'protein:', 'CDS:') if prefix + ident in genes or prefix + ident in parents]
            return set().union(*(roots(candidate, visited | {ident}) for candidate in candidates))
        result = set()
        for parent in parents.get(ident, set()):
            result.update(roots(parent, visited | {ident}))
        return result
    return roots, protein_links, cds_lengths, validation

def domains(spec):
    """Require explicit native table columns; HMMER domtblout has a fixed parser."""
    hits = []
    with open_text(spec['path']) as handle:
        if spec.get('format') == 'domtblout':
            program = spec.get('program', 'hmmsearch')
            if program not in ('hmmsearch', 'hmmscan'):
                raise ValueError('domtblout program must be hmmsearch or hmmscan')
            protein_col, accession_col = (0, 4) if program == 'hmmsearch' else (3, 1)
            for line_no, line in enumerate(handle, 1):
                if line.startswith('# Program:'):
                    reported = line.split(':', 1)[1].strip()
                    if reported != program:
                        raise ValueError(f"{spec['path']}:{line_no}: domtblout reports {reported!r}, but Pfam program is {program!r}")
                if not line.strip() or line.startswith('#'):
                    continue
                f = line.split()
                if len(f) < 22:
                    raise ValueError(f"{spec['path']}:{line_no}: invalid domtblout")
                hits.append((f[protein_col], f[accession_col].split('.')[0], float(f[12]), int(f[17]), int(f[18])))
        else:
            columns = spec.get('columns')
            if not (columns and {'protein', 'accession'} <= columns.keys()):
                raise ValueError('native Pfam needs explicit 0-based columns')
            delimiter = spec.get('delimiter', '\t')
            for line in handle:
                if not line.strip() or line.startswith('#'):
                    continue
                f = line.rstrip('\n').split(delimiter) if delimiter != 'whitespace' else line.split()
                try:
                    prot, acc = (f[columns['protein']], f[columns['accession']].split('.')[0])
                    if not re.fullmatch('PF\\d{5}', acc):
                        if spec.get('header', False):
                            continue
                        raise ValueError('not a Pfam accession: ' + acc)
                    val = lambda k: f[columns[k]] if k in columns else ''
                    hits.append((prot, acc, float(val('evalue')) if val('evalue') else None, val('start'), val('end')))
                except (IndexError, ValueError) as error:
                    raise ValueError('invalid Pfam table row: ' + line[:140]) from error
    return hits

def material_inputs(material, build_graph):
    genome_lengths = {ident: length for ident, _, length in fasta_lengths(material['genome'])}
    roots, protein_links, _, validation = annotation(material['gff'], genome_lengths, build_graph)
    validation.update(genome_sequences=len(genome_lengths), genome_bases=sum(genome_lengths.values()))
    return roots, protein_links, validation


def audit_material(material, accessions, max_evalue=None):
    roots, protein_links, validation = material_inputs(material, build_graph=True)
    mapping, records = {}, []
    for prot, header, length in fasta_lengths(material['protein'], trim_stop=True):
        refs = {key(prot)} | protein_links.get(key(prot), set())
        for field in ('gene', 'transcript', 'protein_id'):
            refs.update((key(x) for x in re.findall('(?:^|\\s)' + field + '[:=]([^\\s]+)', header)))
        loci = set()
        for ref in refs:
            loci.update(roots(ref))
        state = 'mapped' if len(loci) == 1 else 'unmapped' if not loci else 'ambiguous'
        gene = next(iter(loci)) if len(loci) == 1 else ''
        mapping[prot] = (gene, state, length)
        records.append({'material_id': material['id'], 'species': material['species'], 'subgroup': material['subgroup'], 'role': material['role'], 'protein_id': prot, 'gene_id': gene, 'mapping_state': state, 'protein_length': length})
    selected, unresolved = ([], [])
    if material.get('pfam'):
        for prot, acc, ev, start, end in domains(material['pfam']):
            if acc in accessions and max_evalue is not None and (ev is None):
                raise ValueError('configured E-value filter requires measured E-values')
            if acc not in accessions or (max_evalue is not None and ev is not None and (ev > max_evalue)):
                continue
            gene, state, length = mapping.get(prot, ('', 'protein_not_found', ''))
            row = {'material_id': material['id'], 'species': material['species'], 'subgroup': material['subgroup'], 'role': material['role'], 'protein_id': prot, 'gene_id': gene, 'stable_id': material['id'] + '__' + gene if gene else '', 'accession': acc, 'evalue': ev if ev is not None else '', 'domain_start': start, 'domain_end': end, 'protein_length': length, 'mapping_state': state, 'member_status': 'domain_candidate_not_validated'}
            (selected if state == 'mapped' else unresolved).append(row)
    validation['protein_records'] = len(records)
    return records, selected, unresolved, validation

def write_table(path, rows):
    if not rows:
        path.write_text('status\nNO_RECORDS\n')
        return
    with path.open('w', newline='') as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), delimiter='\t')
        writer.writeheader()
        writer.writerows(rows)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    if len(sys.argv) > 1 and sys.argv[1] == 'audit-delivery':
        # The sibling entry also works from an extracted directory with Python -I.
        audit_script = Path(__file__).resolve().with_name('delivery_audit.py')
        sys.exit(subprocess.call([sys.executable, '-I', str(audit_script), *sys.argv[2:]]))
    parser.add_argument('command', choices=['validate', 'audit', 'map', 'plan', 'run', 'audit-delivery'])
    parser.add_argument('--config', required=True)
    parser.add_argument('--out', help='New output directory for audit, map or run')
    args = parser.parse_args()
    config = load(args.config)
    targets = [m['id'] for m in config['materials'] if m['role'] == 'target']
    if args.command in ('plan', 'run'):
        backend = config.get('backend', {})
        argv = backend.get('argv')
        if not (isinstance(argv, list) and argv and all((isinstance(x, str) for x in argv))):
            raise ValueError('backend.argv must be explicit string array')
        if args.command == 'plan':
            print(json.dumps({'run_id': config['run_id'], 'target_materials': targets, 'argv': argv, 'cwd': backend.get('cwd'), 'completion_contract': backend.get('expected_outputs', [])}, ensure_ascii=False, indent=2))
            return
    if args.command == 'validate':
        input_validation = {}
        for material in config['materials']:
            _, _, validation = material_inputs(material, build_graph=False)
            validation['protein_records'] = sum(1 for _ in fasta_lengths(material['protein']))
            input_validation[material['id']] = validation
        print(json.dumps({'status': 'INPUT_VALIDATED', 'target_materials': targets, 'N': len(targets), 'input_validation': input_validation}))
        return
    if not args.out:
        raise ValueError('--out is required for map/run')
    output = Path(args.out).resolve()
    output.mkdir(parents=True, exist_ok=False)
    provenance = {'run_id': config['run_id'], 'started_at': datetime.now(timezone.utc).isoformat(), 'target_materials': targets, 'N': len(targets), 'config_sha256': hashlib.sha256(Path(args.config).read_bytes()).hexdigest(), 'status': 'RUNNING'}
    state = output / 'status.json'
    state.write_text(json.dumps(provenance, indent=2))
    try:
        if args.command in ('audit', 'map'):
            all_records, selected, unresolved = [], [], []
            provenance['input_validation'] = {}
            for material in config['materials']:
                if args.command == 'map':
                    if not material.get('pfam'):
                        raise ValueError('map requires Pfam evidence for each included material')
                r, s, u, validation = audit_material(material, set(config['family']['pfam_accessions']), config['family'].get('max_evalue'))
                provenance['input_validation'][material['id']] = validation
                all_records.extend(r)
                selected.extend(s)
                unresolved.extend(u)
            write_table(output / 'protein_gene_map.tsv', all_records)
            write_table(output / 'domain_candidates.tsv', selected)
            write_table(output / 'unresolved_candidates.tsv', unresolved)
            provenance.update(status='MAPPING_COMPLETED', mapped_candidate_loci=len({(r['material_id'], r['gene_id']) for r in selected}), mapped_domain_records=len(selected), unresolved_domain_records=len(unresolved), unmapped_proteins=sum((r['mapping_state'] != 'mapped' for r in all_records)), target_candidate_loci=len({(r['material_id'], r['gene_id']) for r in selected if r['role'] == 'target'}), comparison_candidate_loci=len({(r['material_id'], r['gene_id']) for r in selected if r['role'] == 'comparison'}), scientific_status='CANDIDATES_ONLY_NOT_FAMILY_ACCEPTANCE')
        else:
            backend = config['backend']
            expected = backend.get('expected_outputs', [])
            if not (expected and all((Path(p).is_absolute() for p in expected))):
                raise ValueError('run requires non-empty absolute expected_outputs')
            before = {p: (Path(p).stat().st_mtime_ns, Path(p).stat().st_size) if Path(p).is_file() else None for p in expected}
            with (output / 'stdout.log').open('w') as stdout, (output / 'stderr.log').open('w') as stderr:
                proc = subprocess.run(backend['argv'], cwd=backend.get('cwd'), stdout=stdout, stderr=stderr, check=False, env={**os.environ, 'PAN_FAMILY_RUN_ID': config['run_id'], 'PAN_FAMILY_CONFIG': str(Path(args.config).resolve())})
            missing = [p for p in expected if not Path(p).is_file() or Path(p).stat().st_size == 0]
            stale = [p for p in expected if Path(p).is_file() and before[p] == (Path(p).stat().st_mtime_ns, Path(p).stat().st_size)]
            provenance.update(exit_code=proc.returncode, missing_outputs=missing, stale_outputs=stale, argv=backend['argv'])
            if not (proc.returncode == 0 and (not missing) and (not stale)):
                raise ValueError('backend failed, missing outputs, or stale outputs without fresh run evidence')
            provenance.update(status='BACKEND_COMPLETED', scientific_status='REQUIRES_MODULE_ACCEPTANCE')
    except (Exception, KeyboardInterrupt) as error:
        provenance.update(status='FAILED', error=str(error))
        raise
    finally:
        provenance['finished_at'] = datetime.now(timezone.utc).isoformat()
        state.write_text(json.dumps(provenance, ensure_ascii=False, indent=2))
    print(json.dumps(provenance, ensure_ascii=False))
if __name__ == '__main__':
    try:
        main()
    except (AssertionError, ValueError, KeyError, OSError, EOFError) as error:
        print(str(error), file=sys.stderr)
        sys.exit(2)
