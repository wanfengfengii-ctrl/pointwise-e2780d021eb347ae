import json

from catalog.compare import compare_editions
from catalog.history import get_current_edition
from guide_support import GuideError, atomic, digit, dumps, integer
from media.review import require_approved_recording


def preview_catalog(db, session_id, entries):
    if not isinstance(entries, list):
        raise GuideError(400, 'entry_rows_required')
    with atomic(db):
        current = get_current_edition(db, session_id)
        proposed = {}
        for entry in entries:
            if not isinstance(entry, dict) or entry.keys() != {'digit', 'recording_id'}:
                raise GuideError(400, 'invalid_entry')
            key = str(digit(entry['digit']))
            if key in proposed:
                raise GuideError(422, 'duplicate_digit')
            proposed[key] = entry['recording_id']
        for recording_id in proposed.values():
            require_approved_recording(db, recording_id)
        base = current['edition_id'] if current else None
        delta = compare_editions(current['entries'] if current else {}, proposed)
        cursor = db.execute(
            'INSERT INTO previews(session_id, base_edition, entries, delta) VALUES (?, ?, ?, ?)',
            (session_id, base, dumps(proposed), dumps(delta)),
        )
        return get_preview(db, cursor.lastrowid)


def get_preview(db, preview_id):
    integer(preview_id)
    row = db.execute(
        'SELECT id AS preview_id, session_id, base_edition, entries, delta FROM previews WHERE id = ?',
        (preview_id,),
    ).fetchone()
    if row is None:
        raise GuideError(404, 'preview_not_found')
    preview = dict(row)
    preview['entries'] = json.loads(preview['entries'])
    preview['delta'] = json.loads(preview['delta'])
    return preview
