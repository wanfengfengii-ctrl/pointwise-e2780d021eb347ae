import argparse

from guide_support import initialize, make_server
from playout.emit import play_prompt
from playout.install import get_install_result, get_installed_edition, install_edition
from playout.queue import queue_menu
from playout.receipts import get_delivery_result, get_first_play, list_turn_plays
from playout.rounds import get_playout_turn, stop_turn
from playout.swap import register_swap, swap_play, swap_state


SCHEMA = '''
CREATE TABLE IF NOT EXISTS installed_sessions (
    session_id TEXT PRIMARY KEY, edition_id INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS installed_keys (
    session_id TEXT NOT NULL REFERENCES installed_sessions(session_id), digit INTEGER NOT NULL CHECK (digit BETWEEN 0 AND 9),
    generation INTEGER NOT NULL, recording_id TEXT NOT NULL, title TEXT NOT NULL, PRIMARY KEY (session_id, digit)
);
CREATE TABLE IF NOT EXISTS installations (
    request_id TEXT PRIMARY KEY, arguments TEXT NOT NULL, result TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS playout_turns (
    id INTEGER PRIMARY KEY, session_id TEXT NOT NULL REFERENCES installed_sessions(session_id),
    stopped_by TEXT UNIQUE, cutoff INTEGER
);
CREATE TABLE IF NOT EXISTS prompts (
    id INTEGER PRIMARY KEY, turn_id INTEGER NOT NULL REFERENCES playout_turns(id), digit INTEGER NOT NULL,
    edition_id INTEGER NOT NULL, generation INTEGER NOT NULL, recording_id TEXT NOT NULL, text TEXT NOT NULL,
    UNIQUE (turn_id, digit, edition_id)
);
CREATE TABLE IF NOT EXISTS plays (
    seq INTEGER PRIMARY KEY, request_id TEXT NOT NULL UNIQUE, turn_id INTEGER NOT NULL REFERENCES playout_turns(id),
    digit INTEGER NOT NULL, prompt_id INTEGER NOT NULL REFERENCES prompts(id), edition_id INTEGER NOT NULL,
    recording_id TEXT NOT NULL, text TEXT NOT NULL, first_seq INTEGER REFERENCES plays(seq)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_first_play ON plays(turn_id, digit) WHERE first_seq IS NULL;
CREATE INDEX IF NOT EXISTS plays_in_turn ON plays(turn_id, seq);
CREATE TABLE IF NOT EXISTS deliveries (
    request_id TEXT PRIMARY KEY, result TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS swaps (
    swap_id TEXT PRIMARY KEY, call_id INTEGER NOT NULL UNIQUE, turn_id INTEGER NOT NULL REFERENCES playout_turns(id),
    digits TEXT NOT NULL, entries TEXT NOT NULL, arguments TEXT NOT NULL, receipt TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS swap_deliveries (
    request_id TEXT PRIMARY KEY, swap_id TEXT NOT NULL REFERENCES swaps(swap_id),
    digit INTEGER NOT NULL, play_seq INTEGER NOT NULL UNIQUE REFERENCES plays(seq)
);
'''


def make_playout_server(db_path, host='127.0.0.1', port=0, *, before=None, after=None):
    initialize(db_path, SCHEMA)

    def first_play(db, turn_id, digit):
        get_playout_turn(db, turn_id)
        return get_first_play(db, turn_id, digit)

    def turn_plays(db, turn_id, cutoff=None):
        get_playout_turn(db, turn_id)
        return list_turn_plays(db, turn_id, cutoff)

    routes = {
        'queue_menu': queue_menu,
        'prompt_play': play_prompt,
        'delivery_get': get_delivery_result,
        'first_play': first_play,
        'install_edition': install_edition,
        'install_get': get_install_result,
        'installed_get': get_installed_edition,
        'stop_turn': stop_turn,
        'turn_plays': turn_plays,
        'swap_register': register_swap,
        'swap_play': swap_play,
        'swap_state': swap_state,
    }
    return make_server(host, port, db_path, routes, before=before, after=after)


def main():
    parser = argparse.ArgumentParser(description='Telephone guide playout service')
    parser.add_argument('--db', required=True)
    parser.add_argument('--port', type=int, default=8766)
    args = parser.parse_args()
    with make_playout_server(args.db, port=args.port) as server:
        print(f'Playout listening on {server.server_address[0]}:{server.server_address[1]}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            return


if __name__ == '__main__':
    main()
