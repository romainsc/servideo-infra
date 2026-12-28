#!/usr/bin/env python3
# watsonx_proxy-ai.py — Micro-proxy local OpenAI-completions -> IBM watsonx.ai (E6.08).
# Python 3 stdlib uniquement : gestion cache/refresh token IAM IBM, allowlist N1-3,
# streaming SSE non bufferise et authentification Bearer locale.
# Généré par : Antigravity
# Licence : CC-BY-SA 4.0

from __future__ import annotations

import copy
import hmac
import http.client
import http.server
import json
import os
import ssl
import sys
import threading
import time
import urllib.parse
from pathlib import Path
from typing import Any

DEFAULT_CONFIG_PATH = "/secrets/watsonx-proxy.json"
EXCLUDED_MODEL_MARKERS = ("guard", "embed", "rerank", "safety", "content-safety")
ALLOWED_MESSAGE_KEYS = ("role", "content", "name", "tool_calls", "tool_call_id")
PASSTHROUGH_PARAMS = (
    "temperature",
    "top_p",
    "frequency_penalty",
    "presence_penalty",
    "seed",
    "stop",
    "response_format",
    "logprobs",
    "top_logprobs",
    "n",
    "logit_bias",
)


def sanitize_text(text: str, secrets: list[str]) -> str:
    """Masque tout secret connu avant ecriture dans les logs ou reponses d'erreur."""
    out = text or ""
    for secret in secrets:
        if secret:
            out = out.replace(secret, "***")
    return out


def is_allowed_model(model_id: str, allowed_prefixes: list[str]) -> bool:
    """Verifie l'allowlist N1-3 (prefixes) et exclut les modeles non-chat."""
    if not isinstance(model_id, str):
        return False
    mid = model_id.strip()
    if not mid:
        return False
    low = mid.lower()
    if any(marker in low for marker in EXCLUDED_MODEL_MARKERS):
        return False
    return any(low.startswith(prefix.lower()) for prefix in allowed_prefixes if prefix)


def _normalize_content(content: Any, for_tool_role: bool = False) -> Any:
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("type") == "text":
                parts.append(str(item.get("text", "")))
        return "\n".join(parts)
    if for_tool_role:
        if content is None:
            return ""
        if isinstance(content, str):
            return content
        return json.dumps(content, ensure_ascii=False)
    return content


def translate_chat_request(
    req_body: dict[str, Any],
    project_id: str,
    allowed_prefixes: list[str],
) -> tuple[str, bool, dict[str, Any]]:
    """Traduit une requete OpenAI chat/completions en payload natif watsonx.ai."""
    if not isinstance(req_body, dict):
        raise ValueError("Le corps de la requete doit etre un objet JSON.")

    model_id = req_body.get("model")
    if not isinstance(model_id, str) or not model_id.strip():
        raise ValueError("Champ 'model' manquant ou invalide.")
    model_id = model_id.strip()
    if not is_allowed_model(model_id, allowed_prefixes):
        raise ValueError(f"Modele refuse par la politique N1-3 : {model_id}")

    raw_messages = req_body.get("messages")
    if not isinstance(raw_messages, list) or not raw_messages:
        raise ValueError("Champ 'messages' manquant ou vide.")

    messages: list[dict[str, Any]] = []
    for idx, msg in enumerate(raw_messages):
        if not isinstance(msg, dict):
            raise ValueError(f"Message invalide a l'index {idx}.")
        role = msg.get("role")
        if not isinstance(role, str) or not role:
            raise ValueError(f"Role manquant pour le message {idx}.")
        if role == "developer":
            role = "system"

        norm: dict[str, Any] = {}
        for key in ALLOWED_MESSAGE_KEYS:
            if key not in msg:
                continue
            if key == "role":
                norm["role"] = role
            elif key == "content":
                val = _normalize_content(msg["content"], for_tool_role=(role == "tool"))
                if role == "assistant" and msg.get("tool_calls") and val is None:
                    continue
                norm["content"] = val
            else:
                norm[key] = copy.deepcopy(msg[key])
        if "role" not in norm:
            norm["role"] = role
        messages.append(norm)

    payload: dict[str, Any] = {
        "model_id": model_id,
        "project_id": project_id,
        "messages": messages,
    }

    for param in PASSTHROUGH_PARAMS:
        if param in req_body and req_body[param] is not None:
            payload[param] = copy.deepcopy(req_body[param])

    if req_body.get("max_completion_tokens") is not None:
        payload["max_completion_tokens"] = req_body["max_completion_tokens"]
    elif req_body.get("max_tokens") is not None:
        payload["max_completion_tokens"] = req_body["max_tokens"]

    tools = req_body.get("tools")
    if isinstance(tools, list) and tools:
        clean_tools = copy.deepcopy(tools)
        for tool in clean_tools:
            if isinstance(tool, dict) and isinstance(tool.get("function"), dict):
                tool["function"].pop("strict", None)
        payload["tools"] = clean_tools

    tool_choice = req_body.get("tool_choice")
    if isinstance(tool_choice, str) and tool_choice:
        payload["tool_choice_option"] = tool_choice
    elif isinstance(tool_choice, dict) and tool_choice:
        payload["tool_choice"] = copy.deepcopy(tool_choice)

    stream = bool(req_body.get("stream", False))
    return model_id, stream, payload


