import json

from guide_support import GuideError, atomic, dumps, identifier, integer
from playout.receipts import get_first_play
from playout.rounds import get_playout_turn

SWAP_EDITION = 0


def _digits_list(digits):
    if not isinstance(digits, list) or len(digits) != 2:
        raise GuideError(400, 'invalid_digits')
    for value in digits:
        if type(value) is not int or not 0 <= value <= 9:
            raise GuideError(400, 'invalid_digit')
    if digits[0] == digits[1]:
        raise GuideError(400, 'duplicate_digit')
    return list(digits)


def _entry_arguments(entries):
    if not isinstance(entries, dict):
        raise GuideError(400, 'invalid_entries')
    cleaned = {}
    for key, entry in entries.items():
        if not isinstance(key, str) or len(key) != 1 or key not in '0123456789':
            raise GuideError(400, 'invalid_digit')
        if not isinstance(entry, dict) or entry.keys() != {'old_play_seq', 'recording_id', 'text'}:
            raise GuideError(400, 'invalid_entries')
        cleaned[key] = {
            'old_play_seq': integer(entry['old_play_seq'], minimum=0),
            'recording_id': identifier(entry['recording_id']),
            'text': entry['text'],
        }
    return cleaned


def _swap_row(db, swap_id):
    identifier(swap_id)
    row = db.execute(
        'SELECT swap_id, call_id, turn_id, digits, entries FROM swaps WHERE swap_id = ?',
        (swap_id,),
    ).fetchone()
    if row is None:
        raise GuideError(404, 'swap_not_found')
    return dict(row, digits=json.loads(row['digits']), entries=json.loads(row['entries']))


def _swap_plays(db, swap_id):
    rows = db.execute(
        'SELECT p.seq, p.request_id, p.digit, p.prompt_id, p.edition_id, p.recording_id, p.text, p.first_seq '
        'FROM plays p JOIN swap_deliveries d ON d.play_seq = p.seq '
        'WHERE d.swap_id = ? ORDER BY p.seq',
        (swap_id,),
    )
    return [dict(row) for row in rows]


def _receipt(row, play):
    return {
        'status': 'played', 'swap_id': row['swap_id'], 'call_id': row['call_id'],
        'digit': play['digit'], 'request_id': play['request_id'], 'seq': play['seq'],
        'old_play_seq': play['first_seq'], 'recording_id': play['recording_id'],
        'text': play['text'],
    }


def register_swap(db, swap_id, call_id, turn_id, digits, entries):
    identifier(swap_id)
    integer(call_id)
    integer(turn_id)
    digits = _digits_list(digits)
    arguments = dumps({'call_id': call_id, 'turn_id': turn_id, 'digits': digits, 'entries': entries})
    with atomic(db):
        existing = db.execute(
            'SELECT swap_id, arguments, receipt FROM swaps WHERE swap_id = ?', (swap_id,)
        ).fetchone()
        if existing is not None:
            if existing['arguments'] != arguments:
                raise GuideError(409, 'request_conflict')
            return json.loads(existing['receipt'])
        turn = get_playout_turn(db, turn_id)
        if turn['stopped_by'] is not None:
            raise GuideError(409, 'turn_already_stopped')
        prepared = _entry_arguments(entries)
        if set(prepared) != {str(digit) for digit in digits}:
            raise GuideError(400, 'entries_digit_mismatch')
        resolved = {}
        for digit in digits:
            key = str(digit)
            entry = prepared[key]
            first = get_first_play(db, turn_id, digit)
            if first is None or first['seq'] != entry['old_play_seq']:
                raise GuideError(409, 'swap_source_mismatch')
            db.execute(
                'INSERT INTO prompts(turn_id, digit, edition_id, generation, recording_id, text) '
                'VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(turn_id, digit, edition_id) DO NOTHING',
                (turn_id, digit, SWAP_EDITION, SWAP_EDITION, entry['recording_id'], entry['text']),
            )
            prompt = db.execute(
                'SELECT id, recording_id, text FROM prompts WHERE turn_id = ? AND digit = ? AND edition_id = ?',
                (turn_id, digit, SWAP_EDITION),
            ).fetchone()
            if prompt['recording_id'] != entry['recording_id'] or prompt['text'] != entry['text']:
                raise GuideError(409, 'swap_entry_conflict')
            resolved[key] = dict(entry, prompt_id=prompt['id'])
        receipt = {'status': 'ready', 'swap_id': swap_id, 'call_id': call_id, 'digits': digits}
        db.execute(
            'INSERT INTO swaps(swap_id, call_id, turn_id, digits, entries, arguments, receipt) '
            'VALUES (?, ?, ?, ?, ?, ?, ?)',
            (swap_id, call_id, turn_id, dumps(digits), dumps(resolved), arguments, dumps(receipt)),
        )
        return receipt


