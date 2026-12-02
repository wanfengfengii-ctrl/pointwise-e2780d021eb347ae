import json

from calls.opening import get_call
from guide_support import Accepted, GuideError, Unavailable, atomic, dumps, identifier, integer
from media.readback import get_recording


# The whole gallery announces one half-swap policy: while only one of the two
# sentences has actually been played, both keys still choose their original
# explanations.  (The alternative announced policy would be 'pause'.)
GALLERY_SWAP_POLICY = 'keep_old'

_PLAY_FIELDS = ('digit', 'request_id', 'seq', 'old_play_seq', 'recording_id', 'text')


# ---- validation / storage helpers ---------------------------------------

def _invocation_digits(digits):
    if not isinstance(digits, list) or len(digits) != 2:
        raise GuideError(400, 'invalid_digits')
    for value in digits:
        if type(value) is not int or not 0 <= value <= 9:
            raise GuideError(400, 'invalid_digit')
    if digits[0] == digits[1]:
        raise GuideError(400, 'duplicate_digit')
    return [digits[0], digits[1]]


def _stored_digits(row):
    return json.loads(row['digits'])


def _read_plays(row):
    return json.loads(row['plays']) if row['plays'] else []


def _find_swap(db, **columns):
    clause = ' AND '.join(f'{name} = ?' for name in columns)
    row = db.execute(f'SELECT * FROM swaps WHERE {clause}', tuple(columns.values())).fetchone()
    return dict(row) if row is not None else None


def _swap_by_id(db, swap_id):
    identifier(swap_id)
    row = db.execute('SELECT * FROM swaps WHERE swap_id = ?', (swap_id,)).fetchone()
    if row is None:
        raise GuideError(404, 'swap_not_found')
    return dict(row)


def get_call_swap(db, call_id):
    return _find_swap(db, call_id=call_id)


def _call_status(db, call_id):
    row = db.execute('SELECT status FROM calls WHERE id = ?', (call_id,)).fetchone()
    return row['status'] if row is not None else 'closed'


# ---- status -------------------------------------------------------------

def _status(db, row, state):
    played = len(_read_plays(row))
    if state is not None:
        played = max(played, len(state.get('plays', [])))
    call_status = _call_status(db, row['call_id'])
    if played >= 2:
        return 'effective'
    if call_status == 'closed':
        if not row['registered']:
            return 'aborted'
        # The final state can only be proven from the site's play history; an
        # unreachable site leaves the outcome pending rather than guessing.
        return 'aborted' if state is not None else 'pending'
    if call_status == 'closing':
        if state is not None and state.get('stopped'):
            return 'aborted'
        return 'pending'
    if not row['registered']:
        return 'pending'
    if state is None:
        return 'pending'
    return 'ready'


def _effective(status):
    # The binding only becomes demonstrable once both sentences are audible
    # ('effective') or the call ended without that ('aborted').
    if status == 'effective':
        return True
    if status == 'aborted':
        return False
    return None


# ---- site synchronisation ----------------------------------------------

def _sync_state(site, db, row):
    try:
        state = site.swap_state(row['swap_id'])
    except Unavailable:
        return None
    except GuideError as exc:
        if exc.status == 404:
            return None
        raise
    if set(state.get('digits', [])) != set(_stored_digits(row)):
        raise GuideError(409, 'swap_registration_mismatch')
    with atomic(db):
        db.execute(
            'UPDATE swaps SET plays = ?, registered = 1 WHERE swap_id = ?',
            (dumps(state['plays']), row['swap_id']),
        )
    return state


def sync_swap(site, db, row):
    return _sync_state(site, db, row)


def swap_status(db, row, state):
    return _status(db, row, state)


def _public(row, status, state):
    plays = _read_plays(row)
    if state is not None and len(state.get('plays', [])) > len(plays):
        plays = state['plays']
    return {
        'swap_id': row['swap_id'],
        'call_id': row['call_id'],
        'digits': _stored_digits(row),
        'status': status,
        'policy': row['policy'],
        'effective': _effective(status),
        'plays': [
            {name: entry.get(name) for name in _PLAY_FIELDS}
            for entry in sorted(plays, key=lambda item: item['seq'])
        ],
    }


# ---- swap_open ----------------------------------------------------------

