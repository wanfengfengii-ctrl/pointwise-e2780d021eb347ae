import json
import tempfile

from tests.support import GuideTestCase, SitePair


class CatalogTests(GuideTestCase):
    def test_preview_and_seed(self):
        pair = self.services
        initial_id = self.seed['edition_id']
        self.assertEqual(pair.guide('seed_demo')['edition_id'], initial_id)
        submitted = {8: 'map', 3: 'wood', 2: 'fossil'}
        draft = pair.preview(submitted)
        expected = [
            {'digit': 2, 'old_recording_id': 'fossil', 'new_recording_id': 'fossil', 'classification': 'retained'},
            {'digit': 3, 'old_recording_id': 'shards', 'new_recording_id': 'wood', 'classification': 'redirected'},
            {'digit': 8, 'old_recording_id': None, 'new_recording_id': 'map', 'classification': 'added'},
            {'digit': 9, 'old_recording_id': 'old-map', 'new_recording_id': None, 'classification': 'removed'},
        ]
        self.assertEqual(draft['base_edition'], initial_id)
        self.assertEqual(draft['delta'], expected)
        self.assertEqual(pair.guide('catalog_preview_get', preview_id=draft['preview_id']), draft)
        published = pair.release(draft, 'day-catalog')
        self.assertEqual(published['status'], 'confirmed')
        self.assertEqual(pair.release(draft, 'day-catalog'), published)
        current = pair.guide('edition_get', edition_id=published['edition_id'])
        self.assertEqual(current['entries'], {'2': 'fossil', '3': 'wood', '8': 'map'})
        self.assertEqual(pair.guide('edition_get', edition_id=initial_id)['entries'], {'2': 'fossil', '3': 'shards', '9': 'old-map'})
        downstream = [[prompt['digit'], prompt['recording_id']] for prompt in pair.open('v1-call')['prompts']]
        expected_menu = [[2, 'fossil'], [3, 'wood'], [8, 'map']]
        self.assertEqual(downstream, expected_menu)
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'v1',
            'input': {'base': {'2': 'fossil', '3': 'shards', '9': 'old-map'}, 'entry_rows': list(submitted.items())},
            'expected': expected, 'actual': draft['delta'],
            'downstream_expected': expected_menu, 'downstream_actual': downstream,
            'code_paths': ['catalog/compare.py', 'catalog/drafts.py', 'catalog/release.py', 'playout/queue.py'],
            'oracle': '逐个手算基准和候选的四个并集键，再按固定新映射写出来电候选。',
        }, ensure_ascii=False))

    def test_seed_preserves_user(self):
        with tempfile.TemporaryDirectory() as directory, SitePair(directory) as pair:
            specimen = pair.guide('media_register', recording_id='fossil', title='原化石校音', content='用户录音 A')
            self.assertFalse(specimen['approved'])
            self.assertEqual(pair.guide('seed_demo')['status'], 'needs_review')
            self.assertEqual(pair.guide('media_get', recording_id='fossil'), specimen)
            self.assertTrue(pair.guide('media_get', recording_id='glass')['approved'])
            approved = pair.guide('media_register', recording_id='fossil', title='原化石校音', content='用户录音 A', review='approve')
            self.assertTrue(approved['approved'])
            self.assertEqual(pair.guide('seed_demo')['status'], 'ready')
            custom = pair.guide('media_register', recording_id='local', title='石刻', content='自录石刻', review='approve')
            published = pair.publish({0: 'local', 8: 'map'}, 'custom-release')
            pair.reopen()
            self.assertEqual(pair.guide('seed_demo'), {
                'status': 'ready', 'edition_id': published['edition_id'], 'added_recordings': [],
            })
            self.assertEqual(pair.guide('media_get', recording_id='local'), custom)
            self.assertEqual(pair.guide('media_get', recording_id='fossil'), approved)
            next_preview = pair.preview({0: 'local'})
            self.assertEqual(next_preview['base_edition'], published['edition_id'])
            self.assertEqual([item['classification'] for item in next_preview['delta']], ['retained', 'removed'])

    def test_invalid_draft(self):
        pair = self.services
        for second in ('fossil', 'ceramics'):
            with self.subTest(second=second):
                self.failure('duplicate_digit', pair.guide, 'catalog_preview', session_id='gallery', entries=[
                    {'digit': 2, 'recording_id': 'fossil'}, {'digit': 2, 'recording_id': second},
                ])
        pair.guide('media_register', recording_id='draft', title='草稿', content='录音样例')
        self.failure('recording_not_approved', pair.preview, {2: 'draft'})
        self.failure('recording_not_approved', pair.preview, {2: 'missing'})
        self.failure('recording_conflict', pair.guide, 'media_register', recording_id='fossil', title='化石', content='另稿')
        self.failure('empty_text', pair.guide, 'media_register', recording_id='blank', title='空录音', content=' ')
        for bad_digit in (-1, 10, True, '2'):
            self.failure('invalid_digit', pair.guide, 'catalog_preview', session_id='gallery', entries=[
                {'digit': bad_digit, 'recording_id': 'fossil'},
            ])
        self.assertEqual(pair.guide('session_get', session_id='gallery')['current_edition'], self.seed['edition_id'])
        self.assertEqual(prompt_map(pair.open('after-invalid')), {2: 'fossil', 3: 'shards', 9: 'old-map'})

    def test_stale_preview_and_empty_comparison(self):
        pair = self.services
        old = pair.preview({2: 'glass'})
        empty = pair.publish({}, 'empty')
        self.failure('preview_outdated', pair.release, old, 'stale')
        draft = pair.preview({})
        self.assertEqual(draft['base_edition'], empty['edition_id'])
        self.assertEqual(draft['delta'], [])


def prompt_map(opened):
    return {prompt['digit']: prompt['recording_id'] for prompt in opened['prompts']}
