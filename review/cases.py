from calls.journal import list_selections
from calls.opening import get_call
from calls.swap import swap_summary
from guide_support import GuideError


def load_closed_case(site, db, call_id):
    call = get_call(db, call_id)
    if call['status'] != 'closed' or call['play_cutoff'] is None or call['selection_cutoff'] is None:
        raise GuideError(409, 'call_not_closed')
    swap = swap_summary(site, db, call_id)
    return {
        'call': call,
        'plays': site.list_turn_plays(call['turn_id'], call['play_cutoff']),
        'selections': list_selections(db, call_id, call['selection_cutoff']),
        'swap': swap,
    }
