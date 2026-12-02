from catalog.drafts import preview_catalog
from catalog.history import get_session
from catalog.release import get_release_result, release_catalog
from guide_support import GuideError, atomic, dumps
from media.intake import register_recording
from media.readback import get_recording


SAMPLES = (
    ('fossil', '化石', '青石录音：古海螺化石'),
    ('shards', '瓷片', '青石录音：窑址瓷片'),
    ('wood', '木雕', '青石录音：木雕门楣'),
    ('ceramics', '陶器', '青石录音：双耳陶罐'),
    ('glass', '玻璃', '青石录音：蓝玻璃珠'),
    ('map', '展馆地图', '青石录音：开放展区'),
    ('old-map', '旧地图', '青石录音：原建筑格局'),
)
INITIAL = {'2': 'fossil', '3': 'shards', '9': 'old-map'}


def seed_demo(site, db):
    session_id = 'gallery'
    request_id = 'sample-initial-catalog'
    added = []
    with atomic(db):
        db.executemany('INSERT OR IGNORE INTO sessions(id, opened) VALUES (?, ?)', (
            (session_id, 1), ('closed-gallery', 0),
        ))
        for recording_id, title, content in SAMPLES:
            if get_recording(db, recording_id) is None:
                register_recording(db, recording_id, title, content, review='approve')
                added.append(recording_id)
        current = get_session(db, session_id)['current_edition']
        if current is not None:
            return {'status': 'ready', 'edition_id': current, 'added_recordings': added}
        pending = db.execute(
            "SELECT request_id FROM releases WHERE session_id = ? AND status = 'pending'",
            (session_id,),
        ).fetchone()
        if pending is not None and pending['request_id'] != request_id:
            return {'status': 'pending', 'edition_id': None, 'added_recordings': added}
        existing = get_release_result(db, request_id)
        if existing is not None and pending is not None:
            preview_id = existing['preview_id']
        else:
            if any(not get_recording(db, item)['approved'] for item in INITIAL.values()):
                return {'status': 'needs_review', 'edition_id': None, 'added_recordings': added}
            saved = db.execute(
                'SELECT id FROM previews WHERE session_id = ? AND base_edition IS NULL AND entries = ? ORDER BY id LIMIT 1',
                (session_id, dumps(INITIAL)),
            ).fetchone()
            if saved is not None:
                preview_id = saved['id']
            else:
                rows = [{'digit': int(key), 'recording_id': item} for key, item in INITIAL.items()]
                preview_id = preview_catalog(db, session_id, rows)['preview_id']
    try:
        release = release_catalog(site, db, session_id, preview_id, request_id)
    except GuideError as exc:
        if exc.code not in {'preview_outdated', 'release_in_progress'}:
            raise
        current = get_session(db, session_id)['current_edition']
    else:
        current = release['edition_id'] if release['status'] == 'confirmed' else None
    return {'status': 'ready' if current else 'pending', 'edition_id': current, 'added_recordings': added}
