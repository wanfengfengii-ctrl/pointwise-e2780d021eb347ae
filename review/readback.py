import json

from guide_support import GuideError, integer


def _read_copy(row):
    return dict(json.loads(row['snapshot']), shift_id=row['id']) if row else None


def get_shift_copy(db, shift_id):
    integer(shift_id)
    copy = _read_copy(db.execute('SELECT id, snapshot FROM shift_copies WHERE id = ?', (shift_id,)).fetchone())
    if copy is None:
        raise GuideError(404, 'shift_copy_not_found')
    return copy


def find_shift_copy_for_call(db, call_id):
    integer(call_id)
    row = db.execute('SELECT id, snapshot FROM shift_copies WHERE call_id = ?', (call_id,)).fetchone()
    return _read_copy(row)
