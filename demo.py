import json
import tempfile

from guide_support import Unavailable
from tests.support import SitePair, prompt_for


def main():
    with tempfile.TemporaryDirectory() as directory, SitePair(directory) as pair:
        assert pair.guide('seed_demo')['status'] == 'ready'
        pair.guide('media_register', recording_id='carving', title='木雕', content='青石录音：木雕窗格', review='approve')
        original = pair.publish({2: 'fossil', 3: 'carving'}, 'morning-menu')
        call = pair.open('first-visitor')
        old_two = prompt_for(call, 2)
        waiting_three = prompt_for(call, 3)
        pair.drop_once('after', 'prompt_play', 'old2')
        try:
            pair.play(old_two, 'old2')
        except Unavailable:
            pass
        else:
            raise AssertionError('Expected the reply to be lost after playout')
        assert pair.site('delivery_get', request_id='old2')['text'] == '按 2 听化石'
        draft = pair.preview({2: 'ceramics', 3: 'glass'})
        assert [item['classification'] for item in draft['delta']] == ['redirected', 'redirected']
        pair.drop_once('after', 'install_edition', 'change-menu')
        pending = pair.release(draft, 'change-menu')
        assert pending['status'] == 'pending'
        while_pending = pair.select(call, 2, 'pending-two')
        pair.reopen()
        changed = pair.release(draft, 'change-menu')
        assert changed['status'] == 'confirmed'
        stale = pair.play(waiting_three, 'old3')
        pair.play(prompt_for(pair.menu(call), 3), 'new3')
        first = pair.select(call, 2, 'original-two')
        second = pair.select(call, 3, 'original-three')
        next_call = pair.open('next-visitor')
        pair.play(prompt_for(next_call, 2), 'new2')
        third = pair.select(next_call, 2, 'next-two')
        actual = {
            'pending_two': while_pending['recording']['recording_id'],
            'old_three_status': stale['status'],
            'old_three_play_count': sum(play['request_id'] == 'old3' for play in pair.plays(call)),
            'selections': [[item['recording']['recording_id'], item['source']['delivery_id']] for item in (first, second, third)],
        }
        expected = {
            'pending_two': 'fossil', 'old_three_status': 'stale', 'old_three_play_count': 0,
            'selections': [['fossil', 'old2'], ['glass', 'new3'], ['ceramics', 'new2']],
        }
        assert actual == expected, actual
        assert first['source']['edition_id'] == original['edition_id']
        assert second['source']['edition_id'] == third['source']['edition_id'] == changed['edition_id']
        pair.guide('call_close', call_id=call['call_id'], request_id='close-first-visitor')
        copy = pair.guide('review_get', call_id=call['call_id'])
        downstream_actual = {
            'deliveries': [play['request_id'] for play in copy['plays']],
            'selection_ids': [selection['request_id'] for selection in copy['selections']],
            'differences': copy['differences'],
        }
        downstream_expected = {
            'deliveries': ['old2', 'new3'], 'selection_ids': ['pending-two', 'original-two', 'original-three'],
            'differences': [],
        }
        assert downstream_actual == downstream_expected, downstream_actual
        assert pair.guide('review_get', shift_id=copy['shift_id']) == copy
        print('POINTWISE_SCENARIO ' + json.dumps({
            'case_id': 'v6',
            'input': {'before': {'2': 'fossil', '3': 'carving'}, 'after': {'2': 'ceramics', '3': 'glass'},
                      'order': ['old2', 'install', 'reopen', 'old3', 'new3', 'new2']},
            'expected': expected, 'actual': actual,
            'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
            'code_paths': ['catalog/release.py', 'playout/install.py', 'playout/emit.py', 'calls/selection.py', 'review/reconcile.py'],
            'oracle': '按先听旧 2、后安装、旧 3 未出声的顺序手算逐键出处与可封存事件。',
        }, ensure_ascii=False))


if __name__ == '__main__':
    main()
