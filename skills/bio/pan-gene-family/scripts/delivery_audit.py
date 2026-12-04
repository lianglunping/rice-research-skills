"""Verify a study evidence manifest without modifying the release tree."""

import argparse
from collections import defaultdict
import csv
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile


STATES = {'detected', 'not_detected', 'unknown', 'excluded'}
HG_OBSERVED = 'observed_homology_group'
HG_INTACT = 'intact_homology_group'
OGG_OBSERVED = 'observed_orthologous_gene_group'
OGG_INTACT = 'intact_orthologous_gene_group'
PAIRED_GROUP_ENDPOINTS = {
    HG_OBSERVED: (HG_OBSERVED, HG_INTACT),
    HG_INTACT: (HG_OBSERVED, HG_INTACT),
    OGG_OBSERVED: (OGG_OBSERVED, OGG_INTACT),
    OGG_INTACT: (OGG_OBSERVED, OGG_INTACT),
}
ENDPOINT_UNITS = {
    HG_OBSERVED: 'material',
    HG_INTACT: 'material',
    OGG_OBSERVED: 'material',
    OGG_INTACT: 'material',
    'observed_tree_clade': 'material',
    'physical_dna': 'material',
    'physical_coding': 'material',
    'orthology_controls': 'control_case',
}
REQUIRED_STAGES = {'reference', 'member', 'denominator', 'source', 'script', 'figure', 'legend', 'deliverable'}
ROLES = {'target', 'comparison', 'alternative', 'outgroup'}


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


def read_table(path, fields):
    with path.open(newline='', encoding='utf-8') as handle:
        reader = csv.DictReader(handle, delimiter='\t')
        require(reader.fieldnames == fields, f'Unexpected table header: {path.name}')
        for row in reader:
            require(None not in row and all(value and value == value.strip() for value in row.values()),
                    f'Empty or malformed row at {path.name}:{reader.line_num}')
            yield row


def summarize(states):
    counts = dict.fromkeys(STATES, 0)
    for state in states:
        counts[state] += 1
    require(sum(counts.values()), 'Empty denominator table')
    return {
        'detected': counts['detected'],
        'callable': counts['detected'] + counts['not_detected'],
        'eligible': sum(counts.values()) - counts['excluded'],
        'unknown': counts['unknown'],
        'excluded': counts['excluded'],
    }


def read_roster(path):
    roster = {}
    targets = set()
    for row in read_table(path, ['unit_id', 'independent_id', 'role']):
        unit_id, independent_id, role = row['unit_id'], row['independent_id'], row['role']
        require(unit_id not in roster and role in ROLES, f'Repeated roster unit or unknown role: {unit_id}')
        if role == 'target':
            require(independent_id not in targets, f'Repeated independent target: {independent_id}')
            targets.add(independent_id)
        roster[unit_id] = role
    require(roster, 'Empty material roster')
    return roster


def check_roster(states, roster):
    if roster is None:
        return
    require(set(states) == set(roster), 'State table and material roster keys differ')
    for unit_id, role in roster.items():
        require((states[unit_id] == 'excluded') == (role != 'target'),
                f'Target denominator disagrees with material role for {unit_id}: {role}')


def read_counts(path, roster_path=None):
    units = {}
    for row in read_table(path, ['unit_id', 'state']):
        unit, state = row['unit_id'], row['state']
        require(unit not in units, f'Empty, repeated or malformed unit: {unit!r}')
        require(state in STATES, f'Invalid state for {unit}: {state}')
        units[unit] = state
    check_roster(units, read_roster(roster_path) if roster_path is not None else None)
    return summarize(units.values())


