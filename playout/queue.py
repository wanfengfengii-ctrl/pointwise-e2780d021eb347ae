from guide_support import GuideError, atomic, identifier, integer
from playout.install import get_installed_edition, installed_keys
from playout.receipts import get_first_play
from playout.rounds import register_turn


def get_queued_prompt(db, prompt_id):
    integer(prompt_id)
    row = db.execute(
        'SELECT id AS prompt_id, turn_id, digit, edition_id, generation, recording_id, text FROM prompts WHERE id = ?',
        (prompt_id,),
    ).fetchone()
    if row is None:
        raise GuideError(404, 'prompt_not_found')
    return dict(row, delivery_id=f'prompt-{prompt_id}')


def _queue_key(db, turn_id, edition_id, key, entry):
    first = get_first_play(db, turn_id, key)
    if first is not None:
        return get_queued_prompt(db, first['prompt_id'])
    prompt_text = f'按 {key} 听{entry["title"]}'
    db.execute(
        'INSERT INTO prompts(turn_id, digit, edition_id, generation, recording_id, text) VALUES (?, ?, ?, ?, ?, ?) '
        'ON CONFLICT(turn_id, digit, edition_id) DO NOTHING',
        (turn_id, key, edition_id, entry['generation'], entry['recording_id'], prompt_text),
    )
    row = db.execute('SELECT id FROM prompts WHERE turn_id = ? AND digit = ? AND edition_id = ?', (turn_id, key, edition_id)).fetchone()
    return get_queued_prompt(db, row['id'])


def queue_menu(db, session_id, turn_id, edition_id):
    identifier(session_id)
    integer(turn_id)
    integer(edition_id)
    with atomic(db):
        installed = get_installed_edition(db, session_id)
        if installed is None or installed['edition_id'] != edition_id:
            raise GuideError(409, 'menu_not_current')
        turn = register_turn(db, turn_id, session_id)
        if turn['stopped_by'] is not None:
            raise GuideError(409, 'turn_already_stopped')
        candidates = []
        for key, entry in installed_keys(db, session_id).items():
            prompt = _queue_key(db, turn_id, edition_id, key, entry)
            del prompt['generation']
            candidates.append(prompt)
        return candidates
