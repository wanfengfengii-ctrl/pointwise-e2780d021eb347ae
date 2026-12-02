from guide_support import GuideError, atomic, identifier, integer
from playout.install import get_installed_key
from playout.queue import get_queued_prompt
from playout.receipts import get_delivery_result, get_first_play, record_delivery_result, record_play
from playout.rounds import get_playout_turn


def _eligible(db, turn, prompt, first):
    if first is not None:
        return prompt['prompt_id'] == first['prompt_id']
    live = get_installed_key(db, turn['session_id'], prompt['digit'])
    return live is not None and (live['generation'], live['recording_id']) == (
        prompt['generation'], prompt['recording_id'],
    )


def play_prompt(db, turn_id, prompt_id, request_id):
    integer(turn_id)
    integer(prompt_id)
    identifier(request_id)
    with atomic(db):
        saved = get_delivery_result(db, request_id)
        if saved is not None:
            if (saved['turn_id'], saved['prompt_id']) != (turn_id, prompt_id):
                raise GuideError(409, 'request_conflict')
            return saved
        prompt = get_queued_prompt(db, prompt_id)
        if prompt['turn_id'] != turn_id:
            raise GuideError(409, 'prompt_turn_mismatch')
        turn = get_playout_turn(db, turn_id)
        identity = {'request_id': request_id, 'turn_id': turn_id, 'prompt_id': prompt_id, 'digit': prompt['digit']}
        if turn['stopped_by'] is not None:
            return record_delivery_result(db, dict(identity, status='closed'))
        first = get_first_play(db, turn_id, prompt['digit'])
        if not _eligible(db, turn, prompt, first):
            return record_delivery_result(db, dict(identity, status='stale'))
        return record_delivery_result(db, record_play(db, prompt, request_id, first))
