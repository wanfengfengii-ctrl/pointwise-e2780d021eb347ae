from guide_support import atomic, dumps
from review.cases import load_closed_case
from review.readback import find_shift_copy_for_call, get_shift_copy
from review.reconcile import reconcile_case


def seal_shift_copy(site, db, call_id):
    saved = find_shift_copy_for_call(db, call_id)
    if saved is not None:
        return saved
    case = load_closed_case(site, db, call_id)
    snapshot = reconcile_case(db, case)
    with atomic(db):
        saved = find_shift_copy_for_call(db, call_id)
        if saved is not None:
            return saved
        cursor = db.execute('INSERT INTO shift_copies(call_id, snapshot) VALUES (?, ?)', (call_id, dumps(snapshot)))
        return get_shift_copy(db, cursor.lastrowid)