def swap_open(site, db, call_id, digits, request_id):
    integer(call_id)
    identifier(request_id)
    digits = _invocation_digits(digits)
    with atomic(db):
        row = _find_swap(db, open_request=request_id)
        if row is None:
            call = get_call(db, call_id)
            if call['status'] != 'active':
                raise GuideError(409, 'call_not_active')
            if _find_swap(db, call_id=call_id) is not None:
                raise GuideError(409, 'swap_exists')
            db.execute(
                'INSERT INTO swaps(swap_id, call_id, open_request, digits, digit_a, digit_b, policy, '
                'registered, plays) VALUES (?, ?, ?, ?, ?, ?, ?, 0, NULL)',
                (request_id, call_id, request_id, dumps(digits), digits[0], digits[1],
                 GALLERY_SWAP_POLICY),
            )
            row = _find_swap(db, open_request=request_id)
        elif row['call_id'] != call_id or _stored_digits(row) != digits:
            raise GuideError(409, 'request_conflict')
        elif row['registered']:
            return _ready_receipt(row)
    try:
        return _advance_open(site, db, row, call_id)
    except GuideError:
        # A rejected advance leaves no usable swap behind; drop the
        # provisional registration so the caller may choose another pair.
        if not row['registered']:
            with atomic(db):
                db.execute('DELETE FROM swaps WHERE swap_id = ? AND registered = 0', (row['swap_id'],))
        raise


def _ready_receipt(row):
    return {
        'status': 'ready', 'swap_id': row['swap_id'], 'call_id': row['call_id'],
        'digits': _stored_digits(row),
    }


def _pending_receipt(row):
    return {
        'status': 'pending', 'swap_id': row['swap_id'], 'call_id': row['call_id'],
        'digits': _stored_digits(row),
    }


def _entries_for(db, digits, firsts):
    entries = {}
    for digit in digits:
        other = firsts[digits[1] if digit == digits[0] else digits[0]]
        recording = get_recording(db, other['recording_id'])
        if recording is None:
            raise GuideError(409, 'recording_source_missing')
        entries[str(digit)] = {
            'old_play_seq': firsts[digit]['seq'],
            'recording_id': other['recording_id'],
            'text': f'按 {digit} 听{recording["title"]}',
        }
    return entries


def _advance_open(site, db, row, call_id):
    if row['registered']:
        return _ready_receipt(row)
    call = get_call(db, call_id)
    digits = _stored_digits(row)
    try:
        firsts = {}
        for digit in digits:
            first = site.get_first_play(call['turn_id'], digit)
            if first is None:
                raise GuideError(409, 'swap_not_eligible')
            firsts[digit] = first
        if firsts[digits[0]]['recording_id'] == firsts[digits[1]]['recording_id']:
            raise GuideError(409, 'swap_not_eligible')
        entries = _entries_for(db, digits, firsts)
        receipt = site.register_swap(row['swap_id'], call_id, call['turn_id'], digits, entries)
    except Unavailable:
        return Accepted(_pending_receipt(row))
    expected = {'status': 'ready', 'swap_id': row['swap_id'], 'call_id': call_id}
    if not isinstance(receipt, dict) or any(receipt.get(key) != value for key, value in expected.items()):
        return Accepted(_pending_receipt(row))
    with atomic(db):
        db.execute('UPDATE swaps SET registered = 1 WHERE swap_id = ?', (row['swap_id'],))
    return _ready_receipt(_swap_by_id(db, row['swap_id']))


# ---- swap_get -----------------------------------------------------------

def swap_get(site, db, swap_id):
    row = _swap_by_id(db, swap_id)
    state = None
    if row['registered'] or _call_status(db, row['call_id']) == 'closed':
        state = _sync_state(site, db, row)
        row = _swap_by_id(db, swap_id)
    return _public(row, _status(db, row, state), state)


def swap_summary(site, db, call_id):
    row = get_call_swap(db, call_id)
    if row is None:
        return None
    _sync_state(site, db, row)
    row = _swap_by_id(db, row['swap_id'])
    if not row['registered']:
        # A swap that never reached the site produced no prompts and is not a
        # handoff event; a lost registration reply is recovered above.
        return None
    state = _sync_state(site, db, row)
    row = _swap_by_id(db, row['swap_id'])
    return _public(row, _status(db, row, state), state)

