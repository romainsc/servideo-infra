#!/usr/bin/env python3
# test_watsonx_proxy-ai.py — Tests unitaires locaux du micro-proxy watsonx.ai (E6.08).
# Généré par : Antigravity
# Licence : CC-BY-SA 4.0

from __future__ import annotations

import http.client
import http.server
import importlib.util
import json
import pathlib
import threading
import time
import unittest

PROXY_PATH = (
    pathlib.Path(__file__).resolve().parent.parent
    / "collections"
    / "ansible_collections"
    / "servideo"
    / "services"
    / "roles"
    / "watsonx_proxy"
    / "files"
    / "watsonx_proxy-ai.py"
)

SPEC = importlib.util.spec_from_file_location("watsonx_proxy_ai", PROXY_PATH)
assert SPEC is not None and SPEC.loader is not None
wxp = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(wxp)


class _MockState:
    def __init__(self) -> None:
        self.iam_calls = 0
        self.chat_calls: list[dict] = []
        self.chat_stream_calls: list[dict] = []
        self.last_auth_headers: list[str] = []
        self.force_once_401 = False
        self.token_seq = 0
        self.lock = threading.Lock()


def _make_mock_iam(state: _MockState) -> http.server.ThreadingHTTPServer:
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            _body = self.rfile.read(length)
            with state.lock:
                state.iam_calls += 1
                state.token_seq += 1
                tok = f"iam-tok-{state.token_seq}"
            payload = json.dumps(
                {
                    "access_token": tok,
                    "expires_in": 3600,
                    "expiration": int(time.time()) + 3600,
                }
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    srv.daemon_threads = True
    return srv


def _make_mock_watsonx(state: _MockState) -> http.server.ThreadingHTTPServer:
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

        def _check_401(self) -> bool:
            auth = self.headers.get("Authorization", "")
            with state.lock:
                state.last_auth_headers.append(auth)
                if state.force_once_401:
                    state.force_once_401 = False
                    body = b'{"error":"expired"}'
                    self.send_response(401)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return True
            return False

        def do_GET(self) -> None:  # noqa: N802
            if self._check_401():
                return
            if self.path.startswith("/ml/v1/foundation_model_specs"):
                payload = json.dumps(
                    {
                        "resources": [
                            {"model_id": "ibm/granite-4-h-small"},
                            {"model_id": "ibm/granite-4-h-tiny"},
                            {"model_id": "ibm/granite-4-guardian"},
                            {"model_id": "meta-llama/llama-3-3-70b-instruct"},
                        ]
                    }
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            body = json.loads(raw.decode("utf-8")) if raw else {}
            if self._check_401():
                return
            if self.path.startswith("/ml/v1/text/chat_stream"):
                with state.lock:
                    state.chat_stream_calls.append(body)
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                events = [
                    {
                        "id": "chatcmpl-1",
                        "model_id": body["model_id"],
                        "choices": [{"index": 0, "delta": {"role": "assistant", "content": "OK"}, "finish_reason": None}],
                    },
                    {
                        "id": "chatcmpl-1",
                        "model_id": body["model_id"],
                        "choices": [
                            {
                                "index": 0,
                                "delta": {
                                    "tool_calls": [
                                        {
                                            "index": 0,
                                            "id": "call_1",
                                            "type": "function",
                                            "function": {"name": "rhokp__search", "arguments": '"{\\"q\\":'},
                                        }
                                    ]
                                },
                                "finish_reason": None,
                            }
                        ],
                    },
                    {
                        "id": "chatcmpl-1",
                        "model_id": body["model_id"],
                        "choices": [
                            {
                                "index": 0,
                                "delta": {
                                    "tool_calls": [
                                        {
                                            "index": 0,
                                            "function": {"name": "", "arguments": '\\"rhel\\"}"'},
                                        }
                                    ]
                                },
                                "finish_reason": None,
                            }
                        ],
                    },
                    {
                        "id": "chatcmpl-1",
                        "model_id": body["model_id"],
                        "choices": [
                            {
                                "index": 0,
                                "delta": {"content": ""},
                                "finish_reason": "tool_calls",
                            }
                        ],
                    },
                ]
                for ev in events:
                    blk = f"event: message\ndata: {json.dumps(ev)}\n\n".encode("utf-8")
                    self.wfile.write(f"{len(blk):x}\r\n".encode("ascii") + blk + b"\r\n")
                    self.wfile.flush()
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()
                # Garder la connexion HTTP/1.1 ouverte pour prouver que le proxy ne bloque pas sur EOF
                time.sleep(2)
                return
            if self.path.startswith("/ml/v1/text/chat"):
                with state.lock:
                    state.chat_calls.append(body)
                payload = json.dumps(
                    {
                        "id": "chatcmpl-sync",
                        "model_id": body["model_id"],
                        "choices": [
                            {
                                "index": 0,
                                "message": {"role": "assistant", "content": "OK"},
                                "finish_reason": "stop",
                            }
                        ],
                    }
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    srv.daemon_threads = True
    return srv


class TestWatsonxProxyUnit(unittest.TestCase):
    def test_is_allowed_model(self) -> None:
        self.assertTrue(wxp.is_allowed_model("ibm/granite-4-h-small", ["ibm/granite-4"]))
        self.assertTrue(wxp.is_allowed_model("IBM/Granite-4.2-8b", ["ibm/granite-4"]))
        self.assertFalse(wxp.is_allowed_model("ibm/granite-4-guardian", ["ibm/granite-4"]))
        self.assertFalse(wxp.is_allowed_model("ibm/granite-4-embed", ["ibm/granite-4"]))
        self.assertFalse(wxp.is_allowed_model("meta-llama/llama-3-3-70b-instruct", ["ibm/granite-4"]))

    def test_translate_chat_request_edge_cases(self) -> None:
        req = {
            "model": "ibm/granite-4-h-small",
            "stream": True,
            "stream_options": {"include_usage": True},
            "store": False,
            "reasoning_effort": "high",
            "parallel_tool_calls": False,
            "prompt_cache_key": "abc",
            "user": "tester",
            "metadata": {"k": "v"},
            "max_tokens": 256,
            "temperature": 0.2,
            "messages": [
                {"role": "developer", "content": [{"type": "text", "text": "Regle 1"}, {"type": "text", "text": "Regle 2"}]},
                {"role": "user", "content": "Bonjour", "unknown_key": "drop"},
                {"role": "assistant", "content": None, "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "fn", "arguments": "{}"}}]},
                {"role": "tool", "tool_call_id": "c1", "name": "fn", "content": {"ok": True}},
            ],
            "tools": [
                {"type": "function", "function": {"name": "fn", "strict": True, "parameters": {"type": "object"}}},
            ],
            "tool_choice": "auto",
        }
        model_id, stream, out = wxp.translate_chat_request(req, "proj-1", ["ibm/granite-4"])
        self.assertEqual(model_id, "ibm/granite-4-h-small")
        self.assertTrue(stream)
        self.assertEqual(out["model_id"], "ibm/granite-4-h-small")
        self.assertEqual(out["project_id"], "proj-1")
        self.assertEqual(out["max_completion_tokens"], 256)
        self.assertNotIn("max_tokens", out)
        self.assertEqual(out["tool_choice_option"], "auto")
        self.assertNotIn("tool_choice", out)
        self.assertNotIn("strict", out["tools"][0]["function"])
        for forbidden in ("stream", "stream_options", "store", "reasoning_effort", "parallel_tool_calls", "prompt_cache_key", "user", "metadata"):
            self.assertNotIn(forbidden, out)
        self.assertEqual(out["messages"][0], {"role": "system", "content": "Regle 1\nRegle 2"})
        self.assertNotIn("unknown_key", out["messages"][1])
        self.assertNotIn("content", out["messages"][2])
        self.assertEqual(out["messages"][3]["content"], '{"ok": true}')

        req_dict_tc = {
            "model": "ibm/granite-4-h-small",
            "messages": [{"role": "user", "content": "hi"}],
            "tool_choice": {"type": "function", "function": {"name": "fn"}},
        }
        _, _, out2 = wxp.translate_chat_request(req_dict_tc, "proj-1", ["ibm/granite-4"])
        self.assertEqual(out2["tool_choice"], {"type": "function", "function": {"name": "fn"}})
        self.assertNotIn("tool_choice_option", out2)

        with self.assertRaises(ValueError):
            wxp.translate_chat_request(
                {"model": "meta-llama/llama-3-3-70b-instruct", "messages": [{"role": "user", "content": "hi"}]},
                "proj-1",
                ["ibm/granite-4"],
            )


class TestWatsonxProxyHTTP(unittest.TestCase):
    def setUp(self) -> None:
        self.state = _MockState()
        self.iam_srv = _make_mock_iam(self.state)
        self.wx_srv = _make_mock_watsonx(self.state)
        self.iam_thread = threading.Thread(target=self.iam_srv.serve_forever, daemon=True)
        self.wx_thread = threading.Thread(target=self.wx_srv.serve_forever, daemon=True)
        self.iam_thread.start()
        self.wx_thread.start()

        self.proxy_token = "local-bearer-secret"
        self.proxy_srv = wxp.create_server(
            {
                "api_key": "ibm-secret-key",
                "project_id": "proj-123",
                "region": "eu-de",
                "api_version": "2026-09-25",
                "proxy_token": self.proxy_token,
                "allowed_model_prefixes": ["ibm/granite-4"],
                "default_models": ["ibm/granite-4-h-small"],
                "listen_host": "127.0.0.1",
                "listen_port": 0,
                "iam_url": f"http://127.0.0.1:{self.iam_srv.server_port}/identity/token",
                "upstream_base_url": f"http://127.0.0.1:{self.wx_srv.server_port}",
                "iam_refresh_margin_seconds": 300,
                "upstream_timeout_seconds": 10,
                "models_cache_ttl_seconds": 3600,
            }
        )
        self.proxy_thread = threading.Thread(target=self.proxy_srv.serve_forever, daemon=True)
        self.proxy_thread.start()
        self.port = self.proxy_srv.server_port

    def tearDown(self) -> None:
        self.proxy_srv.shutdown()
        self.proxy_srv.server_close()
        self.wx_srv.shutdown()
        self.wx_srv.server_close()
        self.iam_srv.shutdown()
        self.iam_srv.server_close()

    def _req(self, method: str, path: str, body: dict | None = None, bearer: str | None = None) -> tuple[int, dict[str, str], str]:
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers: dict[str, str] = {}
        raw: bytes | None = None
        if bearer is not None:
            headers["Authorization"] = f"Bearer {bearer}"
        if body is not None:
            raw = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        conn.request(method, path, body=raw, headers=headers)
        resp = conn.getresponse()
        data = resp.read().decode("utf-8")
        hdrs = {k.lower(): v for k, v in resp.getheaders()}
        status = resp.status
        conn.close()
        return status, hdrs, data

    def test_healthz_and_auth_and_models(self) -> None:
        status, _, data = self._req("GET", "/healthz")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(data)["status"], "ok")

        status, hdrs, _ = self._req("GET", "/v1/models")
        self.assertEqual(status, 401)
        self.assertEqual(hdrs.get("www-authenticate"), "Bearer")

        status, _, data = self._req("GET", "/v1/models", bearer=self.proxy_token)
        self.assertEqual(status, 200)
        ids = [m["id"] for m in json.loads(data)["data"]]
        self.assertEqual(ids, ["ibm/granite-4-h-small", "ibm/granite-4-h-tiny"])
        self.assertEqual(self.state.iam_calls, 1)

    def test_chat_allowlist_sync_cache_and_401_retry(self) -> None:
        status, _, _ = self._req(
            "POST",
            "/v1/chat/completions",
            body={"model": "meta-llama/llama-3-3-70b-instruct", "messages": [{"role": "user", "content": "hi"}]},
            bearer=self.proxy_token,
        )
        self.assertEqual(status, 400)

        status, _, data = self._req(
            "POST",
            "/v1/chat/completions",
            body={"model": "ibm/granite-4-h-small", "messages": [{"role": "user", "content": "hi"}], "max_tokens": 16},
            bearer=self.proxy_token,
        )
        self.assertEqual(status, 200)
        parsed = json.loads(data)
        self.assertEqual(parsed["object"], "chat.completion")
        self.assertEqual(parsed["model"], "ibm/granite-4-h-small")
        self.assertEqual(self.state.iam_calls, 1)

        # Deuxieme appel : cache IAM reutilise
        status, _, _ = self._req(
            "POST",
            "/v1/chat/completions",
            body={"model": "ibm/granite-4-h-small", "messages": [{"role": "user", "content": "hi2"}]},
            bearer=self.proxy_token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(self.state.iam_calls, 1)

        # Simuler une expiration cote upstream (HTTP 401) -> refresh + 1 retry transparent
        self.state.force_once_401 = True
        status, _, _ = self._req(
            "POST",
            "/v1/chat/completions",
            body={"model": "ibm/granite-4-h-small", "messages": [{"role": "user", "content": "hi3"}]},
            bearer=self.proxy_token,
        )
        self.assertEqual(status, 200)
        self.assertEqual(self.state.iam_calls, 2)

    def test_chat_stream_sse_and_tool_calls(self) -> None:
        status, hdrs, data = self._req(
            "POST",
            "/v1/chat/completions",
            body={"model": "ibm/granite-4-h-small", "stream": True, "messages": [{"role": "user", "content": "hi"}]},
            bearer=self.proxy_token,
        )
        self.assertEqual(status, 200)
        self.assertIn("text/event-stream", hdrs.get("content-type", ""))
        self.assertTrue(data.strip().endswith("data: [DONE]"))
        chunks = [
            json.loads(line[len("data: "):])
            for line in data.splitlines()
            if line.startswith("data: ") and line != "data: [DONE]"
        ]
        self.assertEqual(len(chunks), 3)
        self.assertEqual(chunks[0]["object"], "chat.completion.chunk")
        self.assertEqual(chunks[0]["model"], "ibm/granite-4-h-small")
        self.assertEqual(chunks[1]["choices"][0]["delta"]["tool_calls"][0]["function"]["name"], "rhokp__search")
        self.assertEqual(json.loads(chunks[1]["choices"][0]["delta"]["tool_calls"][0]["function"]["arguments"]), {"q": "rhel"})
        self.assertEqual(chunks[2]["choices"][0]["finish_reason"], "tool_calls")


if __name__ == "__main__":
    unittest.main()
