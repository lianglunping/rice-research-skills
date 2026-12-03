"""Build the synthetic figure and source from its material-level evidence."""

import csv
from pathlib import Path
import sys
from xml.sax.saxutils import escape


def main(root, out):
    with (root / 'states.tsv').open(newline='') as handle:
        rows = list(csv.DictReader(handle, delimiter='\t'))
    with (root / 'members.tsv').open(newline='') as handle:
        materials = {row['material'] for row in csv.DictReader(handle, delimiter='\t')}
    if materials != {row['unit_id'] for row in rows if row['state'] == 'detected'}:
        raise ValueError('Synthetic member catalogue and state table disagree')
    detected = len(materials)
    callable_count = detected + sum(row['state'] == 'not_detected' for row in rows)
    unknown = sum(row['state'] == 'unknown' for row in rows)
    eligible = callable_count + unknown
    (out / 'plot_source.tsv').write_text(
        f'group\tdetected\tcallable\teligible\tunknown\nG1\t{detected}\t{callable_count}\t{eligible}\t{unknown}\n',
        encoding='utf-8',
    )
    label = escape(f'G1 detected in {detected} of {callable_count} assessed materials')
    (out / 'panel.svg').write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="400" height="88" viewBox="0 0 400 88">\n'
        f'<text x="20" y="30" font-size="16">{label}</text>\n'
        '<rect x="20" y="47" width="360" height="20" fill="#ddd"/>\n'
        f'<rect x="20" y="47" width="{360 * detected // callable_count}" height="20" fill="#276d85"/>\n'
        '</svg>\n',
        encoding='utf-8',
    )


if __name__ == '__main__':
    main(Path(sys.argv[1]), Path(sys.argv[2]))
