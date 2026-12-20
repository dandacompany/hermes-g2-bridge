"""Private Even Custom Agent listener and single-turn Bot Chat adapter."""
import asyncio
import hmac
import ipaddress
import json
import os
import re
import secrets
import socket
import socketserver
import sys
import threading
import time
import unicodedata
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, NamedTuple


class Route(NamedTuple):
    name: str
    profile: str


TAILSCALE_NETWORK = ipaddress.IPv4Network('100.64.0.0/10')
LIMIT = 16384
REQUEST_LOG_BYTES = 64 * 1024
_log_lock = threading.Lock()


class Invalid(ValueError):
    pass


class _PendingError(RuntimeError):
    pass


class _HeldError(RuntimeError):
    pass


class _UncertainError(RuntimeError):
    pass


class _RefusedError(RuntimeError):
    pass


def require(ok):
    if not ok:
        raise Invalid()


def validate_tailscale_ipv4(ip_text):
    require(isinstance(ip_text, str))
    try:
        addr = ipaddress.IPv4Address(ip_text)
    except ValueError as exc:
        raise Invalid() from exc
    require(str(addr) == ip_text and addr in TAILSCALE_NETWORK)
    return ip_text


def check_token(value):
    require(isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9_-]{43,128}', value) and len(set(value)) >= 12)


async def bot_chat_turn(client, endpoint, question):
    started = False

    def check(ok):
        if not ok:
            raise RuntimeError()

    try:
        desc = await client.rpc('runtime.describe')
        check(isinstance(desc, dict))
        epoch = desc['authority_epoch']
        check(desc['instance_id'] == endpoint.instance_id
              and desc['profile_id'] == endpoint.profile_id
              and type(epoch) is int and epoch > 0)

        listed = await client.rpc('session.list', title='Bot Chat', include_hidden=True)
        check(isinstance(listed, dict) and isinstance(listed.get('sessions'), list))
        row, = listed['sessions']
        check(isinstance(row, dict))
        sid = row['session_id']
        check(isinstance(row.get('id'), str) and bool(row['id'])
              and isinstance(sid, str) and bool(sid)
              and row['resolved_id'] == sid
              and row['root_title'] == 'Bot Chat'
              and row['source'] in ('gui', 'local'))

        view = await client.rpc('session.resume', session_id=sid, omit_messages=True)
        check(isinstance(view, dict))
        check(view['session_id'] == view['stored_session_id'] == sid
              and view['authority_epoch'] == epoch
              and bool(view['subscription_id'])
              and bool(view['replay_epoch'])
              and type(view['last_sequence']) is int
              and type(view['execution_generation']) is int)
        if view['prompts'] or view['open_requests'] or view.get('pending_connection'):
            raise _PendingError('Check Hermes Desktop for a pending approval or question.')
        if view['queue_held']:
            raise _HeldError('Not sent: Bot Chat queue is held.')
        check(not (view['pending'] or view['running']))

        input_id = secrets.token_hex(16)
        started = True
        ack = await client.rpc('prompt.submit', session_id=sid, input_id=input_id, text=question)
        check(isinstance(ack, dict))
        ref = {'profile_id': endpoint.profile_id, 'session_id': sid}
        admission = ack['admission_id']
        check(isinstance(admission, str) and bool(admission)
              and ack['ref'] == ref
              and ack['authority_epoch'] == epoch
              and ack['status'] in ('queued', 'started', 'terminal')
              and 'sequence' in ack)

        while True:
            frame = await client.events.get()
            if isinstance(frame, BaseException) or not isinstance(frame, dict):
                raise _UncertainError('Delivery uncertain. Check Bot Chat before retrying.')
            if frame.get('method') != 'event':
                continue
            e = frame.get('params')
            if not isinstance(e, dict):
                continue
            if e.get('session_id') != sid:
                continue
            if e.get('type') == 'session.replay_gap':
                raise _UncertainError('Delivery uncertain. Check Bot Chat before retrying.')
            seq = e.get('seq', 0)
            if (e.get('admission_id') != admission
                    or e.get('authority_epoch') != epoch
                    or e.get('replay_epoch') != view['replay_epoch']
                    or type(seq) is not int or seq <= view['last_sequence']):
                continue
            if e.get('type') in ('approval.request', 'clarify.request'):
                raise _PendingError('Check Hermes Desktop for a pending approval or question.')
            if e.get('type') != 'message.complete':
                continue
            result = e['payload']
            generation = e['execution_generation']
            check(isinstance(result, dict)
                  and type(generation) is int and generation > view['execution_generation']
                  and result['admission_id'] == admission
                  and result['status'] == 'complete'
                  and result['outcome'] == 'completed'
                  and not result.get('unsaved')
                  and isinstance(result['text'], str) and bool(result['text'].strip()))
            terminal = await client.rpc('prompt.receipt', session_id=sid,
                                        admission_id=admission, include_result=True)
            check(isinstance(terminal, dict) and isinstance(terminal.get('result'), dict))
            saved = terminal['result']
            check(saved.get('final_response') == result['text']
                  and not saved.get('failed')
                  and not saved.get('interrupted')
                  and not saved.get('error')
                  and saved.get('completed', True) is True
                  and not saved.get('partial'))
            check(terminal['ref'] == ref
                  and terminal['admission_id'] == admission
                  and terminal['sequence'] == ack['sequence']
                  and terminal['authority_epoch'] == epoch
                  and terminal['execution_generation'] == generation
                  and terminal['status'] == 'terminal'
                  and terminal['outcome'] == 'completed')
            return result['text']
    except (_PendingError, _HeldError, _UncertainError):
        raise
    except Exception:
        if started:
            raise _UncertainError('Delivery uncertain. Check Bot Chat before retrying.') from None
        raise _RefusedError('Not sent: Bot Chat is unavailable or busy.') from None


