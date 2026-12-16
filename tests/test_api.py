import http.client
import json
import os
import secrets
import socket
import sys
import tempfile
import unittest
from contextlib import asynccontextmanager, nullcontext
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from dashboard import plugin_api as api


def _get_models(port, path, token=None):
    conn = http.client.HTTPConnection('127.0.0.1', port, timeout=5)
    try:
        conn.putrequest('GET', path, skip_accept_encoding=True)
        if token is not None:
            conn.putheader('Authorization', 'Bearer ' + token)
        conn.endheaders()
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, json.loads(raw.decode('utf-8')) if raw else {}
    finally:
        conn.close()


def _write_settings(root, payload):
    folder = root / 'data' / api.NAME
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / 'settings.json'
    if isinstance(payload, str):
        path.write_text(payload, encoding='utf-8')
    else:
        path.write_text(json.dumps(payload), encoding='utf-8')
    return path


class ControlTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(self._cleanup_service)

    def _cleanup_service(self):
        with api.lock:
            if api.service is not None:
                api.service.stop()
                api.service = None

    def _make_app(self, *, host_events=None, prefix=''):
        if host_events is None:
            app = FastAPI()
        else:
            @asynccontextmanager
            async def host_lifespan(_app):
                host_events.append('startup')
                try:
                    yield
                finally:
                    host_events.append('shutdown')
            app = FastAPI(lifespan=host_lifespan)
        app.include_router(api.router, prefix=prefix)
        return app

    def test_controls(self):
        app = self._make_app()
        key = secrets.token_urlsafe(32)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / 'config.yaml').touch()
            with (patch.object(api, 'owner_root', return_value=root),
                  patch.object(api, 'bridge_key', return_value=key),
                  patch.object(api, 'still_enabled', return_value=True),
                  patch.object(api, 'profile_scope', side_effect=lambda _r: nullcontext()),
                  TestClient(app) as client):
                self.assertFalse(client.get('/status').json()['running'])
                folder = root / 'data' / api.NAME
                folder.mkdir(parents=True)
                (folder / 'settings.new').touch()
                body = dict(host='127.0.0.1', port=0, routes={'first': 'default'})
                self.assertEqual(client.post('/start', json={**body, 'host': '0.0.0.0'}).status_code, 400)
                try:
                    active = client.post('/start', json=body)
                    self.assertTrue(active.json()['running'])
                    self.assertNotIn(key, active.text)
                    self.assertEqual(client.post('/start', json=body).status_code, 409)
                finally:
                    self.assertFalse(client.post('/stop').json()['running'])
                self.assertEqual(client.get('/status').json()['routes'], body['routes'])

    def test_on_persists_and_restores_on_restart_without_status_get_then_off_stays_off(self):
        key = secrets.token_urlsafe(32)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / 'config.yaml').touch()
            scope_calls = []

            def fake_scope(target_root):
                scope_calls.append(target_root)
                return nullcontext()

            with (patch.object(api, 'owner_root', return_value=root),
                  patch.object(api, 'bridge_key', return_value=key),
                  patch.object(api, 'still_enabled', return_value=True),
                  patch.object(api, 'profile_scope', side_effect=fake_scope)):
                # First run: start ON on ephemeral loopback port.
                with TestClient(self._make_app()) as client:
                    res = client.post(
                        '/start',
                        json=dict(host='127.0.0.1', port=0, routes={'first': 'default'}),
                    )
                    self.assertEqual(res.status_code, 200)
                    data = res.json()
                    self.assertTrue(data['running'])
                    port = data['port']
                    self.assertGreaterEqual(port, 1024)

                    saved_raw = (root / 'data' / api.NAME / 'settings.json').read_text(encoding='utf-8')
                    self.assertNotIn(key, saved_raw)
                    saved = json.loads(saved_raw)
                    self.assertEqual(
                        saved,
                        dict(host='127.0.0.1', port=port, routes={'first': 'default'}, enabled=True),
                    )

                # Shutdown must close the listener socket cleanly.
                with self.assertRaises(OSError):
                    _get_models(port, '/first/v1/models', key)

                # Restart: restored via merged host + router lifespan with NO page open or GET /status call.
                scope_calls.clear()
                host_events = []
                prefix = f'/api/plugins/{api.NAME}'
                with TestClient(self._make_app(host_events=host_events, prefix=prefix)) as client:
                    self.assertEqual(host_events, ['startup'])
                    self.assertEqual(scope_calls, [root])
                    self.assertEqual(_get_models(port, '/first/v1/models')[0], 401)
                    code, payload = _get_models(port, '/first/v1/models', key)
                    self.assertEqual(code, 200)
                    self.assertEqual(payload, {'object': 'list', 'data': [{'id': 'openclaw'}]})

                    # No duplicate listener on repeated restore or start.
                    srv_before = api.service.server
                    api.restore()
                    self.assertIs(api.service.server, srv_before)
                    self.assertEqual(
                        client.post(
                            prefix + '/start',
                            json=dict(host='127.0.0.1', port=port, routes={'first': 'default'}),
                        ).status_code,
                        409,
                    )

                    # Turn OFF explicitly and confirm settings persisted as OFF.
                    stopped = client.post(prefix + '/stop')
                    self.assertEqual(stopped.status_code, 200)
                    self.assertFalse(stopped.json()['running'])
                    saved_off = json.loads(
                        (root / 'data' / api.NAME / 'settings.json').read_text(encoding='utf-8')
                    )
                    self.assertEqual(
                        saved_off,
                        dict(host='127.0.0.1', port=port, routes={'first': 'default'}, enabled=False),
                    )
                self.assertEqual(host_events, ['startup', 'shutdown'])

                # Restart after OFF: must remain OFF while retaining previous selection.
                with TestClient(self._make_app()) as client:
                    with self.assertRaises(OSError):
                        _get_models(port, '/first/v1/models', key)
                    st = client.get('/status').json()
                    self.assertFalse(st['running'])
                    self.assertEqual(st['host'], '127.0.0.1')
                    self.assertEqual(st['port'], port)
                    self.assertEqual(st['routes'], {'first': 'default'})

    def test_first_run_legacy_and_corrupted_settings_stay_off(self):
        key = secrets.token_urlsafe(32)
        cases = (
            ('missing', None),
            ('legacy-0.1.0', dict(host='127.0.0.1', port=18790, routes={'first': 'default'})),
            ('broken-json', '{not-json'),
            ('wrong-enabled-type', dict(host='127.0.0.1', port=18790, routes={'first': 'default'}, enabled='true')),
            ('extra-field', dict(host='127.0.0.1', port=18790, routes={'first': 'default'}, enabled=True, extra=1)),
            ('ephemeral-port-zero', dict(host='127.0.0.1', port=0, routes={'first': 'default'}, enabled=True)),
        )
        for label, payload in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp).resolve()
                (root / 'config.yaml').touch()
                if payload is not None:
                    _write_settings(root, payload)
                with (patch.object(api, 'owner_root', return_value=root),
                      patch.object(api, 'bridge_key', return_value=key),
                      patch.object(api, 'still_enabled', return_value=True),
                      patch.object(api, 'profile_scope', side_effect=lambda _r: nullcontext()),
                      TestClient(self._make_app()) as client):
                    st = client.get('/status').json()
                    self.assertFalse(st['running'])
                    if label == 'legacy-0.1.0':
                        self.assertEqual(st['routes'], {'first': 'default'})

        # Symlinked settings.json must also stay OFF and never block startup.
        with self.subTest(case='symlink-settings'), tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            root = base / 'hermes'
            root.mkdir()
            (root / 'config.yaml').touch()
            outside = base / 'outside.json'
            outside.write_text(
                json.dumps(dict(host='127.0.0.1', port=18790, routes={'first': 'default'}, enabled=True)),
                encoding='utf-8',
            )
            folder = root / 'data' / api.NAME
            folder.mkdir(parents=True)
            linked = True
            try:
                os.symlink(outside, folder / 'settings.json')
            except OSError:
                if sys.platform != 'win32':
                    raise
                linked = False
            if linked:
                with (patch.object(api, 'owner_root', return_value=root),
                      patch.object(api, 'bridge_key', return_value=key),
                      patch.object(api, 'still_enabled', return_value=True),
                      patch.object(api, 'profile_scope', side_effect=lambda _r: nullcontext()),
                      TestClient(self._make_app()) as client):
                    self.assertFalse(client.get('/status').json()['running'])

    def test_save_settings_replace_failure_cleans_temp_and_keeps_existing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            folder = root / 'data' / api.NAME
            api.save_settings(root, '127.0.0.1', 18790, {'first': 'default'}, True)
            with patch.object(Path, 'replace', side_effect=PermissionError('locked')):
                with self.assertRaises(PermissionError):
                    api.save_settings(root, '127.0.0.1', 18791, {'first': 'default'}, False)
            self.assertEqual(sorted(p.name for p in folder.iterdir()), ['settings.json'])
            saved = json.loads((folder / 'settings.json').read_text(encoding='utf-8'))
            self.assertEqual(saved['port'], 18790)
            self.assertTrue(saved['enabled'])

    def test_restore_respects_policy_and_never_blocks_host_startup(self):
        key = secrets.token_urlsafe(32)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / 'config.yaml').touch()

            # Plugin disabled -> stays OFF.
            _write_settings(root, dict(host='127.0.0.1', port=18790, routes={'first': 'default'}, enabled=True))
            with (patch.object(api, 'owner_root', return_value=root),
                  patch.object(api, 'bridge_key', return_value=key),
                  patch.object(api, 'still_enabled', return_value=False),
                  patch.object(api, 'profile_scope', side_effect=lambda _r: nullcontext()),
                  TestClient(self._make_app()) as client):
                self.assertFalse(client.get('/status').json()['running'])

            # Missing/invalid token -> stays OFF without failing startup.
            with (patch.object(api, 'owner_root', return_value=root),
                  patch.object(api, 'bridge_key', return_value=''),
                  patch.object(api, 'still_enabled', return_value=True),
                  patch.object(api, 'profile_scope', side_effect=lambda _r: nullcontext()),
                  TestClient(self._make_app()) as client):
                self.assertFalse(client.get('/status').json()['running'])

            # Public bind in saved settings -> refused, stays OFF.
            _write_settings(root, dict(host='0.0.0.0', port=18790, routes={'first': 'default'}, enabled=True))
            with (patch.object(api, 'owner_root', return_value=root),
                  patch.object(api, 'bridge_key', return_value=key),
                  patch.object(api, 'still_enabled', return_value=True),
                  patch.object(api, 'profile_scope', side_effect=lambda _r: nullcontext()),
                  TestClient(self._make_app()) as client):
                self.assertFalse(client.get('/status').json()['running'])

            # Non-owner profile -> owner_root raises 403, host startup unaffected, profile_scope skipped.
            scope_entered = []
            _write_settings(root, dict(host='127.0.0.1', port=18790, routes={'first': 'default'}, enabled=True))
            with (patch.object(api, 'owner_root', side_effect=HTTPException(403, 'Not owner')),
                  patch.object(api, 'bridge_key', return_value=key),
                  patch.object(api, 'still_enabled', return_value=True),
                  patch.object(api, 'profile_scope', side_effect=lambda r: (scope_entered.append(r), nullcontext())[1]),
                  TestClient(self._make_app()) as client):
                self.assertEqual(scope_entered, [])
                self.assertIsNone(api.service)
                self.assertEqual(client.get('/status').status_code, 403)

            # Port already in use -> restore fails safely without blocking host startup.
            blocker = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                blocker.bind(('127.0.0.1', 0))
                blocker.listen(1)
                occupied_port = blocker.getsockname()[1]
                _write_settings(
                    root,
                    dict(host='127.0.0.1', port=occupied_port, routes={'first': 'default'}, enabled=True),
                )
                with (patch.object(api, 'owner_root', return_value=root),
                      patch.object(api, 'bridge_key', return_value=key),
                      patch.object(api, 'still_enabled', return_value=True),
                      patch.object(api, 'profile_scope', side_effect=lambda _r: nullcontext()),
                      TestClient(self._make_app()) as client):
                    self.assertFalse(client.get('/status').json()['running'])
            finally:
                blocker.close()


if __name__ == '__main__':
    unittest.main()
