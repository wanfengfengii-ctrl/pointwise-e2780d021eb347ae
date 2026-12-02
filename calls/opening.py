import json

from calls.menu import prepare_menu
from catalog.history import get_session
from guide_support import GuideError, atomic, dumps, identifier, integer


def get_call(db, call_id):
    integer(call_id)
    row = db.execute(
        'SELECT id AS call_id, session_id, status, play_cutoff, selection_cutoff FROM calls WHERE id = ?',
        (call_id,),
    ).fetchone()
    if row is None:
        raise GuideError(404, 'call_not_found')
    return dict(row, turn_id=call_id)


def get_turn(db, call_id, turn_id):
    integer(turn_id)
    call = get_call(db, call_id)
    if call['turn_id'] != turn_id:
        raise GuideError(409, 'turn_call_mismatch')
    return call


def open_call(site, db, session_id, request_id):
    identifier(session_id)
    identifier(request_id)
    with atomic(db):
        row = db.execute('SELECT id, session_id FROM calls WHERE open_request = ?', (request_id,)).fetchone()
        if row is None:
            session = get_session(db, session_id)
            if not session['open']:
                raise GuideError(409, 'session_closed')
            cursor = db.execute(
                "INSERT INTO calls(open_request, session_id, status) VALUES (?, ?, 'opening')",
                (request_id, session_id),
            )
            call_id = cursor.lastrowid
        else:
            if row['session_id'] != session_id:
                raise GuideError(409, 'request_conflict')
            call_id = row['id']
    with atomic(db):
        row = db.execute('SELECT open_result FROM calls WHERE id = ?', (call_id,)).fetchone()
        if row['open_result'] is not None:
            return json.loads(row['open_result'])
        menu = prepare_menu(site, db, session_id, call_id)
        result = dict(menu, call_id=call_id, session_id=session_id, request_id=request_id)
        if menu['status'] == 'active':
            db.execute(
                "UPDATE calls SET status = 'active', open_result = ? WHERE id = ?",
                (dumps(result), call_id),
            )
        return result
