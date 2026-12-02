import http.client
import inspect
import json
import sqlite3
from contextlib import closing, contextmanager
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.request import ProxyHandler, Request, build_opener


class GuideError(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status = status
        self.code = code


class Unavailable(Exception):
    pass


class Accepted:
    """Wrap a response body that must be delivered with HTTP 202."""

    __slots__ = ('value',)

    def __init__(self, value):
        self.value = value


def identifier(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 128:
        raise GuideError(400, 'invalid_identifier')
    return value


def integer(value, minimum=1):
    if type(value) is not int or not minimum <= value <= 2**63 - 1:
        raise GuideError(400, 'invalid_number')
    return value


def digit(value):
    if type(value) is not int or not 0 <= value <= 9:
        raise GuideError(400, 'invalid_digit')
    return value


def text(value):
    if not isinstance(value, str) or not value.strip():
        raise GuideError(400, 'empty_text')
    try:
        value.encode('utf-8')
    except UnicodeError as exc:
        raise GuideError(400, 'invalid_text') from exc
    return value


def dumps(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)


def connect(path):
    db = sqlite3.connect(path, timeout=5, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute('PRAGMA foreign_keys = ON')
    return db


@contextmanager
def atomic(db):
    if db.in_transaction:
        yield
        return
    db.execute('BEGIN IMMEDIATE')
    try:
        yield
        db.commit()
    except BaseException:
        db.rollback()
        raise


def initialize(path, schema):
    with closing(connect(path)) as db:
        db.executescript(schema)


def json_request(base, operation, payload, timeout=3):
    url = f'{base.rstrip("/")}/{operation}'
    request = Request(url, data=dumps(payload).encode('utf-8'), headers={'Content-Type': 'application/json'})
    opener = build_opener(ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as response:
            return json.load(response)
    except HTTPError as exc:
        with closing(exc):
            try:
                body = json.load(exc)
            except (ValueError, OSError, http.client.HTTPException) as invalid:
                raise Unavailable(operation) from invalid
        if 400 <= exc.code < 500 and isinstance(body, dict) and isinstance(body.get('error'), str):
            raise GuideError(exc.code, body['error']) from exc
        raise Unavailable(operation) from exc
    except (URLError, OSError, http.client.HTTPException, ValueError) as exc:
        raise Unavailable(operation) from exc


def make_server(host, port, path, routes, *, before=None, after=None):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def send_json(self, status, value):
            body = dumps(value).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                return

        def do_POST(self):
            operation = self.path.removeprefix('/')
            route = routes.get(operation)
            if route is None:
                self.send_json(404, {'error': 'unknown_operation'})
                return
            try:
                self.handle_operation(operation, route)
            except GuideError as exc:
                self.send_json(exc.status, {'error': exc.code})
            except Unavailable:
                self.send_json(503, {'error': 'playout_unavailable'})

        def handle_operation(self, operation, route):
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 < length <= 65536:
                    raise ValueError
                payload = json.loads(self.rfile.read(length))
            except ValueError as exc:
                raise GuideError(400, 'invalid_json') from exc
            if not isinstance(payload, dict):
                raise GuideError(400, 'object_required')
            if before is not None and before(operation, payload):
                self.close_connection = True
                return
            with closing(connect(path)) as db:
                action = partial(route, db)
                try:
                    arguments = inspect.signature(action).bind(**payload)
                except TypeError as exc:
                    raise GuideError(400, 'invalid_arguments') from exc
                result = action(*arguments.args, **arguments.kwargs)
            if after is not None and after(operation, payload, result):
                self.close_connection = True
                return
            if isinstance(result, Accepted):
                result = result.value
                status = 202
            else:
                status = 200
            self.send_json(status, result)

    return ThreadingHTTPServer((host, port), Handler)
