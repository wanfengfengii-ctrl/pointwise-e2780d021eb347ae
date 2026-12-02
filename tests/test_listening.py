from tests.support import GuideTestCase, prompt_for


class ListeningTests(GuideTestCase):
    def test_regular_call(self):
        pair = self.services
        opened = pair.open('regular-call')
        self.assertEqual(opened, pair.open('regular-call'))
        self.failure('request_conflict', pair.guide, 'call_open', session_id='closed-gallery', request_id='regular-call')
        self.assertEqual([prompt['digit'] for prompt in opened['prompts']], [2, 3, 9])
        three = pair.play(prompt_for(opened, 3))
        candidate = prompt_for(opened, 2)
        two = pair.play(candidate)
        self.assertEqual(pair.play(candidate), two)
        self.assertEqual(pair.site('delivery_get', request_id=candidate['delivery_id']), two)
        self.assertEqual([p['seq'] for p in pair.plays(opened)], [three['seq'], two['seq']])
        repeated = pair.play(candidate, 'repeat-two')
        self.assertEqual(repeated['first_seq'], two['seq'])
        self.assertGreater(repeated['seq'], two['seq'])
        self.assertEqual(len(pair.plays(opened)), 3)
        self.failure('request_conflict', pair.play, prompt_for(opened, 9), candidate['delivery_id'])
        selected = pair.select(opened, 2, 'heard-two')
        self.assertEqual(selected['recording']['content'], '青石录音：古海螺化石')
        self.assertEqual(selected['source'], {
            'play_seq': two['seq'], 'prompt_id': candidate['prompt_id'],
            'delivery_id': two['request_id'], 'edition_id': two['edition_id'],
        })
        self.assertEqual(pair.select(opened, 2, 'heard-two'), selected)
        self.failure('request_conflict', pair.select, opened, 3, 'heard-two')
        self.assertEqual(pair.guide('call_selections', call_id=opened['call_id']), [selected])

    def test_key_before_prompt(self):
        pair = self.services
        opened = pair.open('not-yet-call')
        candidate = prompt_for(opened, 2)
        self.assertEqual(candidate['recording_id'], 'fossil')
        self.assertEqual(pair.plays(opened), [])
        answer = pair.select(opened, 2, 'early-key')
        self.assertEqual(answer['status'], 'unheard')
        self.assertEqual(pair.guide('selection_get', request_id='early-key'), answer)
        self.assertEqual(pair.guide('call_selections', call_id=opened['call_id']), [])
        heard = pair.play(candidate)
        self.assertEqual(pair.select(opened, 2, 'early-key'), answer)
        selected = pair.select(opened, 2, 'new-key')
        self.assertEqual(selected['source']['play_seq'], heard['seq'])
        self.assertEqual(pair.guide('call_selections', call_id=opened['call_id']), [selected])

    def test_empty_catalog_and_closed_session(self):
        pair = self.services
        self.failure('session_closed', pair.guide, 'call_open', session_id='closed-gallery', request_id='outside-hours')
        release = pair.publish({}, 'no-prompts')
        opened = pair.open('empty-menu')
        self.assertEqual(opened['status'], 'active')
        self.assertEqual(opened['edition_id'], release['edition_id'])
        self.assertEqual(opened['prompts'], [])
        self.assertEqual(pair.menu(opened)['prompts'], [])
        self.assertEqual(pair.select(opened, 0, 'empty-key')['status'], 'unheard')
