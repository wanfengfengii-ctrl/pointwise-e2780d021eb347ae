import json

from calls.journal import get_selection_cutoff
from calls.opening import get_call
from calls.swap import get_call_swap
from guide_support import Accepted, GuideError, Unavailable, atomic, dumps, identifier, integer


def get_close_result(db, request_id):
    identifier(request_id)
    row = db.execute('SELECT result FROM closes WHERE request_id = ?', (request_id,)).fetchone()
    return json.loads(row['result']) if row else None


def _begin_close(db, call_id, request_id):
    with atomic(db):
        existing = get_close_result(db, request_id)
        if existing is not None:
            if existing['call_id'] != call_id:
                raise GuideError(409, 'request_conflict')
            return existing
        call = get_call(db, call_id)
        if call['status'] != 'active':
            raise GuideError(409, 'call_not_active')
        pending = {'status': 'pending', 'request_id': request_id, 'call_id': call_id, 'turn_id': call['turn_id']}
        db.execute('INSERT INTO closes(request_id, call_id, result) VALUES (?, ?, ?)', (request_id, call_id, dumps(pending)))
        db.execute("UPDATE calls SET status = 'closing' WHERE id = ?", (call_id,))
        return pending


def close_call(site, db, call_id, request_id):
    integer(call_id)
    pending = _begin_close(db, call_id, request_id)
    if pending['status'] == 'closed':
        return pending
    try:
        receipt = site.stop_turn(pending['turn_id'], request_id)
    except Unavailable:
        return _defer_close(db, call_id, request_id)
    if (receipt.get('status'), receipt.get('turn_id'), receipt.get('request_id')) != (
        'stopped', pending['turn_id'], request_id,
    ):
        return _defer_close(db, call_id, request_id)
    cutoff = integer(receipt['cutoff'], minimum=0)
    with atomic(db):
        current = get_close_result(db, request_id)
        if current['status'] == 'closed':
            return current
        selection_cutoff = get_selection_cutoff(db, call_id)
        db.execute(
            "UPDATE calls SET status = 'closed', play_cutoff = ?, selection_cutoff = ? WHERE id = ?",
            (cutoff, selection_cutoff, call_id),
        )
        result = dict(current, status='closed', play_cutoff=cutoff, selection_cutoff=selection_cutoff)
        db.execute('UPDATE closes SET result = ? WHERE request_id = ?', (dumps(result), request_id))
    return result


def _defer_close(db, call_id, request_id):
    result = get_close_result(db, request_id)
    if get_call_swap(db, call_id) is not None:
        # An unprovable close on a swap-bearing call is reported as pending.
        return Accepted(result)
    return result