def unpack(data):
    def unique(pairs):
        obj = dict(pairs)
        require(len(pairs) == len(obj))
        return obj
    return json.loads(data.decode('utf-8'), object_pairs_hook=unique)


def display(text, secrets_list):
    require(isinstance(text, str))
    text = re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]', '', text)
    text = text.replace('\r\n', '\n').replace('\r', '\n')
    text = ''.join(c if c in '\t\n' or not unicodedata.category(c).startswith('C') else ' ' for c in text)
    for secret in secrets_list:
        text = text.replace(secret, '[redacted]')
    text = re.sub(r'(?i)\bBearer[ \t]+[A-Za-z0-9._~+/=-]+', 'Bearer [redacted]', text)
    require(text.strip())
    return text


@contextmanager
def deadline(sock, seconds):
    def expire():
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
    end = time.monotonic() + seconds
    timer = threading.Timer(seconds, expire)
    timer.daemon = True
    timer.start()
    try:
        yield
        if time.monotonic() >= end:
            raise TimeoutError()
    finally:
        timer.cancel()


def _append_request(root, line):
    folder = root / 'data' / 'hermes-g2-bridge'
    path = folder / 'requests.jsonl'
    with _log_lock:
        if any(is_link(p) for p in (root, root / 'data', folder, path)):
            return
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        if path.exists():
            if not path.is_file() or path.stat().st_nlink != 1:
                return
            if path.stat().st_size + len(line) > REQUEST_LOG_BYTES:
                path.replace(folder / 'requests.jsonl.1')
        flags = os.O_APPEND | os.O_CREAT | os.O_WRONLY | getattr(os, 'O_NOFOLLOW', 0)
        with os.fdopen(os.open(path, flags, 0o600), 'ab') as out:
            out.write(line)


