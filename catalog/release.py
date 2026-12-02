import json

from catalog.drafts import get_preview
from catalog.history import get_edition, get_session, save_edition, set_current_edition
from guide_support import GuideError, Unavailable, atomic, dumps, identifier, integer
from media.review import require_approved_recording


def get_release_result(db, request_id):
    identifier(request_id)
    row = db.execute('SELECT result FROM releases WHERE request_id = ?', (request_id,)).fetchone()
    return json.loads(row['result']) if row else None


def _begin_release(db, session_id, preview_id, request_id):
    with atomic(db):
        existing = get_release_result(db, request_id)
        if existing is not None:
            if (existing['session_id'], existing['preview_id']) != (session_id, preview_id):
                raise GuideError(409, 'request_conflict')
            return existing
        session = get_session(db, session_id)
        preview = get_preview(db, preview_id)
        if preview['session_id'] != session_id:
            raise GuideError(409, 'preview_session_mismatch')
        if preview['base_edition'] != session['current_edition']:
            raise GuideError(409, 'preview_outdated')
        pending = db.execute(
            "SELECT request_id FROM releases WHERE session_id = ? AND status = 'pending'",
            (session_id,),
        ).fetchone()
        if pending is not None:
            raise GuideError(409, 'release_in_progress')
        edition_id = save_edition(db, session_id, preview['base_edition'], preview['entries'])
        result = {
            'request_id': request_id, 'session_id': session_id, 'preview_id': preview_id,
            'edition_id': edition_id, 'status': 'pending',
        }
        db.execute(
            'INSERT INTO releases(request_id, session_id, preview_id, edition_id, status, result) '
            'VALUES (?, ?, ?, ?, ?, ?)',
            (request_id, session_id, preview_id, edition_id, 'pending', dumps(result)),
        )
        return result


def _projection(db, edition):
    entries = {}
    for key, recording_id in edition['entries'].items():
        recording = require_approved_recording(db, recording_id)
        entries[key] = {'recording_id': recording_id, 'title': recording['title']}
    return entries


def release_catalog(site, db, session_id, preview_id, request_id):
    identifier(session_id)
    integer(preview_id)
    pending = _begin_release(db, session_id, preview_id, request_id)
    if pending['status'] == 'confirmed':
        return pending
    edition = get_edition(db, pending['edition_id'], include_staged=True)
    base = edition['base_edition']
    try:
        receipt = site.get_install_result(request_id)
        if receipt is None:
            receipt = site.install_edition(session_id, request_id, base, edition['edition_id'], _projection(db, edition))
    except Unavailable:
        return get_release_result(db, request_id)
    expected = {
        'status': 'installed', 'request_id': request_id, 'session_id': session_id,
        'base_edition': base, 'edition_id': edition['edition_id'],
    }
    if not isinstance(receipt, dict) or any(receipt.get(key) != value for key, value in expected.items()):
        return get_release_result(db, request_id)
    with atomic(db):
        saved = get_release_result(db, request_id)
        if saved['status'] == 'confirmed':
            return saved
        set_current_edition(db, session_id, edition['edition_id'], base)
        result = dict(saved, status='confirmed', installation=receipt)
        db.execute(
            "UPDATE releases SET status = 'confirmed', result = ? WHERE request_id = ?",
            (dumps(result), request_id),
        )
        return result
