# SPDX-License-Identifier: GPL-3.0-only
"""Regression checks for exact guide coverage and evolution-family mapping."""
import unittest

from fisher.formations_data import FormationGuide
from tools.import_formations import compile_guide


class FormationGuideTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.guide = FormationGuide()

    def test_selected_post_update_board_for_attached_stage(self):
        formation = self.guide.get(26, 45)
        self.assertEqual(formation.source_id, '1563680580162551990')
        self.assertEqual(formation.level, 510)
        self.assertEqual(len(formation.cells), 15)
        self.assertIn((1, 0, 'cribbler'), formation.cells)
        self.assertIn((1, 1, 'punchimp'), formation.cells)
        self.assertIn((4, 2, 'buddi'), formation.cells)
        self.assertIs(self.guide.get(26, 49), formation)
        self.assertIsNot(self.guide.get(26, 50), formation)

    def test_missing_stages_are_not_inferred(self):
        for chapter, stage in ((1, 1), (4, 1), (76, 5), (77, 1)):
            self.assertIsNone(self.guide.get(chapter, stage))
        self.assertEqual(self.guide.stage_count, 5576)
        self.assertEqual(self.guide.stage_count, self.guide.metadata['stage_count'])

    def test_all_existing_evolutions_map_to_one_family(self):
        for form in ('droppit', 'bubbit', 'tideon', 'haplysia', 'tideon:glitter'):
            self.assertEqual(self.guide.family_for(form), 'droppit')
        for family in self.guide.families.values():
            for form in family['forms']:
                self.assertEqual(self.guide.family_for(form), family['family'])
        self.assertEqual(len(self.guide.families), 66)

    def test_artwork_paths_exist_and_retain_glitter_family(self):
        self.assertEqual(sum(not entry['glitter'] for entry in self.guide.catalog), 242)
        self.assertTrue(any(entry['glitter'] for entry in self.guide.catalog))
        for entry in self.guide.catalog:
            with self.subTest(form=entry['form'], glitter=entry['glitter']):
                self.assertTrue(entry['path'].is_file())
                self.assertEqual(self.guide.family_for(entry['form']), entry['family'])

    def test_every_selected_board_has_unique_family_and_cells(self):
        for formation in self.guide.formations:
            self.assertEqual(len(set(formation.families)), len(formation.cells))
            self.assertLessEqual(len(formation.cells), 15)
            self.assertTrue(formation.url.startswith('https://discord.com/channels/'))


class FormationImportTests(unittest.TestCase):
    def setUp(self):
        self.catalog = {'source_url': 'https://example.com/catalog', 'source_version': '1',
                        'families': [{'family_id': 'unit', 'family_name': 'Unit',
                                      'forms': {'T1': 'unit', 'T2': 'unit2'}}],
                        'forms': [{'form_id': 'unit', 'family_id': 'unit'}]}
        self.source = {'id': 'post', 'posted_at': '2026-11-01T00:00:00Z',
                       'source_message_url': 'https://discord.com/channels/1/2/3'}
        self.record = {'source_message_id': 'post', 'stage_start': 1, 'stage_end': 5,
                       'caption_stage_numbers': [1, 3, 5], 'website_stage_numbers': [1, 5],
                       'board': [['unit', None, None, None, None]] + [[None] * 5 for _ in range(4)],
                       'deployed_count': 1, 'tatari_level': 5}

    def compile(self, chapter=26, sources=None):
        return compile_guide({chapter: [self.record]}, sources or {'post': self.source},
                             self.catalog, '0' * 40, [])

    def test_preserves_selected_nonconsecutive_subset(self):
        result = self.compile()
        self.assertEqual(result['formations'][0]['stages'], [1, 5])
        self.assertEqual(result['source']['stage_count'], 2)

    def test_rejects_upstream_artwork_paths_outside_output_folder(self):
        for relative in ('../../unit.png', '/unit.png', 'C:/unit.png',
                         'C:unit.png', '..\\unit.png', 'glitter\\unit.png'):
            with self.subTest(path=relative), self.assertRaises(ValueError):
                compile_guide({}, {}, self.catalog, '0' * 40,
                              [{'path': '2026-10-05/reference-sprites/' + relative,
                                'sha': '0' * 40}])

    def test_archived_boards_and_ineligible_supporting_posts_are_excluded(self):
        self.record['selected_for_website'] = False
        self.assertEqual(self.compile()['formations'], [])
        self.record['selected_for_website'] = True
        self.record['supporting_message_ids'] = ['old']
        sources = {'post': self.source, 'old': {**self.source, 'posted_at': '2026-09-01T00:00:00Z'}}
        self.assertEqual(self.compile(sources=sources)['formations'], [])

    def test_chapter_six_exception_and_ambiguous_date(self):
        self.source['posted_at'] = '2026-01-01T00:00:00Z'
        self.assertEqual(len(self.compile(6)['formations']), 1)
        self.assertEqual(self.compile(7)['formations'], [])
        self.source['posted_at'] = '2026-11-01T00:00:00'
        self.assertEqual(self.compile(6)['formations'], [])


if __name__ == '__main__':
    unittest.main()
