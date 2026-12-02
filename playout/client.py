from guide_support import json_request


class PlayoutClient:
    def __init__(self, base_url):
        self.base_url = base_url

    def _request(self, operation, **values):
        return json_request(self.base_url, operation, values)

    def queue_menu(self, session_id, turn_id, edition_id):
        return self._request('queue_menu', session_id=session_id, turn_id=turn_id, edition_id=edition_id)

    def play_prompt(self, turn_id, prompt_id, request_id):
        return self._request('prompt_play', turn_id=turn_id, prompt_id=prompt_id, request_id=request_id)

    def get_delivery_result(self, request_id):
        return self._request('delivery_get', request_id=request_id)

    def get_first_play(self, turn_id, digit):
        return self._request('first_play', turn_id=turn_id, digit=digit)

    def install_edition(self, session_id, request_id, base_edition, edition_id, entries):
        return self._request(
            'install_edition', session_id=session_id, request_id=request_id,
            base_edition=base_edition, edition_id=edition_id, entries=entries,
        )

    def get_install_result(self, request_id):
        return self._request('install_get', request_id=request_id)

    def stop_turn(self, turn_id, request_id):
        return self._request('stop_turn', turn_id=turn_id, request_id=request_id)

    def list_turn_plays(self, turn_id, cutoff=None):
        return self._request('turn_plays', turn_id=turn_id, cutoff=cutoff)

    def register_swap(self, swap_id, call_id, turn_id, digits, entries):
        return self._request(
            'swap_register', swap_id=swap_id, call_id=call_id, turn_id=turn_id,
            digits=digits, entries=entries,
        )

    def swap_play(self, swap_id, digit, request_id):
        return self._request('swap_play', swap_id=swap_id, digit=digit, request_id=request_id)

    def swap_state(self, swap_id):
        return self._request('swap_state', swap_id=swap_id)
