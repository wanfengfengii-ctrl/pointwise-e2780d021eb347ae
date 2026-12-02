from guide_support import identifier


def get_recording(db, recording_id):
    identifier(recording_id)
    row = db.execute(
        'SELECT id AS recording_id, title, content, approved FROM recordings WHERE id = ?',
        (recording_id,),
    ).fetchone()
    if row is None:
        return None
    recording = dict(row)
    recording['approved'] = bool(recording['approved'])
    return recording
