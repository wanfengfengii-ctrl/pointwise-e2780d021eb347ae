import json

from guide_support import dumps, identifier, integer


def get_selection_result(db, request_id):
    identifier(request_id)
    row = db.execute('SELECT result FROM selection_attempts WHERE request_id = ?', (request_id,)).fetchone()
    return json.loads(row['result']) if row else None


def record_selection_result(db, result):
    request_id = result['request_id']
    db.execute(
        'INSERT INTO selection_attempts(request_id, call_id, result) VALUES (?, ?, ?)',
        (request_id, result['call_id'], dumps(result)),
    )
    if result['status'] != 'selected':
        return result
    cursor = db.execute('INSERT INTO selections(request_id) VALUES (?)', (request_id,))
    saved = dict(result, selection_seq=cursor.lastrowid)
    db.execute('UPDATE selection_attempts SET result = ? WHERE request_id = ?', (dumps(saved), request_id))
    return saved


def get_selection_cutoff(db, call_id):
    row = db.execute(
        'SELECT COALESCE(MAX(s.seq), 0) AS cutoff FROM selections s '
        'JOIN selection_attempts a ON a.request_id = s.request_id WHERE a.call_id = ?',
        (call_id,),
    ).fetchone()
    return row['cutoff']


def list_selections(db, call_id, cutoff=None):
    integer(call_id)
    if cutoff is not None:
        integer(cutoff, minimum=0)
    rows = db.execute(
        'SELECT a.result FROM selections s JOIN selection_attempts a ON a.request_id = s.request_id '
        'WHERE a.call_id = ? AND (? IS NULL OR s.seq <= ?) ORDER BY s.seq',
        (call_id, cutoff, cutoff),
    )
    return [json.loads(row['result']) for row in rows]
