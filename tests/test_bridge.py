import http.client
import json
import os
import secrets
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path, PurePosixPath, PureWindowsPath

REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from dashboard import g2
from dashboard.g2 import Bridge


class BridgeTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.base = Path(self._tmp.name).resolve()
        self.root = self.base / "hermes"
        self.log = self.root / "data" / "hermes-g2-bridge" / "requests.jsonl"

        sample_dir = self.root / "profiles" / "sample"
        sample_dir.mkdir(parents=True)
        (sample_dir / "config.yaml").write_text("model: sample\n", encoding="utf-8")

        other_dir = self.root / "profiles" / "other"
        other_dir.mkdir(parents=True)
        (other_dir / "config.yaml").write_text("model: other\n", encoding="utf-8")

        no_config_dir = self.root / "profiles" / "no_config"
        no_config_dir.mkdir(parents=True)

        self._token = secrets.token_urlsafe(32)
        self.calls = []
        self.long_reply = (
            "    Summary Header\n\n"
            "\t- Item A   with   preserved spaces\n"
            "\t- Item B\twith\ttabs\n\n"
            + ("    Line payload with   preserved spacing and indentation.\n" * 16)
        )
        self.assertGreaterEqual(len(self.long_reply), 870)

    def _token_provider(self):
        return self._token

    def _runner(self, route, question, secrets_list):
        self.calls.append((route, question, tuple(secrets_list)))
        return self.long_reply

    def _make_bridge(self, root=None, token_provider=None, runner=None):
        bridge_obj = Bridge(
            self.root if root is None else root,
            self._token_provider if token_provider is None else token_provider,
            self._runner if runner is None else runner,
        )
        self.addCleanup(
            lambda: bridge_obj.stop() if bridge_obj.status().get("running") else None
        )
        return bridge_obj

    def _request(self, port, method, path, headers=(), body=b""):
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        try:
            conn.putrequest(method, path, skip_accept_encoding=True)
            for key, value in headers:
                conn.putheader(key, value)
            conn.endheaders(body)
            resp = conn.getresponse()
            raw = resp.read()
            data = json.loads(raw.decode("utf-8")) if raw else {}
            return resp.status, data
        finally:
            conn.close()

    def _post_even(self, port, path, auth_token, text):
        payload = json.dumps(
            {
                "model": "openclaw",
                "stream": False,
                "messages": [{"role": "user", "content": text}],
            },
            ensure_ascii=False,
        ).encode("utf-8")
        headers = [
            ("x-openclaw-agent-id", "main"),
            ("Content-Type", "application/json"),
            ("Content-Length", str(len(payload))),
        ]
        if auth_token is not None:
            headers.insert(0, ("Authorization", "Bearer " + auth_token))
        return self._request(port, "POST", path, headers, payload)

    def _assert_start_refused(self, root, token_provider, host, routes):
        bridge_obj = None
        try:
            with self.assertRaises(ValueError):
                bridge_obj = Bridge(root, token_provider, self._runner)
                bridge_obj.start(host, 0, routes)
        finally:
            if bridge_obj is not None and bridge_obj.status().get("running"):
                bridge_obj.stop()
        if bridge_obj is not None:
            self.assertFalse(bridge_obj.status()["running"])

    def test_default_off_start_actual_port_and_stop_closes_listener(self):
        bridge_obj = self._make_bridge()
        self.assertIs(bridge_obj.status()["running"], False)

        bridge_obj.start("127.0.0.1", 0, {"alpha": "sample"})
        started = bridge_obj.status()
        self.assertIs(started["running"], True)
        port = started["port"]
        self.assertIsInstance(port, int)
        self.assertGreater(port, 0)

        auth = [("Authorization", "Bearer " + self._token)]
        status_code, body = self._request(port, "GET", "/alpha/v1/models", auth)
        self.assertEqual(status_code, 200)
        self.assertEqual(body, {"object": "list", "data": [{"id": "openclaw"}]})

        bridge_obj.stop()
        self.assertIs(bridge_obj.status()["running"], False)
        with self.assertRaises(OSError):
            self._request(port, "GET", "/alpha/v1/models", auth)

    def test_models_auth_wrong_alias_and_unselected_profile_rejected(self):
        bridge_obj = self._make_bridge()
        bridge_obj.start("127.0.0.1", 0, {"alpha": "sample"})
        port = bridge_obj.status()["port"]
        valid_auth = [("Authorization", "Bearer " + self._token)]
        wrong_auth = [("Authorization", "Bearer " + secrets.token_urlsafe(32))]

        self.assertEqual(self._request(port, "GET", "/alpha/v1/models", [])[0], 401)
        self.assertEqual(
            self._request(port, "GET", "/alpha/v1/models", wrong_auth)[0], 401
        )
        status_code, body = self._request(port, "GET", "/alpha/v1/models", valid_auth)
        self.assertEqual(status_code, 200)
        self.assertEqual(body, {"object": "list", "data": [{"id": "openclaw"}]})

        for bad_path in (
            "/beta/v1/models",
            "/other/v1/models",
            "/v1/models",
            "/ALPHA/v1/models",
        ):
            with self.subTest(bad_models_path=bad_path):
                code, _ = self._request(port, "GET", bad_path, valid_auth)
                self.assertIn(code, (400, 404))

        for bad_post in (
            "/beta/v1/chat/completions",
            "/other/v1/chat/completions",
            "/v1/chat/completions",
        ):
            with self.subTest(bad_post_path=bad_post):
                code, _ = self._post_even(port, bad_post, self._token, "ping")
                self.assertIn(code, (400, 404))

        self.assertEqual(
            self._post_even(port, "/alpha/v1/chat/completions", None, "ping")[0], 401
        )
        self.assertEqual(
            self._post_even(
                port, "/alpha/v1/chat/completions", secrets.token_urlsafe(32), "ping"
            )[0],
            401,
        )
        self.assertEqual(self.calls, [])

    def test_single_even_post_invokes_runner_once_with_long_whitespace_reply(self):
        bridge_obj = self._make_bridge()
        bridge_obj.start("127.0.0.1", 0, {"alpha": "sample"})
        port = bridge_obj.status()["port"]

        prompt_text = "Check single request formatting"
        status_code, body = self._post_even(
            port, "/alpha/v1/chat/completions", self._token, prompt_text
        )
        self.assertEqual(status_code, 200)
        self.assertEqual(len(self.calls), 1)

        route, question, secrets_list = self.calls[0]
        self.assertEqual(route.profile, "sample")
        self.assertEqual(question, prompt_text)
        self.assertIn(self._token, secrets_list)

        content = body["choices"][0]["message"]["content"]
        self.assertGreaterEqual(len(content), 870)
        self.assertEqual(content, self.long_reply)
        self.assertTrue(
            content.startswith("    Summary Header\n\n\t- Item A   with   preserved spaces\n")
        )

        bridge_obj.stop()
        with self.assertRaises(OSError):
            self._post_even(port, "/alpha/v1/chat/completions", self._token, "after stop")

    def test_request_log_stages_and_privacy(self):
        at_entry = []

        def runner(route, question, secrets_list):
            if self.log.exists():
                at_entry.append(self.log.read_bytes().splitlines()[-1])
            if question == "fail-input":
                raise RuntimeError("private-error")
            return "private-answer"

        bridge = self._make_bridge(runner=runner)
        bridge.start("127.0.0.1", 0, {"alpha": "sample"})
        port = bridge.port
        auth = [("Authorization", "Bearer " + self._token)]
        get = "/alpha/v1/models"
        post = "/alpha/v1/chat/completions"
        self.assertEqual(self._request(port, "GET", "/private-path", auth)[0], 400)
        self.assertEqual(self._request(port, "GET", get, auth + auth)[0], 400)
        self.assertEqual(self._request(port, "GET", get, auth + [("User-Agent", "private-header")])[0], 200)
        self.assertEqual(self._post_even(port, post, "wrong-key", "private-input"), (401, {}))
        self.assertEqual(self._post_even(port, post, self._token, " "), (400, {}))
        with bridge.server.fleet_locks["alpha"]:
            self.assertEqual(self._post_even(port, post, self._token, "private-input"), (409, {}))
        self.assertEqual(self._post_even(port, post, self._token, "fail-input"), (502, {}))
        self.assertEqual(self._post_even(port, post, self._token, "private-input"),
                         (200, {"choices": [{"message": {"content": "private-answer"}}]}))

        self.assertTrue(self.log.is_file())
        raw = self.log.read_bytes()
        for forbidden in (self._token, "wrong-key", "private-", "fail-input", "sample",
                          "127.0.0.1", "Bearer", "Authorization", get, post):
            self.assertFalse(forbidden.encode() in raw, "sensitive value in request log")
        lines = raw.splitlines()
        rows = [json.loads(line) for line in lines]
        self.assertEqual([(r["kind"], r["alias"], r["auth"], r["status"]) for r in rows], [
            ("GET", "-", "unchecked", 400),
            ("GET", "alpha", "unchecked", 400),
            ("GET", "alpha", "ok", 200),
            ("POST", "alpha", "failed", 401),
            ("POST", "alpha", "ok", 400),
            ("POST", "alpha", "ok", 409),
            ("POST", "alpha", "ok", "processing"),
            ("POST", "alpha", "ok", 502),
            ("POST", "alpha", "ok", "processing"),
            ("POST", "alpha", "ok", 200),
        ])
        self.assertEqual(at_entry, [lines[6], lines[8]])
        for r in rows:
            self.assertEqual(set(r), {"time", "kind", "alias", "auth", "status", "elapsed_ms"})
            self.assertIsNotNone(datetime.fromisoformat(r["time"]).utcoffset())
            self.assertIs(type(r["elapsed_ms"]), int)
            self.assertGreaterEqual(r["elapsed_ms"], 0)
        for i in (6, 8):
            self.assertEqual(rows[i]["time"], rows[i + 1]["time"])
            self.assertLessEqual(rows[i]["elapsed_ms"], rows[i + 1]["elapsed_ms"])

    def test_request_log_rotation(self):
        bridge = self._make_bridge()
        bridge.start("127.0.0.1", 0, {"alpha": "sample"})
        auth = [("Authorization", "Bearer " + self._token)]
        self.log.parent.mkdir(parents=True)
        limit = 64 * 1024
        for marker in (b"1\n", b"2\n"):
            filled = marker * (limit // 2)
            self.log.write_bytes(filled)
            self.assertEqual(self._request(bridge.port, "GET", "/alpha/v1/models", auth)[0], 200)
            self.assertEqual(json.loads(self.log.read_bytes())["status"], 200)
            self.assertEqual(self.log.with_suffix(".jsonl.1").read_bytes(), filled)
        self.assertEqual(sorted(p.name for p in self.log.parent.iterdir()),
                         ["requests.jsonl", "requests.jsonl.1"])

    def test_request_log_failure_does_not_change_response(self):
        self.log.parent.parent.mkdir()
        self.log.parent.touch()
        bridge = self._make_bridge()
        bridge.start("127.0.0.1", 0, {"alpha": "sample"})
        self.assertEqual(self._post_even(bridge.port, "/alpha/v1/chat/completions",
                                         self._token, "ping"),
                         (200, {"choices": [{"message": {"content": self.long_reply}}]}))
        self.assertEqual(len(self.calls), 1)

    def test_request_log_skips_symlink(self):
        self.log.parent.mkdir(parents=True)
        target = self.base / "untouched"
        try:
            self.log.symlink_to(target)
        except OSError:
            if sys.platform == "win32":
                self.skipTest("symlink privilege unavailable")
            raise
        bridge = self._make_bridge()
        bridge.start("127.0.0.1", 0, {"alpha": "sample"})
        self.assertEqual(self._request(bridge.port, "GET", "/alpha/v1/models")[0], 401)
        self.assertFalse(target.exists())

    def test_busy_route_and_rotated_key(self):
        bridge = self._make_bridge()
        bridge.start('127.0.0.1', 0, {'alpha': 'sample'})
        port = bridge.status()['port']
        with bridge.server.fleet_locks['alpha']:
            self.assertEqual(self._post_even(port, '/alpha/v1/chat/completions', self._token, 'ping')[0], 409)
        self.assertFalse(self.calls)
        self._token = secrets.token_urlsafe(32)
        self.assertFalse(bridge.status()['running'])

    def test_refuses_missing_token_with_value_error(self):
        for label, provider in (
            ("none-provider", None),
            ("returns-none", lambda: None),
            ("returns-empty", lambda: ""),
            ("returns-whitespace", lambda: "   "),
            ("returns-short", lambda: "short"),
        ):
            with self.subTest(case=label):
                self._assert_start_refused(
                    self.root, provider, "127.0.0.1", {"alpha": "sample"}
                )

    def test_refuses_public_bind_with_value_error(self):
        for host in ("0.0.0.0", "::", "192.168.1.10", "8.8.8.8", ""):
            with self.subTest(host=host):
                self._assert_start_refused(
                    self.root, self._token_provider, host, {"alpha": "sample"}
                )

    def test_refuses_path_traversal_with_value_error(self):
        outside_dir = self.base / "outside"
        outside_dir.mkdir()
        (outside_dir / "config.yaml").write_text("model: outside\n", encoding="utf-8")

        for label, routes in (
            ("parent-profile", {"alpha": "../outside"}),
            ("double-parent-profile", {"alpha": "../../outside"}),
            ("nested-parent-profile", {"alpha": "sample/../../outside"}),
            ("absolute-profile", {"alpha": str(outside_dir)}),
            ("slash-profile", {"alpha": "sample/sub"}),
            ("traversal-alias", {"../alpha": "sample"}),
            ("slash-alias", {"a/b": "sample"}),
        ):
            with self.subTest(case=label):
                self._assert_start_refused(
                    self.root, self._token_provider, "127.0.0.1", routes
                )

    def test_refuses_symlink_with_value_error(self):
        target_dir = self.base / "symlink_target"
        target_dir.mkdir()
        (target_dir / "config.yaml").write_text("model: target\n", encoding="utf-8")

        linked_profile = self.root / "profiles" / "linked"
        linked_root = self.base / "linked_root"
        try:
            os.symlink(target_dir, linked_profile, target_is_directory=True)
            os.symlink(self.root, linked_root, target_is_directory=True)
        except OSError as exc:
            if sys.platform == "win32":
                self.skipTest(f"symlink privilege unavailable on Windows: {exc}")
            raise

        self._assert_start_refused(
            self.root, self._token_provider, "127.0.0.1", {"alpha": "linked"}
        )
        self._assert_start_refused(
            linked_root, self._token_provider, "127.0.0.1", {"alpha": "sample"}
        )

    @unittest.skipUnless(sys.platform == "win32", "Windows junctions only")
    def test_refuses_windows_junction_with_value_error(self):
        target_dir = self.base / "junction_target"
        target_dir.mkdir()
        (target_dir / "config.yaml").write_text("model: target\n", encoding="utf-8")
        junc_profile = self.root / "profiles" / "junc"
        subprocess.run(["cmd", "/c", "mklink", "/J", str(junc_profile), str(target_dir)], check=True, capture_output=True)
        self.addCleanup(lambda: junc_profile.rmdir() if junc_profile.exists() else None)
        self._assert_start_refused(self.root, self._token_provider, "127.0.0.1", {"alpha": "junc"})

    def test_duplicate_bind_refused(self):
        first = self._make_bridge()
        first.start("127.0.0.1", 0, {"alpha": "sample"})
        port = first.status()["port"]
        second = self._make_bridge()
        with self.assertRaises(OSError):
            second.start("127.0.0.1", port, {"alpha": "sample"})

    def test_same_profile_path(self):
        win_home = r"C:\Users\Demo\.hermes\profiles\sample"
        self.assertTrue(g2.same_profile_path(r"c:/users/demo/.hermes/profiles/SAMPLE", win_home, PureWindowsPath))
        self.assertFalse(g2.same_profile_path(r"C:\Users\Demo\.hermes\profiles\other", win_home, PureWindowsPath))
        self.assertFalse(g2.same_profile_path("", win_home, PureWindowsPath))
        self.assertFalse(g2.same_profile_path(None, win_home, PureWindowsPath))
        posix_home = "/home/demo/.hermes/profiles/sample"
        self.assertTrue(g2.same_profile_path(posix_home, posix_home, PurePosixPath))
        self.assertFalse(g2.same_profile_path("/home/demo/.hermes/profiles/SAMPLE", posix_home, PurePosixPath))

    def test_refuses_unselected_or_invalid_profile_with_value_error(self):
        for label, routes in (
            ("empty-selection", {}),
            ("none-selection", None),
            ("missing-profile", {"alpha": "missing"}),
            ("missing-config-yaml", {"alpha": "no_config"}),
        ):
            with self.subTest(case=label):
                self._assert_start_refused(
                    self.root, self._token_provider, "127.0.0.1", routes
                )


if __name__ == "__main__":
    unittest.main()
