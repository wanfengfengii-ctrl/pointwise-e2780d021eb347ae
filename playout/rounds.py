from guide_support import GuideError, atomic, identifier, integer
from playout.receipts import get_play_cutoff


def get_playout_turn(db, turn_id):
    integer(turn_id)
    row = db.execute(
        'SELECT id AS turn_id, session_id, stopped_by, cutoff FROM playout_turns WHERE id = ?',
        (turn_id,),
    ).fetchone()
    if row is None:
        raise GuideError(404, 'turn_not_found')
    return dict(row)


def register_turn(db, turn_id, session_id):
    integer(turn_id)
    identifier(session_id)
    db.execute(
        'INSERT INTO playout_turns(id, session_id) VALUES (?, ?) ON CONFLICT(id) DO NOTHING',
        (turn_id, session_id),
    )
    turn = get_playout_turn(db, turn_id)
    if turn['session_id'] != session_id:
        raise GuideError(409, 'turn_session_mismatch')
    return turn


def stop_turn(db, turn_id, request_id):
    integer(turn_id)
    identifier(request_id)
    with atomic(db):
        used = db.execute('SELECT id FROM playout_turns WHERE stopped_by = ?', (request_id,)).fetchone()
        if used is not None and used['id'] != turn_id:
            raise GuideError(409, 'request_conflict')
        turn = get_playout_turn(db, turn_id)
        if turn['stopped_by'] is None:
            cutoff = get_play_cutoff(db, turn_id)
            db.execute('UPDATE playout_turns SET stopped_by = ?, cutoff = ? WHERE id = ?', (request_id, cutoff, turn_id))
        elif turn['stopped_by'] == request_id:
            cutoff = turn['cutoff']
        else:
            raise GuideError(409, 'turn_already_stopped')
        return {'status': 'stopped', 'turn_id': turn_id, 'request_id': request_id, 'cutoff': cutoff}