def _open_connection(url: str, timeout: float) -> tuple[http.client.HTTPConnection, str]:
    parsed = urllib.parse.urlsplit(url)
    host = parsed.hostname or ""
    if parsed.scheme == "https":
        port = parsed.port or 443
        ctx = ssl.create_default_context()
        conn: http.client.HTTPConnection = http.client.HTTPSConnection(
            host, port, timeout=timeout, context=ctx
        )
    elif parsed.scheme == "http":
        port = parsed.port or 80
        conn = http.client.HTTPConnection(host, port, timeout=timeout)
    else:
        raise ValueError(f"Schema URL non supporte : {parsed.scheme}")
    path = parsed.path or "/"
    if parsed.query:
        path = f"{path}?{parsed.query}"
    return conn, path


class IamTokenManager:
    """Gestionnaire thread-safe du cache et du rafraichissement proactif du token IAM IBM."""

    def __init__(
        self,
        api_key: str,
        iam_url: str,
        refresh_margin_seconds: int = 300,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._api_key = api_key
        self._iam_url = iam_url
        self._refresh_margin = refresh_margin_seconds
        self._timeout = timeout_seconds
        self._lock = threading.Lock()
        self._token: str = ""
        self._expires_at: float = 0.0

    @property
    def cached_token(self) -> str:
        with self._lock:
            return self._token

    def invalidate(self, bad_token: str = "") -> None:
        with self._lock:
            if not bad_token or self._token == bad_token:
                self._token = ""
                self._expires_at = 0.0

    def get_token(self, force_refresh: bool = False) -> str:
        with self._lock:
            now = time.time()
            if (
                not force_refresh
                and self._token
                and now < (self._expires_at - self._refresh_margin)
            ):
                return self._token
            token, expires_at = self._fetch_token_locked()
            self._token = token
            self._expires_at = expires_at
            return self._token

    def _fetch_token_locked(self) -> tuple[str, float]:
        body = urllib.parse.urlencode(
            {
                "grant_type": "urn:ibm:params:oauth:grant-type:apikey",
                "apikey": self._api_key,
            }
        ).encode("utf-8")
        conn, path = _open_connection(self._iam_url, self._timeout)
        try:
            conn.request(
                "POST",
                path,
                body=body,
                headers={
                    "Content-Type": "application/x-www-form-urlencoded",
                    "Accept": "application/json",
                },
            )
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8", errors="replace")
        finally:
            conn.close()

        if resp.status != 200:
            safe = sanitize_text(raw[:300], [self._api_key])
            raise RuntimeError(f"Echec authentification IAM IBM (HTTP {resp.status}): {safe}")

        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RuntimeError("Reponse IAM IBM JSON invalide.") from exc

        token = str(data.get("access_token") or "").strip()
        if not token:
            raise RuntimeError("Champ access_token absent de la reponse IAM IBM.")

        if isinstance(data.get("expiration"), (int, float)) and data["expiration"] > 0:
            expires_at = float(data["expiration"])
        else:
            expires_in = float(data.get("expires_in") or 3600)
            expires_at = time.time() + expires_in
        return token, expires_at


class ProxyApp:
    """Etat partage (configuration, cache IAM, cache catalogue modeles)."""

    def __init__(self, config: dict[str, Any]) -> None:
        self.api_key = str(config["api_key"]).strip()
        self.project_id = str(config["project_id"]).strip()
        self.region = str(config.get("region") or "eu-de").strip()
        self.api_version = str(config.get("api_version") or "2026-09-25").strip()
        self.proxy_token = str(config["proxy_token"]).strip()
        self.allowed_prefixes = list(config.get("allowed_model_prefixes") or ["ibm/granite-4"])
        self.default_models = list(config.get("default_models") or ["ibm/granite-4-h-small"])
        self.listen_host = str(config.get("listen_host") or "0.0.0.0")
        self.listen_port = int(config.get("listen_port") or 18082)
        self.upstream_base_url = str(
            config.get("upstream_base_url") or f"https://{self.region}.ml.cloud.ibm.com"
        ).rstrip("/")
        self.upstream_timeout = float(config.get("upstream_timeout_seconds") or 180)
        self.models_cache_ttl = float(config.get("models_cache_ttl_seconds") or 3600)

        self.iam = IamTokenManager(
            api_key=self.api_key,
            iam_url=str(config.get("iam_url") or "https://iam.cloud.ibm.com/identity/token"),
            refresh_margin_seconds=int(config.get("iam_refresh_margin_seconds") or 300),
            timeout_seconds=min(self.upstream_timeout, 30.0),
        )
        self._models_lock = threading.Lock()
        self._models_cache: list[str] = []
        self._models_cache_at: float = 0.0

    def secrets_list(self, extra: str = "") -> list[str]:
        items = [self.api_key, self.proxy_token, self.iam.cached_token]
        if extra:
            items.append(extra)
        return items

    def log_event(
        self,
        method: str,
        path: str,
        status: int,
        latency_ms: int,
        model: str = "",
        stream: bool = False,
        error: str = "",
    ) -> None:
        entry: dict[str, Any] = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "method": method,
            "path": path,
            "model": model,
            "stream": stream,
            "status": status,
            "latency_ms": latency_ms,
        }
        if error:
            entry["error"] = sanitize_text(error, self.secrets_list())[:300]
        sys.stdout.write(json.dumps(entry, ensure_ascii=False) + "\n")
        sys.stdout.flush()

    def request_upstream(
        self,
        method: str,
        path: str,
        body: bytes | None = None,
        accept: str = "application/json",
        stream: bool = False,
    ) -> tuple[http.client.HTTPConnection, http.client.HTTPResponse, str]:
        """Execute une requete upstream avec retry unique automatique sur HTTP 401."""
        token = self.iam.get_token(force_refresh=False)
        for attempt in range(2):
            conn, full_path = _open_connection(f"{self.upstream_base_url}{path}", self.upstream_timeout)
            headers = {
                "Authorization": f"Bearer {token}",
                "Accept": accept,
            }
            if body is not None:
                headers["Content-Type"] = "application/json"
            try:
                conn.request(method, full_path, body=body, headers=headers)
                resp = conn.getresponse()
            except Exception:
                conn.close()
                raise

            if resp.status == 401 and attempt == 0:
                resp.read()
                conn.close()
                self.iam.invalidate(token)
                token = self.iam.get_token(force_refresh=True)
                continue

            if not stream:
                return conn, resp, token
            return conn, resp, token

        raise RuntimeError("Echec inattendu de la requete upstream.")

    def list_models(self) -> list[str]:
        with self._models_lock:
            now = time.time()
            if self._models_cache and (now - self._models_cache_at) < self.models_cache_ttl:
                return list(self._models_cache)

        discovered: list[str] = []
        versions = [self.api_version]
        if "2024-05-01" not in versions:
            versions.append("2024-05-01")

        for ver in versions:
            conn = None
            try:
                conn, resp, _tok = self.request_upstream(
                    "GET",
                    f"/ml/v1/foundation_model_specs?version={urllib.parse.quote(ver)}",
                    accept="application/json",
                )
                raw = resp.read().decode("utf-8", errors="replace")
                status = resp.status
            except Exception:
                status = 0
                raw = ""
            finally:
                if conn is not None:
                    conn.close()

            if status == 400:
                continue
            if status == 200:
                try:
                    data = json.loads(raw)
                except json.JSONDecodeError:
                    data = {}
                resources = data.get("resources") if isinstance(data, dict) else None
                if isinstance(resources, list):
                    for item in resources:
                        if isinstance(item, dict) and isinstance(item.get("model_id"), str):
                            mid = item["model_id"].strip()
                            if is_allowed_model(mid, self.allowed_prefixes):
                                discovered.append(mid)
                break
            break

        if discovered:
            models = sorted(set(discovered))
        else:
            models = [m for m in self.default_models if is_allowed_model(m, self.allowed_prefixes)]

        with self._models_lock:
            self._models_cache = list(models)
            self._models_cache_at = time.time()
        return models


