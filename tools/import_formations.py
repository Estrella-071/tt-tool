# SPDX-License-Identifier: GPL-3.0-only
"""Refresh the offline guide from an explicitly pinned public source revision.

Only JSON and PNG data is downloaded. No upstream build code is executed.
Run: python tools/import_formations.py --revision <full Git commit SHA>
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import urllib.request


REPOSITORY = 'qaz6209031/clash-critters-formations'
DESTINATION = Path(__file__).resolve().parent.parent / 'assets' / 'formations'


def validate_relative_path(relative):
    """Reject paths that can escape an output folder on Windows or POSIX."""
    if (not isinstance(relative, str) or not relative or relative.startswith('/')
            or '\\' in relative or ':' in relative or '..' in relative.split('/')):
        raise ValueError(f'Invalid artwork path: {relative}')


def output_path(directory, relative):
    validate_relative_path(relative)
    directory = directory.resolve()
    target = (directory / relative).resolve()
    if not target.is_relative_to(directory):
        raise ValueError(f'Artwork path escapes output folder: {relative}')
    return target


def download(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'tt-tool-guide-import'})
    with urllib.request.urlopen(request, timeout=40) as response:
        content = response.read(20 * 1024 * 1024 + 1)
    if len(content) > 20 * 1024 * 1024:
        raise ValueError('Source file exceeds import size limit')
    return content


def eligible(source, chapter):
    try:
        posted = datetime.fromisoformat(source['posted_at'].replace('Z', '+00:00'))
    except (KeyError, AttributeError, TypeError, ValueError):
        return False
    if chapter == 6:
        cutoff = datetime(2025, 1, 1, tzinfo=timezone.utc)
    elif 23 <= chapter <= 28:
        cutoff = datetime(2026, 10, 22, 7, tzinfo=timezone.utc)
    else:
        cutoff = datetime(2026, 8, 28, 7, tzinfo=timezone.utc)
    return posted.tzinfo is not None and posted >= cutoff


def compile_guide(chapters, sources, catalog, revision, sprites):
    """Keep the website's source selection and explicit nonconsecutive coverage."""
    forms = {form['form_id']: form for form in catalog['forms']}
    families = [{'family': family['family_id'], 'name': family['family_name'],
                 'forms': [form for form in family['forms'].values() if form]}
                for family in catalog['families']]
    entries = []
    for sprite in sprites:
        relative = sprite['path'].split('reference-sprites/', 1)[1]
        validate_relative_path(relative)
        form = forms[Path(relative).stem]
        entries.append({'family': form['family_id'], 'form': form['form_id'],
                        'name': form['name'], 'tier': form['tier'],
                        'element': form['element'], 'role': form['role'],
                        'glitter': relative.startswith('glitter/'),
                        'path': 'units/' + relative, 'source_blob': sprite['sha']})
    records = []
    coverage = set()
    for chapter, reviewed in sorted(chapters.items()):
        for record in reviewed:
            if not record.get('selected_for_website', True):
                continue
            source_id = record['source_message_id']
            reference_ids = {source_id, record.get('board_source_message_id', source_id),
                             *record.get('supporting_message_ids', [])}
            if not all(eligible(sources.get(key, {}), chapter) for key in reference_ids):
                continue
            stages = record.get('website_stage_numbers', record.get(
                'caption_stage_numbers', list(range(record['stage_start'], record['stage_end'] + 1))))
            if not stages:
                continue
            if (len(set(stages)) != len(stages)
                    or any(isinstance(stage, bool) or not isinstance(stage, int)
                           or not 1 <= stage <= 80 for stage in stages)):
                raise ValueError(f'Invalid stage coverage: {source_id}')
            board = record['board']
            if len(board) != 5 or any(len(row) != 5 for row in board):
                raise ValueError(f'Invalid board size: {source_id}')
            cells = [(row, column, form)
                     for row, line in enumerate(board)
                     for column, form in enumerate(line) if form]
            if len(cells) != record.get('deployed_count', 15):
                raise ValueError(f'Deployed unit count differs: {source_id}')
            family_ids = [forms[form.split(':')[0]]['family_id'] for _, _, form in cells]
            if len(set(family_ids)) != len(family_ids):
                raise ValueError(f'Duplicate family: {source_id}')
            for stage in stages:
                key = (chapter, stage)
                if key in coverage:
                    raise ValueError(f'Duplicate stage: {key}')
                coverage.add(key)
            source = sources[source_id]
            records.append({'chapter': chapter, 'stages': stages, 'cells': cells,
                            'level': record['tatari_level'], 'source_id': source_id,
                            'url': source['source_message_url'],
                            'notes': record.get('notes', ''),
                            'needs_review': record.get('needs_review', False)
                                            or record.get('capture_type') == 'reconstructed'})
    return {'schema': 1,
            'source': {'url': 'https://critterformations.com/',
                       'repository': f'https://github.com/{REPOSITORY}',
                       'revision': revision,
                       'imported_at': datetime.now(timezone.utc).isoformat(),
                       'catalog_source': catalog['source_url'],
                       'catalog_version': catalog['source_version'],
                       'stage_count': len(coverage),
                       'orientation': 'Rows front to rear (top to bottom); columns left to right; zero based.'},
            'families': families, 'catalog': entries, 'formations': records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--revision', required=True, help='Full upstream Git commit SHA')
    parser.add_argument('--output', type=Path, default=DESTINATION)
    args = parser.parse_args()
    if not re.fullmatch('[0-9a-f]{40}', args.revision):
        parser.error('--revision must be a full lowercase Git commit SHA')
    raw_root = f'https://raw.githubusercontent.com/{REPOSITORY}/{args.revision}/'
    tree = json.loads(download(f'https://api.github.com/repos/{REPOSITORY}/git/trees/{args.revision}?recursive=1'))
    if tree.get('truncated'):
        raise ValueError('Incomplete source tree')
    sprites = [entry for entry in tree['tree']
               if entry['path'].startswith('2026-10-05/reference-sprites/')
               and entry['path'].endswith('.png')
               and not entry['path'].endswith('-glitter.png')]
    paths = ['data/source-index.json', '2026-10-05/tatari-reference.json']
    paths += [f'stage-{chapter}/reviewed-formations.json' for chapter in range(1, 80)]
    with ThreadPoolExecutor(max_workers=12) as pool:
        data = dict(zip(paths, pool.map(lambda path: download(raw_root + path), paths)))
        chapters = {chapter: json.loads(data[f'stage-{chapter}/reviewed-formations.json'])
                    for chapter in range(1, 80)}
        sources = {source['id']: source for source in json.loads(data['data/source-index.json'])}
        catalog = json.loads(data['2026-10-05/tatari-reference.json'])
        guide = compile_guide(chapters, sources, catalog, args.revision, sprites)
        images = list(pool.map(lambda entry: download(raw_root + entry['path']), sprites))
    for entry, image in zip(sprites, images):
        blob = b'blob ' + str(len(image)).encode('ascii') + b'\0' + image
        if (not image.startswith(b'\x89PNG\r\n\x1a\n')
                or hashlib.sha1(blob).hexdigest() != entry['sha']):
            raise ValueError(f'Source image hash differs: {entry["path"]}')
    targets = [output_path(args.output, entry['path']) for entry in guide['catalog']]
    guide_path = output_path(args.output, 'guide.json')
    for target, image in zip(targets, images):
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(image)
    args.output.mkdir(parents=True, exist_ok=True)
    guide_path.write_text(
        json.dumps(guide, ensure_ascii=False, separators=(',', ':')) + '\n', encoding='utf-8')
    print(f'Imported {guide["source"]["stage_count"]} stages, '
          f'{len(guide["formations"])} source boards and {len(images)} sprites at {args.revision}')


if __name__ == '__main__':
    main()
