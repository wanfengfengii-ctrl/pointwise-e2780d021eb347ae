from guide_support import GuideError, Unavailable
from tests.support import GuideTestCase, prompt_for


def open_played(pair, request_id, keys=(2, 3, 9)):
    call = pair.open(request_id)
    receipts = {}
    for key in keys:
        receipts[key] = pair.play(prompt_for(call, key), f'{request_id}-play-{key}')
    return call, receipts


class SwapTests(GuideTestCase):
    def test_full_swap_and_readback(self):
        pair = self.services
        call, receipts = open_played(pair, 'swap-call')
        before_two = pair.select(call, 2, 'before-2')
        ready = pair.guide('swap_open', call_id=call['call_id'], digits=[2, 3], request_id='swap-open')
        self.assertEqual(ready['status'], 'ready')
        self.assertEqual(sorted(ready['digits']), [2, 3])
        swap_id = ready['swap_id']

        one = pair.site('swap_play', swap_id=swap_id, digit=2, request_id='sentence-2')
        self.assertEqual(one['status'], 'played')
        self.assertEqual(one['recording_id'], 'shards')
        self.assertEqual(one['text'], '按 2 听瓷片')
        self.assertEqual(one['old_play_seq'], receipts[2]['seq'])
        self.assertEqual(one['seq'], receipts[9]['seq'] + 1)

        half = pair.guide('swap_get', swap_id=swap_id)
        self.assertEqual((half['status'], half['effective'], half['policy']), ('ready', None, 'keep_old'))
        self.assertEqual(len(half['plays']), 1)

        # Half a swap: both keys still select their original explanations.
        self.assertEqual(pair.select(call, 2, 'half-two')['recording']['recording_id'], 'fossil')
        self.assertEqual(pair.select(call, 3, 'half-three')['recording']['recording_id'], 'shards')
        self.assertEqual(pair.select(call, 9, 'half-nine')['recording']['recording_id'], 'old-map')

        two = pair.site('swap_play', swap_id=swap_id, digit=3, request_id='sentence-3')
        self.assertEqual(two['text'], '按 3 听化石')
        full = pair.guide('swap_get', swap_id=swap_id)
        self.assertEqual((full['status'], full['effective']), ('effective', True))
        self.assertEqual([play['seq'] for play in full['plays']], [one['seq'], two['seq']])

        after_two = pair.select(call, 2, 'after-two')
        after_three = pair.select(call, 3, 'after-three')
        self.assertEqual(after_two['recording']['recording_id'], 'shards')
        self.assertEqual(after_two['source']['play_seq'], one['seq'])
        self.assertEqual(after_three['recording']['recording_id'], 'fossil')
        self.assertEqual(after_three['source']['play_seq'], two['seq'])
        # Successes stay replayable under their original request ids.
        self.assertEqual(pair.select(call, 2, 'before-2'), before_two)
        self.assertEqual(pair.select(call, 2, 'after-two'), after_two)

        # Repeat attempts for an already-spoken sentence return 409.
        self.failure('swap_sentence_already_played', pair.site, 'swap_play',
                     swap_id=swap_id, digit=2, request_id='sentence-2-again')

        pair.guide('call_close', call_id=call['call_id'], request_id='swap-close')
        shift = pair.guide('review_get', call_id=call['call_id'])
        self.assertEqual([play['seq'] for play in shift['plays']],
                         [receipts[2]['seq'], receipts[3]['seq'], receipts[9]['seq'], one['seq'], two['seq']])
        self.assertEqual(shift['swap']['status'], 'effective')
        self.assertEqual(shift['swap']['effective'], True)
        self.assertEqual([play['request_id'] for play in shift['swap']['plays']],
                         ['sentence-2', 'sentence-3'])
        self.assertEqual(shift['differences'], [])
        self.assertEqual(pair.guide('review_get', shift_id=shift['shift_id']), shift)

    def test_lost_second_reply_is_effective(self):
        pair = self.services
        call, _ = open_played(pair, 'lost-second')
        ready = pair.guide('swap_open', call_id=call['call_id'], digits=[3, 2], request_id='lost-open')
        swap_id = ready['swap_id']
        pair.site('swap_play', swap_id=swap_id, digit=2, request_id='lost-s2')
        pair.drop_once('after', 'swap_play', 'lost-s3')
        with self.assertRaises(Unavailable):
            pair.site('swap_play', swap_id=swap_id, digit=3, request_id='lost-s3')
        pair.reopen()
        # The guide re-reads the site's play history; the swap took effect even
        # though the site's reply to the second sentence was lost.
        self.assertEqual(pair.guide('swap_get', swap_id=swap_id)['status'], 'effective')
        self.assertEqual(pair.select(call, 2, 'post-two')['recording']['recording_id'], 'shards')
        self.assertEqual(pair.select(call, 3, 'post-three')['recording']['recording_id'], 'fossil')
        replayed = pair.site('swap_play', swap_id=swap_id, digit=3, request_id='lost-s3')
        self.assertEqual(replayed['status'], 'played')

    def test_abort_on_close_without_full_play(self):
        pair = self.services
        call, _ = open_played(pair, 'abort-call')
        ready = pair.guide('swap_open', call_id=call['call_id'], digits=[2, 3], request_id='abort-open')
        swap_id = ready['swap_id']
        pair.site('swap_play', swap_id=swap_id, digit=2, request_id='abort-s2')
        closed = pair.guide('call_close', call_id=call['call_id'], request_id='abort-close')
        self.assertEqual(closed['status'], 'closed')
        aborted = pair.guide('swap_get', swap_id=swap_id)
        self.assertEqual((aborted['status'], aborted['effective']), ('aborted', False))
        self.failure('turn_already_stopped', pair.site, 'swap_play',
                     swap_id=swap_id, digit=3, request_id='abort-late')
        shift = pair.guide('review_get', call_id=call['call_id'])
        self.assertEqual(shift['swap']['status'], 'aborted')
        self.assertEqual(shift['swap']['effective'], False)
    def test_validation_and_conflicts(self):
        pair = self.services
        call = pair.open('validation')
        pair.play(prompt_for(call, 2))
        pair.play(prompt_for(call, 3))
        self.failure('invalid_digits', pair.guide, 'swap_open', call_id=call['call_id'], digits=[2], request_id='bad1')
        self.failure('invalid_digits', pair.guide, 'swap_open', call_id=call['call_id'], digits='23', request_id='bad0')
        self.failure('duplicate_digit', pair.guide, 'swap_open', call_id=call['call_id'], digits=[2, 2], request_id='bad2')
        self.failure('invalid_digit', pair.guide, 'swap_open', call_id=call['call_id'], digits=[2, 10], request_id='bad3')
        self.failure('invalid_digit', pair.guide, 'swap_open', call_id=call['call_id'], digits=[2, True], request_id='bad4')
        self.failure('invalid_identifier', pair.guide, 'swap_open', call_id=call['call_id'], digits=[2, 3], request_id='')
        # A key with no audible prompt cannot be swapped.
        self.failure('swap_not_eligible', pair.guide, 'swap_open', call_id=call['call_id'], digits=[2, 5], request_id='unheard')
        ready = pair.guide('swap_open', call_id=call['call_id'], digits=[2, 3], request_id='valid')
        self.assertEqual(pair.guide('swap_open', call_id=call['call_id'], digits=[2, 3], request_id='valid'), ready)
        self.failure('request_conflict', pair.guide, 'swap_open',
                     call_id=call['call_id'], digits=[3, 2], request_id='valid')
        self.failure('swap_exists', pair.guide, 'swap_open',
                     call_id=call['call_id'], digits=[2, 3], request_id='another')
        self.failure('swap_not_found', pair.guide, 'swap_get', swap_id='missing')
        self.failure('invalid_digit', pair.site, 'swap_play', swap_id=ready['swap_id'], digit=2.5, request_id='x')
        self.failure('digit_not_swapped', pair.site, 'swap_play', swap_id=ready['swap_id'], digit=9, request_id='y')

    def test_swap_get_does_not_play(self):
        pair = self.services
        call, _ = open_played(pair, 'quiet')
        before = pair.plays(call)
        ready = pair.guide('swap_open', call_id=call['call_id'], digits=[2, 3], request_id='quiet-open')
        pair.site('swap_play', swap_id=ready['swap_id'], digit=2, request_id='quiet-s2')
        pair.guide('swap_get', swap_id=ready['swap_id'])
        # Only the explicit sentence play is audible; the query is silent.
        self.assertEqual(len(pair.plays(call)), len(before) + 1)

    def test_swap_does_not_touch_other_calls(self):
        pair = self.services
        call, _ = open_played(pair, 'swap-one')
        ready = pair.guide('swap_open', call_id=call['call_id'], digits=[2, 3], request_id='one-open')
        pair.site('swap_play', swap_id=ready['swap_id'], digit=2, request_id='one-s2')
        pair.site('swap_play', swap_id=ready['swap_id'], digit=3, request_id='one-s3')
        other = pair.open('plain-other')
        # The other call has no spoken prompt yet, so its keys are unheard.
        self.assertEqual(pair.select(other, 2, 'other-two')['status'], 'unheard')

    def test_pending_open_and_resume(self):
        pair = self.services
        call, _ = open_played(pair, 'pending-open')
        pair.drop_once('before', 'swap_register', None)
        pending = pair.guide('swap_open', call_id=call['call_id'], digits=[2, 3], request_id='pending-swap')
        self.assertEqual(pending['status'], 'pending')
        self.assertEqual(sorted(pending['digits']), [2, 3])
        swap_id = pending['swap_id']
        self.assertEqual(pair.guide('swap_get', swap_id=swap_id)['status'], 'pending')
        pair.reopen()
        ready = pair.guide('swap_open', call_id=call['call_id'], digits=[2, 3], request_id='pending-swap')
        self.assertEqual(ready['status'], 'ready')
        self.assertEqual(ready['swap_id'], swap_id)
        self.assertEqual(pair.guide('swap_get', swap_id=swap_id)['status'], 'ready')

