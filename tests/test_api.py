import secrets
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from dashboard import plugin_api as api


class ControlTest(unittest.TestCase):
    def test_controls(self):
        app = FastAPI()
        app.include_router(api.router)
        key = secrets.token_urlsafe(32)
        with tempfile.TemporaryDirectory() as tmp, TestClient(app) as client:
            root = Path(tmp).resolve()
            (root / 'config.yaml').touch()
            with (patch.object(api, 'owner_root', return_value=root),
                  patch.object(api, 'bridge_key', return_value=key),
                  patch.object(api, 'still_enabled', return_value=True)):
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
