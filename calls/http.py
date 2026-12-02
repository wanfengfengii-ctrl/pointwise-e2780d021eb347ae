import argparse
from functools import partial

from calls.closing import close_call, get_close_result
from calls.journal import get_selection_result, list_selections
from calls.menu import get_pending_prompts
from calls.opening import get_call, open_call
from calls.selection import select_explanation
from calls.swap import swap_get, swap_open
from catalog.drafts import get_preview, preview_catalog
from catalog.history import get_edition, get_session
from catalog.release import get_release_result, release_catalog
from catalog.seed import seed_demo
from guide_support import GuideError, initialize, make_server
from media.intake import register_recording
from media.readback import get_recording
from playout.client import PlayoutClient
from review.readback import get_shift_copy
from review.seal import seal_shift_copy


SCHEMA = '''
CREATE TABLE IF NOT EXISTS recordings (
    id TEXT PRIMARY KEY, title TEXT NOT NULL, content TEXT NOT NULL,
    approved INTEGER NOT NULL DEFAULT 0 CHECK (approved IN (0, 1))
);
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY, opened INTEGER NOT NULL CHECK (opened IN (0, 1)), current_edition INTEGER
);
CREATE TABLE IF NOT EXISTS previews (
    id INTEGER PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id),
    base_edition INTEGER, entries TEXT NOT NULL, delta TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS editions (
    id INTEGER PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id),
    base_edition INTEGER, entries TEXT NOT NULL, confirmed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS releases (
    request_id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(id),
    preview_id INTEGER NOT NULL REFERENCES previews(id), edition_id INTEGER NOT NULL UNIQUE REFERENCES editions(id),
    status TEXT NOT NULL CHECK (status IN ('pending', 'confirmed')), result TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS release_in_progress ON releases(session_id) WHERE status = 'pending';
CREATE TABLE IF NOT EXISTS calls (
    id INTEGER PRIMARY KEY, open_request TEXT NOT NULL UNIQUE, session_id TEXT NOT NULL REFERENCES sessions(id),
    status TEXT NOT NULL CHECK (status IN ('opening', 'active', 'closing', 'closed')),
    open_result TEXT, play_cutoff INTEGER, selection_cutoff INTEGER
);
CREATE TABLE IF NOT EXISTS closes (
    request_id TEXT PRIMARY KEY, call_id INTEGER NOT NULL UNIQUE REFERENCES calls(id), result TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS selection_attempts (
    request_id TEXT PRIMARY KEY, call_id INTEGER NOT NULL REFERENCES calls(id), result TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS attempts_by_call ON selection_attempts(call_id);
CREATE TABLE IF NOT EXISTS selections (
    seq INTEGER PRIMARY KEY, request_id TEXT NOT NULL UNIQUE REFERENCES selection_attempts(request_id)
);
CREATE TABLE IF NOT EXISTS shift_copies (
    id INTEGER PRIMARY KEY, call_id INTEGER NOT NULL UNIQUE REFERENCES calls(id), snapshot TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS swaps (
    swap_id TEXT PRIMARY KEY, call_id INTEGER NOT NULL UNIQUE REFERENCES calls(id),
    open_request TEXT NOT NULL UNIQUE, digits TEXT NOT NULL, digit_a INTEGER NOT NULL,
    digit_b INTEGER NOT NULL, policy TEXT NOT NULL, registered INTEGER NOT NULL DEFAULT 0,
    plays TEXT
);
'''


def make_guide_server(db_path, playout_url, host='127.0.0.1', port=0):
    initialize(db_path, SCHEMA)
    site = PlayoutClient(playout_url)

    def media_get(db, recording_id):
        recording = get_recording(db, recording_id)
        if recording is None:
            raise GuideError(404, 'recording_not_found')
        return recording

    def edition_get(db, edition_id):
        return get_edition(db, edition_id)

    def call_select(db, call_id, turn_id, digit, request_id):
        return select_explanation(site, db, call_id, turn_id, digit, request_id)

    def call_selections(db, call_id):
        get_call(db, call_id)
        return list_selections(db, call_id)

    def review_get(db, call_id=None, shift_id=None):
        if (call_id is None) == (shift_id is None):
            raise GuideError(400, 'one_review_reference_required')
        if shift_id is not None:
            return get_shift_copy(db, shift_id)
        return seal_shift_copy(site, db, call_id)

    routes = {
        'seed_demo': partial(seed_demo, site),
        'media_register': register_recording,
        'media_get': media_get,
        'catalog_preview': preview_catalog,
        'catalog_preview_get': get_preview,
        'catalog_release': partial(release_catalog, site),
        'release_get': get_release_result,
        'session_get': get_session,
        'edition_get': edition_get,
        'call_open': partial(open_call, site),
        'call_get': get_call,
        'menu_get': partial(get_pending_prompts, site),
        'call_select': call_select,
        'selection_get': get_selection_result,
        'call_selections': call_selections,
        'call_close': partial(close_call, site),
        'close_get': get_close_result,
        'review_get': review_get,
        'swap_open': partial(swap_open, site),
        'swap_get': partial(swap_get, site),
    }
    return make_server(host, port, db_path, routes)


def main():
    parser = argparse.ArgumentParser(description='Telephone guide service')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--playout', default='http://127.0.0.1:8766')
    args = parser.parse_args()
    with make_guide_server(args.db, args.playout, port=args.port) as server:
        print(f'Guide listening on {server.server_address[0]}:{server.server_address[1]}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == '__main__':
    main()