class Handler(socketserver.StreamRequestHandler):
    server: "Server"

    def _record(self, status):
        try:
            row = dict(time=self.request_time, kind=self.kind, alias=self.alias, auth=self.auth,
                       status=status, elapsed_ms=(time.monotonic_ns() - self.started_ns) // 1_000_000)
            _append_request(self.server.log_root, (json.dumps(row) + '\n').encode())
        except Exception:
            # Diagnostics must never change a response or expose an exception.
            pass

    def handle(self):
        self.started_ns = time.monotonic_ns()
        self.request_time = datetime.now(timezone.utc).isoformat(timespec='microseconds')
        self.kind, self.alias, self.auth = 'unknown', '-', 'unchecked'
        try:
            with deadline(self.connection, 5):
                entry, question = self.read_request()
            if entry is None:
                status, obj = 401, {}
            elif question is None:
                status, obj = 200, {'object': 'list', 'data': [{'id': 'openclaw'}]}
            else:
                route = entry[0]
                lock = self.server.fleet_locks.get(route.name)
                if lock is None:
                    status, obj = 401, {}
                elif not lock.acquire(blocking=False):
                    status, obj = 409, {}
                else:
                    try:
                        require(not self.server.stopped.is_set())
                        self._record('processing')
                        content = display(
                            self.server.fleet_runner(route, question, self.server.secrets),
                            self.server.secrets,
                        )
                        status, obj = 200, {'choices': [{'message': {'content': content}}]}
                    except Exception:
                        status, obj = 502, {}
                    finally:
                        lock.release()
        except Exception:
            status, obj = 400, {}
        self._record(status)
        raw = json.dumps(obj, ensure_ascii=False).encode()
        self.wfile.write(f'HTTP/1.1 {status} Response\r\nContent-Type: application/json\r\n'
                         f'Content-Length: {len(raw)}\r\nConnection: close\r\n\r\n'.encode() + raw)

    def read_request(self):
        line = self.rfile.readline(256)
        if line.startswith(b'GET '):
            self.kind = 'GET'
        elif line.startswith(b'POST '):
            self.kind = 'POST'
        route_hit = self.server.path_routes.get(line)
        require(route_hit is not None)
        target_entry, is_post = route_hit
        self.alias = target_entry[0].name
        headers = {}
        count = 0
        while True:
            field = self.rfile.readline(2049)
            count += len(field)
            require(len(field) <= 2048 and count <= 8192)
            if field == b'\r\n':
                break
            match = re.fullmatch(rb'([a-zA-Z0-9-]+): *([ -~]*)\r\n', field)
            if not match:
                raise Invalid()
            name, val = (s.decode() for s in match.groups())
            name = name.lower()
            require(name not in headers)
            headers[name] = val.strip()
        token = headers.get('authorization', '')
        if not hmac.compare_digest('Bearer ' + target_entry[1], token):
            self.auth = 'failed'
            return None, None
        self.auth = 'ok'
        require(set(headers) <= {'authorization', 'host', 'connection', 'accept', 'user-agent',
                                 'accept-encoding', 'accept-language', 'cache-control', 'x-forwarded-for',
                                 'x-forwarded-proto', 'x-forwarded-host', 'tailscale-user-login',
                                 'tailscale-user-name', 'tailscale-user-profile-pic',
                                 'tailscale-headers-info', 'content-length', 'content-type', 'x-openclaw-agent-id'})
        require(headers.get('host') and headers.get('x-openclaw-agent-id', 'main') == 'main')
        if not is_post:
            require(headers.get('content-length', '0') == '0')
            return target_entry, None
        require(headers.get('x-openclaw-agent-id') == 'main' and
                re.fullmatch(r'application/json(?: *; *charset *= *(?:utf-8|"utf-8"))?',
                             headers.get('content-type', ''), re.IGNORECASE))
        size = headers.get('content-length', '')
        require(re.fullmatch('[1-9][0-9]{0,4}', size) and int(size) <= LIMIT)
        raw = self.rfile.read(int(size))
        require(len(raw) == int(size))
        obj = unpack(raw)
        require(isinstance(obj, dict) and set(obj) <= {'model', 'stream', 'messages'} and
                obj['model'] == 'openclaw' and obj.get('stream', False) is False)
        msg, = obj['messages']
        require(set(msg) == {'role', 'content'} and msg['role'] == 'user')
        question = msg['content']
        require(isinstance(question, str) and question.strip() and len(question.encode()) <= LIMIT)
        require(not any(secret in question for secret in self.server.credentials))
        require(not re.search(r'(?ai)\bBearer\s+[A-Za-z0-9._~+/=-]+', question))
        return target_entry, question


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = sys.platform != 'win32'
    daemon_threads = True

    stopped: threading.Event
    log_root: Path
    path_routes: dict
    fleet_locks: dict
    fleet_runner: Callable
    credentials: frozenset
    secrets: list

    def server_bind(self):
        if sys.platform == 'win32':
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def handle_error(self, request, client_address):
        pass


def make_server(host, port, entries, fleet_runner):
    require(callable(fleet_runner) and len(entries) >= 1)
    require(host == '127.0.0.1' or validate_tailscale_ipv4(host) == host)
    require(len({tok for _, tok in entries}) == 1)
    server = Server((host, port), Handler)
    server.stopped = threading.Event()
    server.path_routes = {}
    for entry in entries:
        prefix = b'/' + entry[0].name.lower().encode('ascii')
        server.path_routes[b'GET ' + prefix + b'/v1/models HTTP/1.1\r\n'] = (entry, False)
        server.path_routes[b'POST ' + prefix + b'/v1/chat/completions HTTP/1.1\r\n'] = (entry, True)
    server.fleet_locks = {route.name: threading.Lock() for route, _ in entries}
    server.fleet_runner = fleet_runner
    server.credentials = frozenset(tok for _, tok in entries)
    server.secrets = sorted({tok for _, tok in entries}, key=len, reverse=True)
    return server


def is_link(path):
    return path.is_symlink() or getattr(path, 'is_junction', lambda: False)()


def same_profile_path(profile_id, home, path_type=Path):
    return isinstance(profile_id, str) and bool(profile_id) and path_type(profile_id) == path_type(home)


def profiles(root):
    require(root.is_dir() and not is_link(root))
    result = {}
    cfg = root / 'config.yaml'
    if cfg.is_file() and not is_link(cfg):
        result['default'] = root
    parent = root / 'profiles'
    if parent.is_dir() and not is_link(parent):
        for entry in sorted(parent.iterdir()):
            ecfg = entry / 'config.yaml'
            if (entry.name != 'default' and re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}', entry.name)
                    and not is_link(entry) and entry.is_dir() and ecfg.is_file() and not is_link(ecfg)):
                result[entry.name] = entry
    return result


