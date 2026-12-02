import json

from guide_support import digit, dumps, identifier, integer


def _play_result(row):
    if row is None:
        return None
    result = dict(row, status='played')
    if result['first_seq'] is None:
        result['first_seq'] = result['seq']
    return result


def record_play(db, prompt, request_id, first):
    cursor = db.execute(
        'INSERT INTO plays(request_id, turn_id, digit, prompt_id, edition_id, recording_id, text, first_seq) '
        'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
        (request_id, prompt['turn_id'], prompt['digit'], prompt['prompt_id'], prompt['edition_id'],
         prompt['recording_id'], prompt['text'], first['seq'] if first else None),
    )
    return _play_result(db.execute('SELECT * FROM plays WHERE seq = ?', (cursor.lastrowid,)).fetchone())


def record_delivery_result(db, result):
    db.execute('INSERT INTO deliveries(request_id, result) VALUES (?, ?)', (result['request_id'], dumps(result)))
    return result


def get_delivery_result(db, request_id):
    identifier(request_id)
    row = db.execute('SELECT result FROM deliveries WHERE request_id = ?', (request_id,)).fetchone()
    return json.loads(row['result']) if row else None


def get_first_play(db, turn_id, key):
    integer(turn_id)
    digit(key)
    row = db.execute(
        'SELECT * FROM plays WHERE turn_id = ? AND digit = ? AND first_seq IS NULL',
        (turn_id, key),
    ).fetchone()
    return _play_result(row)


def get_play_cutoff(db, turn_id):
    return db.execute('SELECT COALESCE(MAX(seq), 0) FROM plays WHERE turn_id = ?', (turn_id,)).fetchone()[0]


def list_turn_plays(db, turn_id, cutoff=None):
    integer(turn_id)
    if cutoff is not None:
        integer(cutoff, minimum=0)
    rows = db.execute(
        'SELECT * FROM plays WHERE turn_id = ? AND (? IS NULL OR seq <= ?) ORDER BY seq',
        (turn_id, cutoff, cutoff),
    )
    return [_play_result(row) for row in rows]