def swap_play(db, swap_id, digit, request_id):
    identifier(swap_id)
    identifier(request_id)
    if type(digit) is not int or not 0 <= digit <= 9:
        raise GuideError(400, 'invalid_digit')
    with atomic(db):
        row = _swap_row(db, swap_id)
        if digit not in row['digits']:
            raise GuideError(409, 'digit_not_swapped')
        stored = db.execute(
            "SELECT d.play_seq, d.digit FROM swap_deliveries d WHERE d.request_id = ? AND d.swap_id = ?",
            (request_id, swap_id),
        ).fetchone()
        if stored is not None:
            if stored['digit'] != digit:
                raise GuideError(409, 'request_conflict')
            play = db.execute('SELECT * FROM plays WHERE seq = ?', (stored['play_seq'],)).fetchone()
            return _receipt(row, dict(play))
        if db.execute('SELECT 1 FROM swap_deliveries WHERE request_id = ?', (request_id,)).fetchone():
            raise GuideError(409, 'request_conflict')
        if db.execute('SELECT 1 FROM plays WHERE request_id = ?', (request_id,)).fetchone():
            raise GuideError(409, 'request_conflict')
        turn = get_playout_turn(db, row['turn_id'])
        existing = db.execute(
            'SELECT 1 FROM plays p JOIN swap_deliveries d ON d.play_seq = p.seq '
            'WHERE d.swap_id = ? AND p.digit = ?',
            (swap_id, digit),
        ).fetchone()
        if existing is not None:
            raise GuideError(409, 'swap_sentence_already_played')
        if turn['stopped_by'] is not None:
            raise GuideError(409, 'turn_already_stopped')
        entry = row['entries'][str(digit)]
        cursor = db.execute(
            'INSERT INTO plays(request_id, turn_id, digit, prompt_id, edition_id, recording_id, text, first_seq) '
            'VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            (request_id, row['turn_id'], digit, entry['prompt_id'], SWAP_EDITION,
             entry['recording_id'], entry['text'], entry['old_play_seq']),
        )
        db.execute(
            'INSERT INTO swap_deliveries(request_id, swap_id, digit, play_seq) VALUES (?, ?, ?, ?)',
            (request_id, swap_id, digit, cursor.lastrowid),
        )
        play = db.execute('SELECT * FROM plays WHERE seq = ?', (cursor.lastrowid,)).fetchone()
        return _receipt(row, dict(play))


def swap_state(db, swap_id):
    row = _swap_row(db, swap_id)
    turn = get_playout_turn(db, row['turn_id'])
    plays = _swap_plays(db, swap_id)
    return {
        'swap_id': row['swap_id'],
        'call_id': row['call_id'],
        'digits': row['digits'],
        'plays': [
            {
                'digit': play['digit'], 'seq': play['seq'], 'old_play_seq': play['first_seq'],
                'recording_id': play['recording_id'], 'text': play['text'],
                'request_id': play['request_id'], 'prompt_id': play['prompt_id'],
                'edition_id': play['edition_id'],
            }
            for play in plays
        ],
        'stopped': turn['stopped_by'] is not None,
    }
