# SPDX-License-Identifier: GPL-3.0-only
"""Offline, source-qualified main-stage formations and Tatari family catalog."""
from dataclasses import dataclass
import json
from pathlib import Path


ASSET_DIRECTORY = Path(__file__).resolve().parent.parent / 'assets' / 'formations'
CHAPTER_COUNT = 79
STAGES_PER_CHAPTER = 80


@dataclass(frozen=True)
class Formation:
    """A guide board; row zero is the front and column zero is the left."""

    chapter: int
    stage_start: int
    stage_end: int
    stages: tuple[int, ...]
    cells: tuple[tuple[int, int, str], ...]
    forms: tuple[tuple[int, int, str], ...]
    level: int | None
    source_id: str
    url: str
    notes: str
    needs_review: bool = False

    @property
    def families(self):
        return tuple(family for _, _, family in self.cells)


class FormationGuide:
    """Read the bundled snapshot without network access or inferred stage ranges."""

    def __init__(self, path=None):
        path = Path(path) if path is not None else ASSET_DIRECTORY / 'guide.json'
        data = json.loads(path.read_text(encoding='utf-8'))
        if data.get('schema') != 1:
            raise ValueError('Unsupported formation guide schema')
        self.metadata = data['source']
        self.revision = self.metadata['revision']
        self.catalog = tuple({**entry, 'path': path.parent / entry['path']}
                             for entry in data['catalog'])
        self.families = {entry['family']: entry for entry in data['families']}
        self._forms = {entry['form']: entry['family'] for entry in self.catalog}
        self._form_metadata = {}
        for entry in self.catalog:
            form = entry['form'] + (':glitter' if entry['glitter'] else '')
            self._form_metadata[form] = {
                'form': form, 'family': entry['family'], 'name': entry['name'],
                'tier': entry['tier'], 'glitter': entry['glitter'],
                'element': entry['element'], 'role': entry['role'],
                'icon_path': str(entry['path']),
            }
        self._stages = {}
        self.formations = []
        for record in data['formations']:
            forms = tuple(tuple(cell) for cell in record['cells'])
            cells = tuple((row, column, self.family_for(form))
                          for row, column, form in forms)
            if (not forms or len(cells) > 15
                    or len({family for _, _, family in cells}) != len(cells)
                    or len({(row, column) for row, column, _ in cells}) != len(cells)
                    or any(not 0 <= row < 5 or not 0 <= column < 5
                           for row, column, _ in cells)):
                raise ValueError('Invalid formation board')
            stages = tuple(record['stages'])
            if (not stages or len(set(stages)) != len(stages)
                    or any(isinstance(stage, bool) or not isinstance(stage, int)
                           or not 1 <= stage <= 80 for stage in stages)):
                raise ValueError('Invalid formation stage coverage')
            formation = Formation(
                chapter=record['chapter'], stage_start=min(stages), stage_end=max(stages),
                stages=stages, cells=cells, forms=forms, level=record['level'],
                source_id=record['source_id'], url=record['url'],
                notes=record.get('notes', ''), needs_review=record.get('needs_review', False))
            self.formations.append(formation)
            for stage in stages:
                key = (formation.chapter, stage)
                if key in self._stages:
                    raise ValueError('Duplicate formation stage coverage')
                self._stages[key] = formation
        self.formations = tuple(self.formations)
        self._alternatives = {}
        self._third_formations = {}
        alternative_path = path.parent / 'taptap-35.json'
        if path.name == 'guide.json' and alternative_path.exists():
            alternatives = json.loads(alternative_path.read_text(encoding='utf-8'))
            if alternatives.get('schema') != 1:
                raise ValueError('Unsupported alternate formation schema')
            records = [(record, self._alternatives) for record in alternatives['formations']]
            records += [(record, self._third_formations)
                        for record in alternatives.get('third_formations', [])]
            for record, destination in records:
                forms = tuple(tuple(cell) for cell in record['cells'])
                cells = tuple((row, column, self.family_for(form)) for row, column, form in forms)
                stages = tuple(record['stages'])
                if (not stages or len(set(stages)) != len(stages)
                        or any(not isinstance(stage, int) or isinstance(stage, bool)
                               or not 1 <= stage <= 80 for stage in stages)
                        or not forms or len(forms) > 15
                        or len({cell[:2] for cell in cells}) != len(cells)
                        or len({cell[2] for cell in cells}) != len(cells)
                        or any(not 0 <= row < 5 or not 0 <= column < 5
                               for row, column, _ in cells)):
                    raise ValueError('Invalid alternate formation')
                formation = Formation(record['chapter'], min(stages), max(stages), stages,
                                      cells, forms, record.get('level'), record['source_id'],
                                      record['url'], record.get('notes', ''))
                for stage in stages:
                    key = (formation.chapter, stage)
                    if key in destination:
                        raise ValueError('Duplicate alternate formation stage')
                    destination[key] = formation

    def get(self, chapter, stage):
        """Return the selected source for this exact stage, or None for a gap."""
        return self._stages.get((chapter, stage))

    def get_alternative(self, chapter, stage):
        """Return a separately sourced second attempt for this exact stage."""
        return self._alternatives.get((chapter, stage))

    def get_third(self, chapter, stage):
        """Return the locally recorded third attempt for this exact stage."""
        return self._third_formations.get((chapter, stage))

    def family_for(self, form):
        """Treat every evolution and Glitter artwork as the same Tatari family."""
        return self._forms[form.split(':', 1)[0]]

    def form_details(self, form):
        """Return catalog metadata for an exact form, including :glitter variants."""
        metadata = self._form_metadata.get(form)
        return dict(metadata) if metadata is not None else None

    def family_details(self, family):
        metadata = self.families.get(family)
        if metadata is None:
            return None
        return {
            'family': family, 'name': metadata['name'],
            'forms': [self.form_details(form) for form in metadata['forms']],
            'glitter_forms': [dict(form) for form in self._form_metadata.values()
                              if form['family'] == family and form['glitter']],
        }

    def formation_details(self, chapter, stage, observed_forms=None,
                          verified_placements=None, applied_stage=None, formation=None):
        """Compare a guide board with observed forms, keeping unseen units unknown.

        A lower observed tier describes a catalog difference, not a predicted
        loss. Placement records are supplied evidence; their currentness is the
        caller's responsibility and is separate from the guide's source board.
        """
        formation = formation if formation is not None else self.get(chapter, stage)
        observed_forms = observed_forms or {}
        verified_placements = verified_placements or {}
        grid = [[None for _ in range(5)] for _ in range(5)]
        comparison = dict(known=0, unknown=0, lower_tier=0, higher_tier=0, same_tier=0)
        if formation is not None:
            for row, column, form in formation.forms:
                guide = self.form_details(form)
                family = guide['family']
                placement = verified_placements.get(family)
                actual_cell = None
                if isinstance(placement, dict):
                    actual_row, actual_column = placement.get('row'), placement.get('column')
                    if (all(isinstance(value, int) and not isinstance(value, bool)
                            for value in (actual_row, actual_column))
                            and 0 <= actual_row < 5 and 0 <= actual_column < 5):
                        actual_cell = [actual_row, actual_column]
                actual = self.form_details(observed_forms.get(family))
                if actual is None and isinstance(placement, dict):
                    actual = self.form_details(placement.get('form'))
                if actual is not None and actual['family'] != family:
                    actual = None
                tier_relation = 'unknown'
                if actual is None:
                    comparison['unknown'] += 1
                else:
                    comparison['known'] += 1
                    if actual['tier'] < guide['tier']:
                        tier_relation = 'lower'
                    elif actual['tier'] > guide['tier']:
                        tier_relation = 'higher'
                    else:
                        tier_relation = 'same'
                    comparison[tier_relation + '_tier'] += 1
                grid[row][column] = {
                    'row': row, 'column': column, 'family': family,
                    'guide_form': guide['form'], 'guide_name': guide['name'],
                    'guide_tier': guide['tier'], 'guide_glitter': guide['glitter'],
                    'guide_icon_path': guide['icon_path'],
                    'owned_form': actual['form'] if actual is not None else None,
                    'owned_name': actual['name'] if actual is not None else None,
                    'owned_tier': actual['tier'] if actual is not None else None,
                    'owned_glitter': actual['glitter'] if actual is not None else None,
                    'owned_icon_path': actual['icon_path'] if actual is not None else None,
                    'tier_relation': tier_relation,
                    'verified': actual_cell == [row, column] if placement is not None else None,
                    'actual_cell': actual_cell,
                }
        return {
            'stage': [chapter, stage], 'available': formation is not None,
            'source_url': formation.url if formation is not None else None,
            'source_id': formation.source_id if formation is not None else None,
            'level': formation.level if formation is not None else None,
            'notes': formation.notes if formation is not None else '',
            'needs_review': formation.needs_review if formation is not None else False,
            'grid': grid, 'comparison': comparison,
            'applied_stage': list(applied_stage) if applied_stage is not None else None,
            'alternatives': [],
        }

    def chapter_coverage(self, chapter, stage=1):
        """Describe exact guide gaps and the next gap at or after this stage.

        Ranges are inclusive. The next range starts at the requested stage when
        that stage is already inside a gap. This forecasts missing guide data;
        it does not predict when a battle will fail or require a new formation.
        """
        if (isinstance(chapter, bool) or not isinstance(chapter, int)
                or chapter < 1):
            raise ValueError('Chapter must be a positive integer')
        if (isinstance(stage, bool) or not isinstance(stage, int)
                or not 1 <= stage <= STAGES_PER_CHAPTER):
            raise ValueError('Stage must be an integer from 1 to 80')
        missing = [number for number in range(1, STAGES_PER_CHAPTER + 1)
                   if (chapter, number) not in self._stages]
        ranges = []
        for number in missing:
            if not ranges or number != ranges[-1][1] + 1:
                ranges.append([number, number])
            else:
                ranges[-1][1] = number
        next_range = next(([max(start, stage), end] for start, end in ranges
                           if end >= stage), None)
        return {
            'chapter': chapter, 'stage': stage, 'total_stages': STAGES_PER_CHAPTER,
            'available_count': STAGES_PER_CHAPTER - len(missing),
            'missing_count': len(missing), 'missing_ranges': ranges,
            'next_missing_stage': next_range[0] if next_range is not None else None,
            'next_missing_range': next_range,
        }

    def coverage_summary(self):
        """Include every supported chapter, even chapters with no guide boards."""
        return [self.chapter_coverage(chapter) for chapter in range(1, CHAPTER_COUNT + 1)]

    @property
    def stage_count(self):
        return len(self._stages)

    @property
    def chapters(self):
        return tuple(sorted({chapter for chapter, _ in self._stages}))
