import json
import tempfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Event

from guide_support import Unavailable
from tests.support import SitePair, prompt_for


class SwapFixturePair(SitePair):
    def __init__(self, root):
        super().__init__(root)
        self.pauses = {}

    @contextmanager
    def pause_once(self, phase, operation, request_id=None):
        token = (phase, operation, request_id)
        reached, resume = pair = (Event(), Event())
        with self.lock:
            if token in self.pauses:
                raise ValueError("pause already armed")
            self.pauses[token] = pair
        try:
            yield reached
        finally:
            resume.set()
            with self.lock:
                if self.pauses.get(token) is pair:
                    del self.pauses[token]

    def _pause(self, phase, operation, payload):
        token = (phase, operation, payload.get("request_id"))
        with self.lock:
            pair = self.pauses.pop(token, None)
        if pair is None:
            return False
        reached, resume = pair
        reached.set()
        return not resume.wait(timeout=2)

    def _before(self, operation, payload):
        paused_out = self._pause("before", operation, payload)
        return super()._before(operation, payload) or paused_out

    def _after(self, operation, payload, result):
        paused_out = self._pause("after", operation, payload)
        return super()._after(operation, payload, result) or paused_out


def main():
    with tempfile.TemporaryDirectory() as directory, SwapFixturePair(directory) as pair:
        assert pair.guide("seed_demo")["status"] == "ready"
        call = pair.open("v1-listener")
        two, three = (prompt_for(call, key) for key in (2, 3))
        with ThreadPoolExecutor(max_workers=1) as workers:
            with pair.pause_once("after", "prompt_play", "v1-play-2") as reached:
                reply = workers.submit(pair.play, two, "v1-play-2")
                assert reached.wait(timeout=2), "play did not reach the response gate"
                receipt_two = pair.site("delivery_get", request_id="v1-play-2")
                assert receipt_two is not None and receipt_two["status"] == "played"
            assert reply.result(timeout=4) == receipt_two
        pair.drop_once("after", "prompt_play", "v1-play-3")
        try:
            pair.play(three, "v1-play-3")
        except Unavailable:
            pass
        else:
            raise AssertionError("expected the third-key reply to be dropped")
        pair.reopen()
        receipt_three = pair.site("delivery_get", request_id="v1-play-3")
        assert receipt_three is not None and receipt_three["status"] == "played"
        assert pair.play(three, "v1-play-3") == receipt_three

        first_press = pair.select(call, 2, "v1-original")
        pair.publish({2: "shards", 3: "fossil", 9: "old-map"}, "v1-catalogue-swap")
        old_presses = [pair.select(call, key, f"v1-after-{key}") for key in (2, 3)]
        other = pair.open("v1-next-listener")
        other_offers = [prompt_for(other, key)["recording_id"] for key in (2, 3)]
        actual = {
            "old_call_choices": [item["recording"]["recording_id"] for item in old_presses],
            "new_call_offers": other_offers,
        }
        expected = {"old_call_choices": ["fossil", "shards"], "new_call_offers": ["shards", "fossil"]}
        assert actual == expected, actual
        assert pair.select(call, 2, "v1-original") == first_press
        assert [item["source"]["play_seq"] for item in old_presses] == [receipt_two["seq"], receipt_three["seq"]]
        call_id = call["call_id"]
        assert pair.guide("call_close", call_id=call_id, request_id="v1-close")["status"] == "closed"
        shift = pair.guide("review_get", call_id=call_id)
        assert shift["plays"] == [receipt_two, receipt_three]
        assert shift["selections"] == [first_press, *old_presses]
        assert shift["differences"] == []
        assert pair.guide("review_get", shift_id=shift["shift_id"]) == shift
        print(json.dumps({"scenario": "v1_catalogue_swap_contrast", "expected": expected, "actual": actual,
                          "shift_play_sequences": [entry["seq"] for entry in shift["plays"]]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
