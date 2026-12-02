from catalog.history import get_session
from guide_support import GuideError, Unavailable


def prepare_menu(site, db, session_id, turn_id):
    confirmed = get_session(db, session_id)['current_edition']
    if confirmed is None:
        return {'status': 'pending', 'turn_id': turn_id}
    try:
        prompts = site.queue_menu(session_id, turn_id, confirmed)
    except Unavailable:
        return {'status': 'pending', 'turn_id': turn_id}
    except GuideError as exc:
        if exc.code != 'menu_not_current':
            raise
        return {'status': 'pending', 'turn_id': turn_id}
    return {'status': 'active', 'turn_id': turn_id, 'edition_id': confirmed, 'prompts': prompts}


def get_pending_prompts(site, db, call_id, turn_id):
    from calls.opening import get_turn

    turn = get_turn(db, call_id, turn_id)
    if turn['status'] != 'active':
        raise GuideError(409, 'call_not_active')
    return prepare_menu(site, db, turn['session_id'], turn_id)
