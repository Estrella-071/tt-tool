# SPDX-License-Identifier: GPL-3.0-only
"""Regression checks for exact guide coverage and evolution-family mapping."""
import unittest
from pathlib import Path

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

    def test_taptap_alternatives_cover_chapter_35_with_exact_source_ranges(self):
        boards = [self.guide.get_alternative(35, stage) for stage in range(1, 81)]
        self.assertTrue(all(board is not None and len(board.cells) == 15 for board in boards))
        self.assertIs(boards[40], boards[43])
        self.assertIsNot(boards[43], boards[44])
        self.assertIn((1, 0, 'pyropup'), boards[43].cells)
        self.assertIn((1, 2, 'dolphie'), boards[43].cells)
        self.assertIn((4, 1, 'zapuni'), boards[43].cells)
        self.assertEqual(boards[43].url, 'https://www.taptap.cn/moment/864173810570495864')
        self.assertIsNone(self.guide.get_alternative(34, 80))
        self.assertIsNone(self.guide.get_alternative(36, 1))
        self.assertNotEqual(set(boards[43].cells), set(self.guide.get(35, 44).cells))

    def test_user_successful_35_60_third_formation_is_stage_specific(self):
        third = self.guide.get_third(35, 60)
        self.assertEqual(len(third.cells), 15)
        self.assertIn((2, 0, 'voltfawn'), third.cells)
        self.assertIn((0, 0, 'serrabloom'), third.forms)
        self.assertNotIn('buddi', third.families)
        self.assertIsNone(self.guide.get_third(35, 61))

    def test_missing_stages_are_not_inferred(self):
        for chapter, stage in ((1, 1), (4, 1), (76, 5), (77, 1)):
            self.assertIsNone(self.guide.get(chapter, stage))
        self.assertEqual(self.guide.stage_count, 5576)
        self.assertEqual(self.guide.stage_count, self.guide.metadata['stage_count'])

    def test_complete_chapter_has_no_missing_guide_forecast(self):
        coverage = self.guide.chapter_coverage(26, 61)
        self.assertEqual((coverage['chapter'], coverage['stage']), (26, 61))
        self.assertEqual(coverage['available_count'], 80)
        self.assertEqual(coverage['missing_count'], 0)
        self.assertEqual(coverage['missing_ranges'], [])
        self.assertIsNone(coverage['next_missing_stage'])
        self.assertIsNone(coverage['next_missing_range'])

    def test_partial_chapter_preserves_gaps_and_clips_next_range(self):
        coverage = self.guide.chapter_coverage(76, 28)
        self.assertEqual(coverage['available_count'], 29)
        self.assertEqual(coverage['missing_count'], 51)
        self.assertEqual(coverage['missing_ranges'], [[5, 29], [40, 49], [60, 60], [66, 80]])
        self.assertEqual(coverage['next_missing_stage'], 28)
        self.assertEqual(coverage['next_missing_range'], [28, 29])
        self.assertEqual(self.guide.chapter_coverage(76, 30)['next_missing_stage'], 40)

    def test_missing_stages_before_current_do_not_create_a_future_gap(self):
        coverage = self.guide.chapter_coverage(4, 80)
        self.assertEqual(coverage['missing_ranges'], [[1, 79]])
        self.assertEqual(coverage['available_count'], 1)
        self.assertIsNone(coverage['next_missing_stage'])
        self.assertIsNone(coverage['next_missing_range'])

    def test_unrepresented_chapter_is_entirely_missing(self):
        coverage = self.guide.chapter_coverage(77, 12)
        self.assertEqual(coverage['available_count'], 0)
        self.assertEqual(coverage['missing_ranges'], [[1, 80]])
        self.assertEqual(coverage['next_missing_stage'], 12)
        self.assertEqual(coverage['next_missing_range'], [12, 80])
        future = self.guide.chapter_coverage(80, 1)
        self.assertEqual(future['available_count'], 0)
        self.assertEqual(future['missing_ranges'], [[1, 80]])

    def test_coverage_summary_accounts_for_all_chapters_and_stages(self):
        coverage = self.guide.coverage_summary()
        self.assertEqual([item['chapter'] for item in coverage], list(range(1, 80)))
        self.assertEqual(sum(item['available_count'] for item in coverage), self.guide.stage_count)
        self.assertEqual(sum(item['missing_count'] for item in coverage), 744)
        self.assertEqual(sum(item['total_stages'] for item in coverage), 79 * 80)
        self.assertEqual(sum(item['available_count'] == 80 for item in coverage), 66)

    def test_coverage_rejects_invalid_chapter_or_stage_values(self):
        for chapter, stage in ((0, 1), (-1, 1), (True, 1), (1.5, 1), (1, 0),
                               (1, 81), (1, False), (1, 2.5)):
            with self.subTest(chapter=chapter, stage=stage), self.assertRaises(ValueError):
                self.guide.chapter_coverage(chapter, stage)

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
            for _, _, form in formation.forms:
                self.assertIsNotNone(self.guide.form_details(form))

    def test_exact_guide_forms_compare_with_observed_tiers(self):
        details = self.guide.formation_details(27, 5, observed_forms={
            'zappur': 'zappur', 'manteeny': 'serrabloom', 'frugling': 'frugantuan'})
        self.assertEqual(details['stage'], [27, 5])
        self.assertEqual(details['source_id'], self.guide.get(27, 5).source_id)
        self.assertEqual(details['comparison'], dict(
            known=3, unknown=12, lower_tier=1, higher_tier=1, same_tier=1))
        cells = {cell['family']: cell for row in details['grid'] for cell in row if cell}
        self.assertEqual((cells['zappur']['guide_form'], cells['zappur']['guide_tier']),
                         ('blitzmane', 3))
        self.assertEqual(cells['zappur']['tier_relation'], 'lower')
        self.assertEqual(cells['frugling']['tier_relation'], 'higher')
        self.assertEqual(cells['manteeny']['tier_relation'], 'same')
        self.assertTrue(Path(cells['zappur']['guide_icon_path']).is_file())

    def test_unobserved_forms_remain_unknown_and_empty_guide_cells_stay_empty(self):
        details = self.guide.formation_details(27, 5)
        self.assertEqual(details['comparison']['unknown'], 15)
        self.assertEqual(sum(cell is None for row in details['grid'] for cell in row), 10)
        self.assertTrue(all(cell['owned_form'] is None and cell['owned_tier'] is None
                            and cell['tier_relation'] == 'unknown' and cell['verified'] is None
                            for row in details['grid'] for cell in row if cell))
        self.assertNotIn('missing', details['comparison'])

    def test_glitter_and_normal_variants_preserve_exact_art_but_share_tier(self):
        details = self.guide.formation_details(13, 10, observed_forms={'voltfawn': 'sparkdoe'})
        cell = next(cell for row in details['grid'] for cell in row
                    if cell and cell['family'] == 'voltfawn')
        self.assertEqual(cell['guide_form'], 'sparkdoe:glitter')
        self.assertTrue(cell['guide_glitter'])
        self.assertFalse(cell['owned_glitter'])
        self.assertEqual(cell['tier_relation'], 'same')
        glitter = self.guide.form_details('tideon:glitter')
        normal = self.guide.form_details('tideon')
        self.assertEqual((glitter['family'], glitter['tier']), (normal['family'], normal['tier']))
        self.assertNotEqual(glitter['icon_path'], normal['icon_path'])

    def test_verified_positions_and_applied_stage_are_supplied_evidence(self):
        details = self.guide.formation_details(
            27, 5, verified_placements={'zappur': {'row': 3, 'column': 0, 'form': 'blitzmane'},
                                       'frostnip': {'row': 0, 'column': 0, 'form': 'frostnip'}},
            applied_stage=(27, 1))
        cells = {cell['family']: cell for row in details['grid'] for cell in row if cell}
        self.assertEqual(details['applied_stage'], [27, 1])
        self.assertTrue(cells['zappur']['verified'])
        self.assertFalse(cells['frostnip']['verified'])
        self.assertEqual(cells['frostnip']['actual_cell'], [0, 0])
        self.assertEqual(cells['zappur']['owned_form'], 'blitzmane')

    def test_mismatched_family_observations_do_not_replace_required_units(self):
        details = self.guide.formation_details(27, 5, observed_forms={'zappur': 'tideon'})
        cell = next(cell for row in details['grid'] for cell in row
                    if cell and cell['family'] == 'zappur')
        self.assertIsNone(cell['owned_form'])
        self.assertEqual(cell['tier_relation'], 'unknown')
        missing = self.guide.formation_details(77, 1)
        self.assertFalse(missing['available'])
        self.assertTrue(all(cell is None for row in missing['grid'] for cell in row))

    def test_family_metadata_includes_all_available_tiers(self):
        family = self.guide.family_details('droppit')
        self.assertEqual({form['tier'] for form in family['forms']}, {1, 2, 3, 4})
        self.assertTrue(family['glitter_forms'])
        self.assertIsNone(self.guide.form_details('not-a-form'))
        self.assertIsNone(self.guide.family_details('not-a-family'))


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