def _unwrap_tool_arguments(raw_args: Any) -> str:
    """Desimbrique les arguments tool_calls double-encodes en JSON par watsonx.ai/Granite."""
    if isinstance(raw_args, dict):
        return json.dumps(raw_args, ensure_ascii=False)
    if not isinstance(raw_args, str):
        return "{}"
    text = raw_args.strip()
    if not text:
        return "{}"
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        return raw_args
    if isinstance(parsed, str):
        try:
            inner = json.loads(parsed)
            if isinstance(inner, dict):
                return json.dumps(inner, ensure_ascii=False)
        except json.JSONDecodeError:
            return parsed
    return raw_args


def _normalize_sync_tool_calls(parsed: dict[str, Any]) -> None:
    choices = parsed.get("choices")
    if not isinstance(choices, list):
        return
    for ch in choices:
        if not isinstance(ch, dict):
            continue
        msg = ch.get("message")
        if not isinstance(msg, dict):
            continue
        tcs = msg.get("tool_calls")
        if not isinstance(tcs, list):
            continue
        for idx, tc in enumerate(tcs):
            if not isinstance(tc, dict):
                continue
            tc.setdefault("index", idx)
            tc.setdefault("type", "function")
            fn = tc.get("function")
            if isinstance(fn, dict) and "arguments" in fn:
                fn["arguments"] = _unwrap_tool_arguments(fn["arguments"])


