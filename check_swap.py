"""Live end-to-end check for the in-call two-digit swap.

Starts both HTTP services against fresh databases, drives the documented swap
flow over the real endpoints, and exits non-zero on any mismatch.
"""
import json
import sys
import tempfile

from guide_support import Unavailable
from tests.support import SitePair, prompt_for


def _check(condition, label, actual=None):
    if not condition:
        raise SystemExit(f'FAIL {label}: {actual!r}')


def run(pair):
    _check(pair.guide('seed_demo')['status'] == 'ready', 'seed')
    call = pair.open('verify-swap-call')
    receipts = {key: pair.play(prompt_for(call, key)) for key in (2, 3, 9)}
    before = pair.select(call, 2, 'verify-before-2')

    ready = pair.guide('swap_open', call_id=call['call_id'], digits=[2, 3], request_id='verify-open')
    _check(ready['status'] == 'ready' and sorted(ready['digits']) == [2, 3], 'swap_open', ready)
    swap_id = ready['swap_id']

    first = pair.site('swap_play', swap_id=swap_id, digit=2, request_id='verify-s2')
    _check(first['recording_id'] == 'shards', 'first sentence recording', first)
    _check(first['old_play_seq'] == receipts[2]['seq'], 'first old_play_seq', first)
    half = pair.guide('swap_get', swap_id=swap_id)
    _check(half['status'] == 'ready' and half['effective'] is None, 'half status', half)
    _check(half['policy'] == 'keep_old', 'half policy', half)
    _check(pair.select(call, 2, 'verify-half-2')['recording']['recording_id'] == 'fossil', 'half keeps old 2')
    _check(pair.select(call, 3, 'verify-half-3')['recording']['recording_id'] == 'shards', 'half keeps old 3')

    # Lose the reply to the second sentence; it must still take effect.
    pair.drop_once('after', 'swap_play', 'verify-s3')
    try:
        pair.site('swap_play', swap_id=swap_id, digit=3, request_id='verify-s3')
    except Unavailable:
        pass
    else:
        raise SystemExit('FAIL second sentence reply was not dropped')
    full = pair.guide('swap_get', swap_id=swap_id)
    _check(full['status'] == 'effective' and full['effective'] is True, 'effective after loss', full)
    _check([play['seq'] for play in full['plays']] == [first['seq'], full['plays'][1]['seq']], 'play order', full)

    swapped_two = pair.select(call, 2, 'verify-after-2')
    swapped_three = pair.select(call, 3, 'verify-after-3')
    _check(swapped_two['recording']['recording_id'] == 'shards', 'swapped 2', swapped_two)
    _check(swapped_three['recording']['recording_id'] == 'fossil', 'swapped 3', swapped_three)
    _check(pair.select(call, 2, 'verify-before-2') == before, 'old request replay')
    _check(swapped_two['source']['play_seq'] == first['seq'], 'swapped 2 source', swapped_two)

    pair.guide('call_close', call_id=call['call_id'], request_id='verify-close')
    shift = pair.guide('review_get', call_id=call['call_id'])
    _check(shift['swap']['status'] == 'effective', 'handoff swap status', shift['swap'])
    _check(shift['differences'] == [], 'handoff differences', shift['differences'])
    _check([play['request_id'] for play in shift['swap']['plays']] == ['verify-s2', 'verify-s3'], 'handoff swap plays', shift['swap'])
    _check(pair.guide('review_get', shift_id=shift['shift_id']) == shift, 'handoff readback')
    return {
        'half_choices': ['fossil', 'shards'],
        'swapped_choices': [swapped_two['recording']['recording_id'], swapped_three['recording']['recording_id']],
        'play_seqs': [play['seq'] for play in full['plays']],
    }


def main():
    with tempfile.TemporaryDirectory() as directory, SitePair(directory) as pair:
        report = run(pair)
    print(json.dumps({'status': 'ok', **report}, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
