# SPDX-License-Identifier: GPL-3.0-only
"""Offline, source-qualified main-stage formations and Tatari family catalog."""
from dataclasses import dataclass
import json
from pathlib import Path


ASSET_DIRECTORY = Path(__file__).resolve().parent.parent / 'assets' / 'formations'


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

    def get(self, chapter, stage):
        """Return the selected source for this exact stage, or None for a gap."""
        return self._stages.get((chapter, stage))

    def family_for(self, form):
        """Treat every evolution and Glitter artwork as the same Tatari family."""
        return self._forms[form.split(':', 1)[0]]

    @property
    def stage_count(self):
        return len(self._stages)

    @property
    def chapters(self):
        return tuple(sorted({chapter for chapter, _ in self._stages}))
