import json

from guide_support import GuideError, atomic, dumps, identifier, integer, text


def get_install_result(db, request_id):
    identifier(request_id)
    row = db.execute('SELECT result FROM installations WHERE request_id = ?', (request_id,)).fetchone()
    return json.loads(row['result']) if row else None


def installed_keys(db, session_id):
    rows = db.execute(
        'SELECT digit, generation, recording_id, title FROM installed_keys WHERE session_id = ? ORDER BY digit',
        (session_id,),
    )
    return {row['digit']: dict(row) for row in rows}


def get_installed_key(db, session_id, key):
    row = db.execute(
        'SELECT generation, recording_id FROM installed_keys WHERE session_id = ? AND digit = ?',
        (session_id, key),
    ).fetchone()
    return dict(row) if row else None


def get_installed_edition(db, session_id):
    identifier(session_id)
    row = db.execute('SELECT edition_id FROM installed_sessions WHERE session_id = ?', (session_id,)).fetchone()
    if row is None:
        return None
    entries = {str(key): entry['recording_id'] for key, entry in installed_keys(db, session_id).items()}
    return {'session_id': session_id, 'edition_id': row['edition_id'], 'entries': entries}


def _validate_projection(entries):
    if not isinstance(entries, dict):
        raise GuideError(400, 'invalid_install_entries')
    projection = {}
    for key, entry in entries.items():
        if not isinstance(key, str) or len(key) != 1 or key not in '0123456789':
            raise GuideError(400, 'invalid_digit')
        if not isinstance(entry, dict) or entry.keys() != {'recording_id', 'title'}:
            raise GuideError(400, 'invalid_install_entry')
        identifier(entry['recording_id'])
        text(entry['title'])
        projection[int(key)] = entry
    return projection


def _update_key_projection(db, session_id, edition_id, previous, proposed):
    changed = []
    for key in sorted(previous.keys() | proposed.keys()):
        old = previous.get(key)
        new = proposed.get(key)
        if old is not None and new is not None and old['recording_id'] == new['recording_id']:
            if old['title'] != new['title']:
                raise GuideError(409, 'recording_conflict')
            continue
        changed.append(key)
        if new is None:
            db.execute('DELETE FROM installed_keys WHERE session_id = ? AND digit = ?', (session_id, key))
        else:
            db.execute(
                'INSERT INTO installed_keys(session_id, digit, generation, recording_id, title) VALUES (?, ?, ?, ?, ?) '
                'ON CONFLICT(session_id, digit) DO UPDATE SET generation = excluded.generation, '
                'recording_id = excluded.recording_id, title = excluded.title',
                (session_id, key, edition_id, new['recording_id'], new['title']),
            )
    return changed


def install_edition(db, session_id, request_id, base_edition, edition_id, entries):
    identifier(session_id)
    identifier(request_id)
    integer(edition_id)
    if base_edition is not None:
        integer(base_edition)
        if edition_id <= base_edition:
            raise GuideError(400, 'invalid_edition_order')
    proposed = _validate_projection(entries)
    parameters = dumps({'session_id': session_id, 'base_edition': base_edition, 'edition_id': edition_id, 'entries': entries})
    with atomic(db):
        existing = db.execute('SELECT arguments, result FROM installations WHERE request_id = ?', (request_id,)).fetchone()
        if existing is not None:
            if existing['arguments'] != parameters:
                raise GuideError(409, 'request_conflict')
            return json.loads(existing['result'])
        current = get_installed_edition(db, session_id)
        if (current['edition_id'] if current else None) != base_edition:
            raise GuideError(409, 'site_base_mismatch')
        previous = installed_keys(db, session_id)
        db.execute(
            'INSERT INTO installed_sessions(session_id, edition_id) VALUES (?, ?) '
            'ON CONFLICT(session_id) DO UPDATE SET edition_id = excluded.edition_id',
            (session_id, edition_id),
        )
        changed = _update_key_projection(db, session_id, edition_id, previous, proposed)
        receipt = {
            'status': 'installed', 'request_id': request_id, 'session_id': session_id,
            'base_edition': base_edition, 'edition_id': edition_id, 'changed_digits': changed,
        }
        db.execute(
            'INSERT INTO installations(request_id, arguments, result) VALUES (?, ?, ?)',
            (request_id, parameters, dumps(receipt)),
        )
        return receipt
