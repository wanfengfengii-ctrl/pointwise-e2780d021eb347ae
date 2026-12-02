from calls.journal import get_selection_result, record_selection_result
from calls.opening import get_turn
from calls.swap import get_call_swap, swap_status, sync_swap
from guide_support import Accepted, GuideError, Unavailable, atomic, digit, identifier, integer
from media.readback import get_recording


def _recording(db, recording_id):
    found = get_recording(db, recording_id)
    if found is None:
        raise GuideError(409, 'recording_source_missing')
    return found


def _swapped_source(entry):
    return {
        'play_seq': entry['seq'],
        'prompt_id': entry['prompt_id'],
        'delivery_id': entry['request_id'],
        'edition_id': None,
    }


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
        swap = get_call_swap(db, call_id)
        if call['status'] == 'closing':
            return _defer(identity, swap is not None)
        if call['status'] != 'active':
            raise GuideError(409, 'call_not_active')
        if swap is not None:
            state = sync_swap(site, db, swap)
            if state is None:
                return _defer(identity, True)
            swap = get_call_swap(db, call_id)
            status = swap_status(db, swap, state)
            if status == 'pending':
                return _defer(identity, True)
            if status == 'effective':
                entry = next((item for item in state['plays'] if item['digit'] == key), None)
                if entry is not None:
                    return record_selection_result(
                        db, dict(identity, status='selected',
                                 recording=_recording(db, entry['recording_id']),
                                 source=_swapped_source(entry)),
                    )
            # A half-finished swap ('ready') keeps both keys on the old prompts,
            # matching the gallery-wide announced policy; an 'aborted' swap was
            # never effective, so the old prompts also stand.
        try:
            first = site.get_first_play(turn_id, key)
        except Unavailable:
            return _defer(identity, swap is not None)
        if first is None:
            return record_selection_result(db, dict(identity, status='unheard'))
        source = {
            'play_seq': first['seq'], 'prompt_id': first['prompt_id'],
            'delivery_id': first['request_id'], 'edition_id': first['edition_id'],
        }
        return record_selection_result(
            db, dict(identity, status='selected', recording=_recording(db, first['recording_id']), source=source),
        )


def _defer(identity, swap_related):
    result = dict(identity, status='pending')
    return Accepted(result) if swap_related else result
