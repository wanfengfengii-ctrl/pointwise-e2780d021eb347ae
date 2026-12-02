import argparse
from contextlib import contextmanager
from pathlib import Path
from threading import Thread

from calls.http import make_guide_server
from playout.http import make_playout_server


@contextmanager
def open_playout(path):
    with make_playout_server(path) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        try:
            host, port = server.server_address
            yield f"http://{host}:{port}"
        finally:
            server.shutdown()
            thread.join()


def add_health_route(server, playout_url):
    class ReadyHandler(server.RequestHandlerClass):
        def do_GET(self):
            if self.path != "/health":
                self.send_json(404, {"error": "unknown_operation"})
                return
            self.send_json(200, {"status": "ready", "playout_url": playout_url})

    server.RequestHandlerClass = ReadyHandler


def main():
    parser = argparse.ArgumentParser(description="Start the telephone guide and its playout service")
    parser.add_argument("--host", choices=["127.0.0.1"], default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--state", type=Path, default=Path(".pointwise-state"))
    args = parser.parse_args()
    args.state.mkdir(parents=True, exist_ok=True)
    with open_playout(args.state / "playout.sqlite") as playout_url:
        with make_guide_server(args.state / "guide.sqlite", playout_url, host=args.host, port=args.port) as guide:
            add_health_route(guide, playout_url)
            host, port = guide.server_address
            print(f"http://{host}:{port}", flush=True)
            try:
                guide.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()
