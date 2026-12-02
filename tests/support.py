import tempfile
import threading
import unittest
from pathlib import Path

from calls.http import make_guide_server
from guide_support import GuideError, json_request
from playout.http import make_playout_server


class SitePair:
    def __init__(self, root):
        self.root = Path(root)
        self.running = []
        self.drops = set()
        self.lock = threading.Lock()

    def drop_once(self, phase, operation, request_id):
        with self.lock:
            self.drops.add((phase, operation, request_id))

    def _take_drop(self, phase, operation, payload):
        token = (phase, operation, payload.get('request_id'))
        with self.lock:
            if token in self.drops:
                self.drops.remove(token)
                return True
        return False

    def _before(self, operation, payload):
        return self._take_drop('before', operation, payload)

    def _after(self, operation, payload, result):
        return self._take_drop('after', operation, payload)

    def _start(self, server):
        thread = threading.Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        try:
            thread.start()
        except BaseException:
            server.server_close()
            raise
        self.running.append((server, thread))
        host, port = server.server_address
        return f'http://{host}:{port}'

    def __enter__(self):
        try:
            self.site_url = self._start(make_playout_server(self.root / 'playout.sqlite', before=self._before, after=self._after))
            self.guide_url = self._start(make_guide_server(self.root / 'guide.sqlite', self.site_url))
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, exc_type, exc, traceback):
        while self.running:
            server, thread = self.running.pop()
            server.shutdown()
            server.server_close()
            thread.join()

    def reopen(self):
        self.__exit__(None, None, None)
        self.__enter__()

    def guide(self, operation, **payload):
        return json_request(self.guide_url, operation, payload)

    def site(self, operation, **payload):
        return json_request(self.site_url, operation, payload)

    def preview(self, entries):
        rows = [{'digit': key, 'recording_id': value} for key, value in entries.items()]
        return self.guide('catalog_preview', session_id='gallery', entries=rows)

    def release(self, preview, request_id):
        return self.guide('catalog_release', session_id='gallery', preview_id=preview['preview_id'], request_id=request_id)

    def publish(self, entries, request_id):
        result = self.release(self.preview(entries), request_id)
        if result['status'] != 'confirmed':
            raise AssertionError(result)
        return result

    def open(self, request_id):
        return self.guide('call_open', session_id='gallery', request_id=request_id)

    def menu(self, call):
        return self.guide('menu_get', call_id=call['call_id'], turn_id=call['turn_id'])

    def play(self, prompt, request_id=None):
        return self.site('prompt_play', turn_id=prompt['turn_id'], prompt_id=prompt['prompt_id'],
                         request_id=prompt['delivery_id'] if request_id is None else request_id)

    def select(self, call, digit, request_id):
        return self.guide('call_select', call_id=call['call_id'], turn_id=call['turn_id'], digit=digit, request_id=request_id)

    def plays(self, call):
        return self.site('turn_plays', turn_id=call['turn_id'])


def prompt_for(menu, digit):
    return next(prompt for prompt in menu['prompts'] if prompt['digit'] == digit)


class GuideTestCase(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.services = self.enterContext(SitePair(directory))
        self.seed = self.services.guide('seed_demo')
        self.assertEqual(self.seed['status'], 'ready')

    def failure(self, code, action, *args, **kwargs):
        with self.assertRaises(GuideError) as caught:
            action(*args, **kwargs)
        self.assertEqual(caught.exception.code, code)
        return caught.exception.status