def send_to_bot(home, question):
    from agent.runtime_scope import bind_profile_scope
    from hermes_cli.gateway_client import connect_gateway
    from hermes_cli.gateway_runtime import discover_gateway_endpoint

    async def submit():
        discovery = discover_gateway_endpoint(home)
        if discovery.state != 'ready' or discovery.endpoint is None:
            raise _RefusedError('No ready gateway for this profile.')
        require(same_profile_path(discovery.endpoint.profile_id, home))
        async with connect_gateway(endpoint=discovery.endpoint) as client:
            return await bot_chat_turn(client, discovery.endpoint, question)

    with bind_profile_scope(home, hydrate_secrets=False):
        try:
            return asyncio.run(submit())
        except (_PendingError, _HeldError, _UncertainError, _RefusedError) as notice:
            return str(notice)


class Bridge:
    def __init__(self, root, token_provider, runner=None):
        require(root.is_dir() and not is_link(root))
        self.root = root
        self.token_provider = token_provider
        self.runner = runner or self._run
        self.lock = threading.RLock()
        self.server = None
        self.routes = {}
        self.host = '127.0.0.1'
        self.port = 18790

    def _run(self, route, question, secrets_list):
        home = profiles(self.root)[route.profile]
        return send_to_bot(home, question)

    def token(self):
        require(callable(self.token_provider))
        token = self.token_provider()
        check_token(token)
        return token

    def status(self):
        with self.lock:
            try:
                current = self.token()
            except (ValueError, RuntimeError):
                current = None
            ready = current is not None
            if self.server and current not in self.server.credentials:
                self.stop()
            return dict(running=self.server is not None, host=self.host, port=self.port,
                        profiles=list(profiles(self.root)), routes=self.routes.copy(), configured=ready)

    def start(self, host, port, routes):
        with self.lock:
            require(self.server is None and type(port) is int and (port == 0 or 1024 <= port <= 65535))
            require(isinstance(routes, dict) and routes)
            available = profiles(self.root)
            require(all(isinstance(alias, str) and re.fullmatch('[a-z0-9][a-z0-9_-]{0,63}', alias)
                        and isinstance(profile, str) and profile in available
                        for alias, profile in routes.items()))
            require(len(set(routes.values())) == len(routes))
            token = self.token()
            entries = [(Route(alias, profile), token) for alias, profile in routes.items()]
            server = make_server(host, port, entries, self.runner)
            server.log_root = self.root
            try:
                threading.Thread(target=server.serve_forever, args=(0.1,), daemon=True).start()
            except Exception:
                server.server_close()
                raise
            self.server = server
            self.routes = routes.copy()
            self.host, self.port = server.server_address

    def stop(self):
        with self.lock:
            if self.server is not None:
                self.server.stopped.set()
                self.server.shutdown()
                self.server.server_close()
                self.server = None
