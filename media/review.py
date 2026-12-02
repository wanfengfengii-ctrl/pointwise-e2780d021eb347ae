from guide_support import GuideError
from media.readback import get_recording


def apply_recording_review(db, recording_id, review):
    if review not in (None, 'approve'):
        raise GuideError(400, 'invalid_review')
    if review == 'approve':
        db.execute('UPDATE recordings SET approved = 1 WHERE id = ?', (recording_id,))
    return get_recording(db, recording_id)


def require_approved_recording(db, recording_id):
    recording = get_recording(db, recording_id)
    if recording is None or not recording['approved']:
        raise GuideError(422, 'recording_not_approved')
    return recording