def read_group_counts(calls_path, membership_path, observed_endpoint, intact_endpoint, roster_path=None):
    paired_endpoints = {observed_endpoint, intact_endpoint}
    group_label = 'HG' if observed_endpoint == HG_OBSERVED else 'OGG'
    roster = read_roster(roster_path) if roster_path is not None else None
    calls = defaultdict(dict)
    for row in read_table(calls_path, ['unit_id', 'group_id', 'endpoint', 'state']):
        pair = (row['unit_id'], row['group_id'])
        endpoint, state = row['endpoint'], row['state']
        require(endpoint in paired_endpoints and state in STATES, f'Invalid group endpoint or state for {pair}')
        require(endpoint not in calls[pair], f'Repeated {group_label} material/group/endpoint key: {pair}, {endpoint}')
        calls[pair][endpoint] = state

    coding_states = defaultdict(set)
    loci = set()
    for row in read_table(membership_path, ['unit_id', 'group_id', 'locus_id', 'coding_state']):
        pair = (row['unit_id'], row['group_id'])
        locus = (*pair, row['locus_id'])
        coding = row['coding_state']
        require(locus not in loci, f'Repeated {group_label} member key: {locus}')
        require(pair in calls, f'{group_label} member missing material/group calls: {pair}')
        require(coding in {'intact', 'disrupted', 'unknown'}, f'Invalid {group_label} coding state: {locus}')
        loci.add(locus)
        coding_states[pair].add(coding)

    state_sets = defaultdict(dict)
    for pair, endpoints in calls.items():
        require(set(endpoints) == paired_endpoints, f'Missing paired observed/intact {group_label} endpoint: {pair}')
        observed, intact = endpoints[observed_endpoint], endpoints[intact_endpoint]
        member_states = coding_states.get(pair, set())
        require((observed == 'excluded') == (intact == 'excluded'), f'{group_label} endpoint eligibility differs: {pair}')
        if observed != 'excluded':
            require((observed == 'detected') == bool(member_states),
                    f'Observed {group_label} call disagrees with accepted member evidence: {pair}')
            require((intact == 'detected') == ('intact' in member_states),
                    f'Intact {group_label} call disagrees with accepted member evidence: {pair}')
            if observed == 'unknown' or ('unknown' in member_states and 'intact' not in member_states):
                require(intact == 'unknown', f'Intact {group_label} call requires unknown coding state: {pair}')
            elif member_states == {'disrupted'}:
                require(intact == 'not_detected', f'Assessed disrupted members require zero intact detection: {pair}')
        for endpoint, state in endpoints.items():
            state_sets[pair[1], endpoint][pair[0]] = state
    for states in state_sets.values():
        check_roster(states, roster)
    return {key: summarize(states.values()) for key, states in state_sets.items()}


def read_source_tasks(path, panels):
    tasks = defaultdict(list)
    for row in read_table(path, ['source_task_id', 'source_locator', 'panel_id', 'source_asset']):
        task, panel, asset = row['source_task_id'], row['panel_id'], row['source_asset']
        require(panel in panels and asset in panels[panel]['evidence']['source'],
                f'Source task {task} references an unknown panel or unlinked source asset: {panel}, {asset}')
        link = (row['source_locator'], panel, asset)
        require(link not in tasks[task], f'Repeated source task link: {task}, {panel}, {asset}')
        tasks[task].append(link)
    require(tasks, 'Empty source task crosswalk')
    return dict(tasks)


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
    group_counts = lru_cache(maxsize=None)(read_group_counts)
    panels_by_id = {}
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
        denominator = asset_paths[evidence['denominator'][0]]
        roster_name = panel.get('material_roster_asset')
        roster = None
        if roster_name is not None:
            require(unit == 'material' and roster_name in asset_paths,
                    f'Material roster requires a material panel and a registered asset: {ident}')
            roster = asset_paths[roster_name]
        group_id = panel.get('group_id')
        if group_id is not None:
            require(isinstance(group_id, str) and group_id.strip() and endpoint in PAIRED_GROUP_ENDPOINTS,
                    f'group_id requires a paired HG or OGG endpoint: {ident}')
            membership = panel.get('group_member_asset', panel.get('hg_member_asset'))
            require(membership in evidence['member'], f'Link the group membership TSV in member evidence: {ident}')
            grouped_counts = group_counts(denominator, asset_paths[membership], *PAIRED_GROUP_ENDPOINTS[endpoint], roster)
            require((group_id, endpoint) in grouped_counts, f'Group endpoint not found: {group_id}, {endpoint}')
            counts = grouped_counts[group_id, endpoint]
        else:
            require(endpoint not in {HG_INTACT, OGG_INTACT, OGG_OBSERVED},
                    f'Intact HG and OGG audits require group_id and paired endpoint keys: {ident}')
            counts = read_counts(denominator, roster)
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
        if group_id is not None:
            results[ident]['group_id'] = group_id
        panels_by_id[ident] = panel
    require(results, 'Declare at least one panel')
    receipt = {'status': 'EVIDENCE_VERIFIED', 'manifest_sha256': digest(manifest_path), 'assets_verified': len(assets),
               'asset_sha256': {name: item['sha256'] for name, item in assets.items()},
               'panels': results, 'scientific_review': 'REQUIRED'}
    if 'source_task_asset' in manifest:
        receipt['source_tasks'] = read_source_tasks(asset_paths[manifest['source_task_asset']], panels_by_id)
    return receipt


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
