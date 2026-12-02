from guide_support import Unavailable
from tests.support import GuideTestCase, prompt_for


class ChangeTests(GuideTestCase):
    def setUp(self):
        super().setUp()
        self.old = self.services.publish({2: 'fossil', 3: 'wood', 9: 'old-map'}, 'wood-catalog')

    def test_lost_reply(self):
        pair = self.services
        opened = pair.open('lost-play-call')
        old_two = prompt_for(opened, 2)
        pair.drop_once('after', 'prompt_play', 'old2')
        with self.assertRaises(Unavailable):
            pair.play(old_two, 'old2')
        draft = pair.preview({2: 'ceramics', 3: 'glass'})
        pair.drop_once('before', 'install_edition', 'switch')
        pending = pair.release(draft, 'switch')
        self.assertEqual(pending['status'], 'pending')
        self.assertIsNone(pair.site('install_get', request_id='switch'))
        self.assertEqual(pair.site('installed_get', session_id='gallery')['edition_id'], self.old['edition_id'])
        other = pair.preview({2: 'glass'})
        self.failure('release_in_progress', pair.release, other, 'parallel')
        self.failure('request_conflict', pair.release, other, 'switch')
        self.assertEqual(pair.select(opened, 2, 'before-install')['recording']['recording_id'], 'fossil')
        pair.drop_once('after', 'install_edition', 'switch')
        self.assertEqual(pair.release(draft, 'switch'), pending)
        self.assertEqual(pair.guide('release_get', request_id='switch'), pending)
        installed = pair.site('install_get', request_id='switch')
        self.assertEqual(installed['edition_id'], pending['edition_id'])
        self.assertEqual(installed['changed_digits'], [2, 3, 9])
        self.assertEqual(pair.guide('session_get', session_id='gallery')['current_edition'], self.old['edition_id'])
        self.assertEqual(pair.menu(opened)['status'], 'pending')
        heard = pair.select(opened, 2, 'after-install')
        self.assertEqual(heard['recording']['recording_id'], 'fossil')
        self.assertEqual(heard['source']['delivery_id'], 'old2')
        pair.reopen()
        result = pair.release(draft, 'switch')
        self.assertEqual(result['status'], 'confirmed')
        self.assertEqual(result['installation'], installed)
        self.assertEqual(pair.guide('session_get', session_id='gallery')['current_edition'], result['edition_id'])
        self.assertEqual(pair.release(draft, 'switch'), result)
        self.assertEqual(pair.guide('selection_get', request_id='after-install'), heard)
        old_receipt = pair.site('delivery_get', request_id='old2')
        self.assertEqual(old_receipt['seq'], heard['source']['play_seq'])
        self.assertEqual(pair.play(old_two, 'old2'), old_receipt)
        self.failure('request_conflict', pair.play, prompt_for(opened, 3), 'old2')
        self.assertEqual(pair.plays(opened), [old_receipt])

    def test_mixed_turn(self):
        pair = self.services
        opened = pair.open('mixed-call')
        old_two = prompt_for(opened, 2)
        old_three = prompt_for(opened, 3)
        pair.drop_once('after', 'prompt_play', 'mixed-old2')
        with self.assertRaises(Unavailable):
            pair.play(old_two, 'mixed-old2')
        self.assertEqual(pair.site('delivery_get', request_id='mixed-old2')['text'], '按 2 听化石')
        current = pair.publish({2: 'ceramics', 3: 'glass'}, 'change-two-keys')
        self.assertEqual(pair.play(old_three, 'mixed-old3')['status'], 'stale')
        new_three = pair.play(prompt_for(pair.menu(opened), 3), 'mixed-new3')
        self.assertEqual(new_three['text'], '按 3 听玻璃')
        following = pair.open('new-call')
        new_two = pair.play(prompt_for(following, 2), 'mixed-new2')
        for call, key, recording, delivery, edition in (
            (opened, 2, 'fossil', 'mixed-old2', self.old['edition_id']),
            (opened, 3, 'glass', 'mixed-new3', current['edition_id']),
            (following, 2, 'ceramics', 'mixed-new2', current['edition_id']),
        ):
            with self.subTest(delivery=delivery):
                choice = pair.select(call, key, 'select-' + delivery)
                self.assertEqual(choice['recording']['recording_id'], recording)
                self.assertEqual(choice['source']['delivery_id'], delivery)
                self.assertEqual(choice['source']['edition_id'], edition)
        self.assertEqual([event['request_id'] for event in pair.plays(opened)], ['mixed-old2', 'mixed-new3'])
        self.assertEqual(pair.plays(following), [new_two])

    def test_delayed_prompt(self):
        pair = self.services
        opened = pair.open('old-three-call')
        old_three = prompt_for(opened, 3)
        keep_nine = prompt_for(opened, 9)
        pair.publish({2: 'fossil', 3: 'glass', 9: 'old-map'}, 'only-three-changed')
        old_result = pair.play(old_three)
        self.assertEqual(old_result['status'], 'stale')
        self.assertEqual(pair.play(old_three), old_result)
        self.assertIsNone(pair.site('first_play', turn_id=opened['turn_id'], digit=3))
        self.assertEqual(pair.plays(opened), [])
        self.assertEqual(pair.play(keep_nine)['status'], 'played')
        played = pair.play(prompt_for(pair.menu(opened), 3))
        self.assertEqual(played['recording_id'], 'glass')
        self.assertEqual([event['request_id'] for event in pair.plays(opened)], [keep_nine['delivery_id'], played['request_id']])

    def test_old_two_before_first_play_and_after_restore(self):
        pair = self.services
        opened = pair.open('no-first-two')
        old_two = prompt_for(opened, 2)
        pair.publish({2: 'ceramics', 3: 'wood'}, 'replace-two')
        self.assertEqual(pair.play(old_two)['status'], 'stale')
        self.assertEqual(pair.select(opened, 2, 'before-new')['status'], 'unheard')
        new_two = pair.play(prompt_for(pair.menu(opened), 2))
        answer = pair.select(opened, 2, 'after-new')
        self.assertEqual(answer['recording']['recording_id'], 'ceramics')
        self.assertEqual(answer['source']['play_seq'], new_two['seq'])
        untouched = pair.open('restored-key-call')
        before_remove = prompt_for(untouched, 2)
        pair.publish({3: 'wood'}, 'remove-two')
        pair.publish({2: 'ceramics', 3: 'wood'}, 'restore-two')
        self.assertEqual(pair.play(before_remove)['status'], 'stale')
        self.assertEqual(pair.plays(untouched), [])
        self.assertEqual(pair.play(prompt_for(pair.menu(untouched), 2))['recording_id'], 'ceramics')
