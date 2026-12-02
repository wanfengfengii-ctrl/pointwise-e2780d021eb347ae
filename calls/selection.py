from calls.journal import get_selection_result, record_selection_result
from calls.opening import get_turn
from guide_support import GuideError, Unavailable, atomic, digit, identifier, integer
from media.readback import get_recording


def select_explanation(site, db, call_id, turn_id, key, request_id):
    integer(call_id)
    integer(turn_id)
    digit(key)
    identifier(request_id)
    identity = {'call_id': call_id, 'turn_id': turn_id, 'digit': key, 'request_id': request_id}
    with atomic(db):
        saved = get_selection_result(db, request_id)
        if saved is not None:
            if any(saved[name] != value for name, value in identity.items()):
                raise GuideError(409, 'request_conflict')
            return saved
        call = get_turn(db, call_id, turn_id)
        if call['status'] == 'closing':
            return dict(identity, status='pending')
        if call['status'] != 'active':
            raise GuideError(409, 'call_not_active')
        try:
            first = site.get_first_play(turn_id, key)
        except Unavailable:
            return dict(identity, status='pending')
        if first is None:
            return record_selection_result(db, dict(identity, status='unheard'))
        recording = get_recording(db, first['recording_id'])
        if recording is None:
            raise GuideError(409, 'recording_source_missing')
        source = {
            'play_seq': first['seq'], 'prompt_id': first['prompt_id'],
            'delivery_id': first['request_id'], 'edition_id': first['edition_id'],
        }
        return record_selection_result(db, dict(identity, status='selected', recording=recording, source=source))
