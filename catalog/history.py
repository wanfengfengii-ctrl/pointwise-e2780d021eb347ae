import json

from guide_support import GuideError, dumps, identifier, integer


def get_session(db, session_id):
    identifier(session_id)
    row = db.execute('SELECT opened, current_edition FROM sessions WHERE id = ?', (session_id,)).fetchone()
    if row is None:
        raise GuideError(404, 'session_not_found')
    return {
        'session_id': session_id,
        'open': bool(row['opened']),
        'current_edition': row['current_edition'],
    }


def get_current_edition(db, session_id):
    current = get_session(db, session_id)['current_edition']
    return None if current is None else get_edition(db, current)


def get_edition(db, edition_id, *, include_staged=False):
    integer(edition_id)
    row = db.execute(
        'SELECT id AS edition_id, session_id, base_edition, entries, confirmed FROM editions WHERE id = ?',
        (edition_id,),
    ).fetchone()
    if row is None or (not row['confirmed'] and not include_staged):
        raise GuideError(404, 'edition_not_found')
    edition = dict(row)
    edition['entries'] = json.loads(edition['entries'])
    edition['confirmed'] = bool(edition['confirmed'])
    return edition


def save_edition(db, session_id, base_edition, entries):
    cursor = db.execute(
        'INSERT INTO editions(session_id, base_edition, entries) VALUES (?, ?, ?)',
        (session_id, base_edition, dumps(entries)),
    )
    return cursor.lastrowid


def set_current_edition(db, session_id, edition_id, base_edition):
    cursor = db.execute(
        'UPDATE sessions SET current_edition = ? WHERE id = ? AND current_edition IS ?',
        (edition_id, session_id, base_edition),
    )
    if cursor.rowcount != 1:
        raise GuideError(409, 'catalog_base_changed')
    db.execute('UPDATE editions SET confirmed = 1 WHERE id = ?', (edition_id,))
