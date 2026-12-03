"""Verify a study evidence manifest without modifying the release tree."""

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile


STATES = {'detected', 'not_detected', 'unknown', 'excluded'}
ENDPOINT_UNITS = {
    'observed_homology_group': 'material',
    'observed_tree_clade': 'material',
    'physical_dna': 'material',
    'physical_coding': 'material',
    'orthology_controls': 'control_case',
}
REQUIRED_STAGES = {'reference', 'member', 'denominator', 'source', 'script', 'figure', 'legend', 'deliverable'}


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def digest(path):
    signature = hashlib.sha256()
    with path.open('rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            signature.update(chunk)
    return signature.hexdigest()


def locate(root, name):
    relative = Path(name)
    require(not relative.is_absolute() and '..' not in relative.parts, f'Expected relative path: {name}')
    path = (root / relative).resolve()
    require(path.is_relative_to(root), f'Path escapes the release directory: {name}')
    return path


def read_counts(path):
    counts = dict.fromkeys(STATES, 0)
    units = set()
    with path.open(newline='', encoding='utf-8') as handle:
        reader = csv.DictReader(handle, delimiter='\t')
        require(reader.fieldnames == ['unit_id', 'state'], f'Unexpected table header: {path.name}')
        for row in reader:
            unit, state = row['unit_id'], row['state']
            require(unit and unit == unit.strip() and unit not in units and None not in row,
                    f'Empty, repeated or malformed unit: {unit!r}')
            require(state in STATES, f'Invalid state for {unit}: {state}')
            units.add(unit)
            counts[state] += 1
    require(units, 'Empty denominator table')
    return {
        'detected': counts['detected'],
        'callable': counts['detected'] + counts['not_detected'],
        'eligible': len(units) - counts['excluded'],
        'unknown': counts['unknown'],
        'excluded': counts['excluded'],
    }


def rebuild_panel(root, argv, output_paths):
    with tempfile.TemporaryDirectory(prefix='pan-delivery-') as scratch:
        scratch = Path(scratch).resolve()
        substitutions = {'{root}': str(root), '{out}': str(scratch), '{python}': sys.executable}
        command = [re.sub(r'\{(?:root|out|python)\}', lambda m: substitutions[m.group()], item) for item in argv]
        subprocess.run(command, cwd=scratch, check=True, stdout=sys.stderr)
        for item in output_paths:
            path = locate(scratch, item)
            require(path.is_file(), f'Missing rebuilt output: {item}')
            require(digest(path) == digest(locate(root, item)), f'Rebuilt output differs: {item}')


def audit(manifest_path, rebuild=False):
    manifest_path = Path(manifest_path).resolve()
    root = manifest_path.parent
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    require(manifest['schema_version'] == 1, 'Unsupported schema_version')
    assets = manifest['assets']
    require(isinstance(assets, dict) and assets, 'Declare release assets')
    asset_paths = {}
    for name, item in assets.items():
        path = locate(root, item['path'])
        require(path.is_file() and path.stat().st_size, f'Missing or empty asset: {name}')
        require(path not in asset_paths.values(), f'Repeated asset path: {item["path"]}')
        require(digest(path) == item['sha256'], f'Checksum mismatch: {name}')
        asset_paths[name] = path

    results = {}
    for panel in manifest['panels']:
        ident = panel['id']
        require(isinstance(ident, str) and ident.strip() and ident not in results, 'Invalid or duplicate panel ID')
        evidence = panel['evidence']
        require(set(evidence) == REQUIRED_STAGES, f'Incomplete evidence chain: {ident}')
        for stage, names in evidence.items():
            require(isinstance(names, list) and names and all(name in assets for name in names),
                    f'Missing evidence assets for {ident}: {stage}')
        stages = [name for names in evidence.values() for name in names]
        require(len(stages) == len(set(stages)), f'Reused evidence asset within panel: {ident}')
        endpoint = panel['endpoint']
        unit = panel['unit']
        require(ENDPOINT_UNITS.get(endpoint) == unit and unit is not None, f'Endpoint/unit mismatch: {ident}')
        require(isinstance(panel['threshold'], str) and panel['threshold'].strip(), f'Missing threshold: {ident}')
        require(isinstance(panel['qualifier'], str) and panel['qualifier'].strip(), f'Missing qualifier: {ident}')
        require(len(evidence['denominator']) == 1, f'Declare one unit-state table for {ident}')
        counts = read_counts(asset_paths[evidence['denominator'][0]])
        expected = panel['counts']
        require(isinstance(expected, dict) and all(type(count) is int for count in expected.values())
                and counts == expected, f'Numerator/denominator mismatch for {ident}: {counts}')
        argv = panel['rebuild_argv']
        require(isinstance(argv, list) and argv and all(isinstance(item, str) and item for item in argv),
                f'rebuild_argv must be a nonempty string array: {ident}')
        require(any('{out}' in item for item in argv), f'Rebuild must direct output to {{out}}: {ident}')
        if rebuild:
            rebuild_paths = [assets[name]['path'] for stage in ('source', 'figure') for name in evidence[stage]]
            rebuild_panel(root, argv, rebuild_paths)
        results[ident] = {'endpoint': endpoint, 'unit': unit, 'counts': counts, 'qualifier': panel['qualifier'],
                          'threshold': panel['threshold'], 'rebuild': 'PASS' if rebuild else 'NOT_RUN'}
    require(results, 'Declare at least one panel')
    return {'status': 'EVIDENCE_VERIFIED', 'manifest_sha256': digest(manifest_path), 'assets_verified': len(assets),
            'panels': results, 'scientific_review': 'REQUIRED'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', required=True)
    parser.add_argument('--rebuild', action='store_true', help='Execute trusted rebuild recipes in fresh scratch directories')
    args = parser.parse_args()
    try:
        print(json.dumps(audit(args.manifest, args.rebuild), ensure_ascii=False, indent=2))
    except (KeyError, TypeError, ValueError, OSError, subprocess.CalledProcessError) as error:
        print(str(error), file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