def _format_openai_error(message: str, err_type: str = "invalid_request_error") -> bytes:
    return json.dumps(
        {"error": {"message": message, "type": err_type}},
        ensure_ascii=False,
    ).encode("utf-8")


def _build_handler(app: ProxyApp) -> type[http.server.BaseHTTPRequestHandler]:
    class WatsonxProxyHandler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_json(
            self,
            status: int,
            payload: bytes,
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(payload)
            self.wfile.flush()

        def _check_auth(self) -> bool:
            auth = self.headers.get("Authorization", "")
            prefix = "Bearer "
            if not auth.startswith(prefix):
                return False
            supplied = auth[len(prefix):].strip()
            if not supplied or not app.proxy_token:
                return False
            return hmac.compare_digest(supplied, app.proxy_token)

        def _require_auth(self, path: str, start: float) -> bool:
            if self._check_auth():
                return True
            body = _format_openai_error("Unauthorized", err_type="authentication_error")
            self._send_json(401, body, extra_headers={"WWW-Authenticate": "Bearer"})
            app.log_event(
                self.command,
                path,
                401,
                int((time.time() - start) * 1000),
            )
            return False

        def _read_request_body(self) -> bytes:
            te = self.headers.get("Transfer-Encoding", "").lower()
            if "chunked" in te:
                chunks: list[bytes] = []
                while True:
                    size_line = self.rfile.readline()
                    if not size_line:
                        break
                    size_str = size_line.split(b";", 1)[0].strip()
                    size = int(size_str, 16)
                    if size == 0:
                        self.rfile.readline()
                        break
                    chunks.append(self.rfile.read(size))
                    self.rfile.read(2)
                return b"".join(chunks)
            length_raw = self.headers.get("Content-Length")
            if not length_raw:
                return b""
            length = int(length_raw)
            return self.rfile.read(length) if length > 0 else b""

        def _write_chunk(self, data: bytes) -> None:
            if not data:
                return
            self.wfile.write(f"{len(data):x}\r\n".encode("ascii"))
            self.wfile.write(data)
            self.wfile.write(b"\r\n")
            self.wfile.flush()

        def do_GET(self) -> None:  # noqa: N802
            start = time.time()
            path = urllib.parse.urlsplit(self.path).path

            if path == "/healthz":
                payload = json.dumps(
                    {
                        "status": "ok",
                        "region": app.region,
                        "api_version": app.api_version,
                    }
                ).encode("utf-8")
                self._send_json(200, payload)
                app.log_event("GET", path, 200, int((time.time() - start) * 1000))
                return

            if path == "/v1/models":
                if not self._require_auth(path, start):
                    return
                try:
                    models = app.list_models()
                except Exception as exc:
                    msg = sanitize_text(str(exc), app.secrets_list())
                    self._send_json(502, _format_openai_error(msg, err_type="upstream_error"))
                    app.log_event("GET", path, 502, int((time.time() - start) * 1000), error=msg)
                    return
                payload = json.dumps(
                    {
                        "object": "list",
                        "data": [
                            {
                                "id": mid,
                                "object": "model",
                                "created": 0,
                                "owned_by": "ibm-watsonx",
                            }
                            for mid in models
                        ],
                    },
                    ensure_ascii=False,
                ).encode("utf-8")
                self._send_json(200, payload)
                app.log_event("GET", path, 200, int((time.time() - start) * 1000))
                return

            self._send_json(404, _format_openai_error("Not Found", err_type="not_found_error"))
            app.log_event("GET", path, 404, int((time.time() - start) * 1000))

        def do_POST(self) -> None:  # noqa: N802
            start = time.time()
            path = urllib.parse.urlsplit(self.path).path

            if path != "/v1/chat/completions":
                self._send_json(404, _format_openai_error("Not Found", err_type="not_found_error"))
                app.log_event("POST", path, 404, int((time.time() - start) * 1000))
                return

            if not self._require_auth(path, start):
                return

            try:
                raw_body = self._read_request_body()
                req_body = json.loads(raw_body.decode("utf-8")) if raw_body else {}
                model_id, stream, upstream_payload = translate_chat_request(
                    req_body, app.project_id, app.allowed_prefixes
                )
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
                msg = sanitize_text(str(exc), app.secrets_list())
                self._send_json(400, _format_openai_error(msg))
                app.log_event("POST", path, 400, int((time.time() - start) * 1000), error=msg)
                return

            upstream_bytes = json.dumps(upstream_payload, ensure_ascii=False).encode("utf-8")
            ver = urllib.parse.quote(app.api_version)

            if not stream:
                conn = None
                try:
                    conn, resp, tok = app.request_upstream(
                        "POST",
                        f"/ml/v1/text/chat?version={ver}",
                        body=upstream_bytes,
                        accept="application/json",
                        stream=False,
                    )
                    resp_raw = resp.read().decode("utf-8", errors="replace")
                    status = resp.status
                except Exception as exc:
                    msg = sanitize_text(str(exc), app.secrets_list())
                    self._send_json(502, _format_openai_error(msg, err_type="upstream_error"))
                    app.log_event(
                        "POST", path, 502, int((time.time() - start) * 1000), model=model_id, error=msg
                    )
                    return
                finally:
                    if conn is not None:
                        conn.close()

                safe_raw = sanitize_text(resp_raw, app.secrets_list(tok))
                if status == 200:
                    try:
                        parsed = json.loads(safe_raw)
                        if isinstance(parsed, dict):
                            parsed.setdefault("object", "chat.completion")
                            parsed["model"] = model_id
                            _normalize_sync_tool_calls(parsed)
                            out = json.dumps(parsed, ensure_ascii=False).encode("utf-8")
                        else:
                            out = safe_raw.encode("utf-8")
                    except json.JSONDecodeError:
                        out = safe_raw.encode("utf-8")
                    self._send_json(200, out)
                else:
                    try:
                        parsed_err = json.loads(safe_raw)
                        out = (
                            json.dumps(parsed_err, ensure_ascii=False).encode("utf-8")
                            if isinstance(parsed_err, dict)
                            else _format_openai_error(safe_raw[:500], err_type="upstream_error")
                        )
                    except json.JSONDecodeError:
                        out = _format_openai_error(safe_raw[:500], err_type="upstream_error")
                    self._send_json(status, out)
                app.log_event(
                    "POST", path, status, int((time.time() - start) * 1000), model=model_id, stream=False
                )
                return

            # Mode streaming SSE non bufferise
            conn = None
            tok = ""
            try:
                conn, resp, tok = app.request_upstream(
                    "POST",
                    f"/ml/v1/text/chat_stream?version={ver}",
                    body=upstream_bytes,
                    accept="text/event-stream",
                    stream=True,
                )
                status = resp.status
                if status != 200:
                    err_raw = resp.read().decode("utf-8", errors="replace")
                    safe_err = sanitize_text(err_raw, app.secrets_list(tok))
                    conn.close()
                    conn = None
                    try:
                        parsed_err = json.loads(safe_err)
                        out = (
                            json.dumps(parsed_err, ensure_ascii=False).encode("utf-8")
                            if isinstance(parsed_err, dict)
                            else _format_openai_error(safe_err[:500], err_type="upstream_error")
                        )
                    except json.JSONDecodeError:
                        out = _format_openai_error(safe_err[:500], err_type="upstream_error")
                    self._send_json(status, out)
                    app.log_event(
                        "POST", path, status, int((time.time() - start) * 1000), model=model_id, stream=True
                    )
                    return

                self.close_connection = True
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()

                headers_sent = True
                done_sent = False
                pending_error = False
                tool_acc: dict[int, dict[str, Any]] = {}

                def flush_tool_acc() -> None:
                    if not tool_acc:
                        return
                    merged: list[dict[str, Any]] = []
                    for tc_idx in sorted(tool_acc):
                        item = tool_acc[tc_idx]
                        fn_name = item["name"]
                        fn_args = _unwrap_tool_arguments("".join(item["args_parts"]))
                        merged.append(
                            {
                                "index": tc_idx,
                                "id": item["id"] or f"call_{tc_idx}",
                                "type": item["type"] or "function",
                                "function": {"name": fn_name, "arguments": fn_args},
                            }
                        )
                    tool_acc.clear()
                    tc_chunk = {
                        "id": "chatcmpl-tool",
                        "object": "chat.completion.chunk",
                        "model": model_id,
                        "choices": [
                            {
                                "index": 0,
                                "delta": {"tool_calls": merged},
                                "finish_reason": None,
                            }
                        ],
                    }
                    self._write_chunk(
                        b"data: " + json.dumps(tc_chunk, ensure_ascii=False).encode("utf-8") + b"\n\n"
                    )

                while True:
                    raw_line = resp.readline()
                    if not raw_line:
                        break
                    line = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
                    if not line:
                        pending_error = False
                        continue
                    if line.startswith(":"):
                        continue
                    if line.startswith("event:"):
                        ev_name = line[len("event:"):].strip()
                        pending_error = ev_name == "error"
                        continue
                    if not line.startswith("data:"):
                        continue

                    data_str = line[len("data:"):].strip()
                    if not data_str:
                        continue
                    if data_str == "[DONE]":
                        flush_tool_acc()
                        self._write_chunk(b"data: [DONE]\n\n")
                        done_sent = True
                        break

                    safe_data = sanitize_text(data_str, app.secrets_list(tok))
                    if pending_error:
                        flush_tool_acc()
                        err_bytes = _format_openai_error(safe_data[:500], err_type="upstream_error")
                        self._write_chunk(b"data: " + err_bytes + b"\n\n")
                        pending_error = False
                        continue

                    try:
                        chunk_obj = json.loads(safe_data)
                        if isinstance(chunk_obj, dict):
                            chunk_obj["object"] = "chat.completion.chunk"
                            chunk_obj["model"] = model_id
                            choices = chunk_obj.get("choices")
                            ch0 = choices[0] if isinstance(choices, list) and choices else None
                            delta = ch0.get("delta") if isinstance(ch0, dict) else None
                            tcs = delta.get("tool_calls") if isinstance(delta, dict) else None
                            if isinstance(tcs, list) and tcs:
                                for pos, tc in enumerate(tcs):
                                    if not isinstance(tc, dict):
                                        continue
                                    tc_idx = int(tc.get("index", pos))
                                    slot = tool_acc.setdefault(
                                        tc_idx,
                                        {"id": "", "type": "function", "name": "", "args_parts": []},
                                    )
                                    if tc.get("id"):
                                        slot["id"] = str(tc["id"])
                                    if tc.get("type"):
                                        slot["type"] = str(tc["type"])
                                    fn = tc.get("function")
                                    if isinstance(fn, dict):
                                        if fn.get("name"):
                                            slot["name"] += str(fn["name"])
                                        if fn.get("arguments"):
                                            slot["args_parts"].append(str(fn["arguments"]))
                                if isinstance(ch0, dict) and ch0.get("finish_reason") is not None:
                                    flush_tool_acc()
                                    delta.pop("tool_calls", None)
                                else:
                                    continue
                            elif tool_acc:
                                flush_tool_acc()
                            serialized = json.dumps(chunk_obj, ensure_ascii=False).encode("utf-8")
                        else:
                            serialized = safe_data.encode("utf-8")
                    except json.JSONDecodeError:
                        serialized = safe_data.encode("utf-8")
                    self._write_chunk(b"data: " + serialized + b"\n\n")

                flush_tool_acc()
                if not done_sent:
                    self._write_chunk(b"data: [DONE]\n\n")
                self.wfile.write(b"0\r\n\r\n")
                self.wfile.flush()
                app.log_event(
                    "POST", path, 200, int((time.time() - start) * 1000), model=model_id, stream=True
                )
            except BrokenPipeError:
                app.log_event(
                    "POST",
                    path,
                    499,
                    int((time.time() - start) * 1000),
                    model=model_id,
                    stream=True,
                    error="client_disconnected",
                )
            except Exception as exc:
                msg = sanitize_text(str(exc), app.secrets_list(tok))
                try:
                    if not locals().get("headers_sent", False):
                        self._send_json(502, _format_openai_error(msg, err_type="upstream_error"))
                    else:
                        err_bytes = _format_openai_error(msg[:500], err_type="upstream_error")
                        self._write_chunk(b"data: " + err_bytes + b"\n\n")
                        self._write_chunk(b"data: [DONE]\n\n")
                        self.wfile.write(b"0\r\n\r\n")
                        self.wfile.flush()
                except Exception:
                    pass
                app.log_event(
                    "POST",
                    path,
                    502,
                    int((time.time() - start) * 1000),
                    model=model_id,
                    stream=True,
                    error=msg,
                )
            finally:
                if conn is not None:
                    conn.close()

    return WatsonxProxyHandler


class ThreadedHTTPServer(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def create_server(config: dict[str, Any]) -> ThreadedHTTPServer:
    app = ProxyApp(config)
    handler = _build_handler(app)
    return ThreadedHTTPServer((app.listen_host, app.listen_port), handler)


def load_config(path: str | None = None) -> dict[str, Any]:
    cfg_path = Path(path or os.environ.get("WATSONX_PROXY_CONFIG", DEFAULT_CONFIG_PATH))
    data = json.loads(cfg_path.read_text(encoding="utf-8"))
    for req in ("api_key", "project_id", "proxy_token"):
        if not str(data.get(req) or "").strip():
            raise ValueError(f"Configuration invalide : champ requis '{req}' vide ou absent.")
    return data


def main() -> int:
    config = load_config()
    server = create_server(config)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        return 0
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
