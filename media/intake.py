from guide_support import GuideError, atomic
from media.readback import get_recording
from media.review import apply_recording_review
from media.validation import same_recording_content, validate_recording


def register_recording(db, recording_id, title, content, review=None):
    proposed = validate_recording(recording_id, title, content)
    with atomic(db):
        saved = get_recording(db, recording_id)
        if saved is None:
            db.execute(
                'INSERT INTO recordings(id, title, content) VALUES (?, ?, ?)',
                (recording_id, title, content),
            )
        elif not same_recording_content(saved, proposed):
            raise GuideError(409, 'recording_conflict')
        return apply_recording_review(db, recording_id, review)
