#!/usr/bin/env python3
# validate_zdr_providers-ai.py — Validation unitaire des endpoints d'inférence ZDR (N1–3).
# Généré par : Antigravity
# Licence : CC-BY-SA 4.0

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

REQUEST_TIMEOUT_S = 30

EXCLUDED_TOKENS = (
    ":free",
    "gemma",
    "glm",
    "deepseek",
    "qwen",
    "kimi",
    "olala",
    "nemotron-3-super",
    "nemotron-3-nano",
    "nemotron-3.5-bolt",
    "content-safety",
    "guard",
    "embed",
    "rerank",
    "parse",
    "ocr",
    "safety",
    "asr-",
)

N1_3_MARKERS = (
    "nemotron-3.5",
    "nemotron-3p5",
    "nemotron-lightning-3p5",
    "nemotron-3-ultra",
    "nemotron-ultra-3",
    "olmo-3.1",
    "granite-4",
    "k2-horizon",
    "k2-v2",
    "kolibri-1",
)

OPENAI_COMPAT_PROVIDERS = {
    "baseten": {
        "base_url": "https://inference.baseten.co/v1",
        "candidates": [
            "nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4",
            "nvidia/Nemotron-3.5-Super-VL-120B",
            "nvidia/nemotron-3.5-super-vl-120b-a12b",
        ],
    },
    "nebius": {
        "base_url": "https://api.tokenfactory.nebius.com/v1",
        "candidates": [
            "nvidia/NVIDIA-Nemotron-3.5-Super-VL-120B-A12B-NVFP4",
            "nvidia/nemotron-3.5-super-vl-120b-a12b",
        ],
    },
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "candidates": [
            "allenai/olmo-3.1-32b-instruct",
            "nvidia/nemotron-3.5-lightning",
            "nvidia/nemotron-3.5-super-vl-120b-a12b",
        ],
    },
    "deepinfra": {
        "base_url": "https://api.deepinfra.com/v1/openai",
        "candidates": [
            "allenai/OLMo-3.1-32B-Instruct",
            "ibm-granite/granite-4.2-3b",
            "ibm-granite/granite-4.2-8b",
            "ibm-granite/granite-4.2-30b",
            "nvidia/nemotron-3.5-lightning",
            "nvidia/nemotron-3.5-super-vl-120b-a12b",
        ],
    },
    "fireworks": {
        "base_url": "https://api.fireworks.ai/inference/v1",
        "candidates": [
            "accounts/fireworks/models/nemotron-lightning-3p5-30b-a3b",
            "accounts/fireworks/models/nemotron-3.5-lightning",
        ],
    },
}

WATSONX_CANDIDATES = [
    "ibm/granite-4-h-small",
    "ibm/granite-4.2-8b",
    "ibm/granite-4-h-tiny",
]


def sanitize_text(text: str, secrets: list[str]) -> str:
    out = text
    for sec in secrets:
        if sec:
            out = out.replace(sec, "***")
    return out


def is_excluded(model_id: str) -> bool:
    low = model_id.lower()
    return any(tok in low for tok in EXCLUDED_TOKENS)


def is_n1_3(model_id: str) -> bool:
    low = model_id.lower()
    if is_excluded(low):
        return False
    return any(marker in low for marker in N1_3_MARKERS)


def http_json(
    url: str,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    payload: dict | None = None,
    raw_body: bytes | None = None,
    secrets: list[str] | None = None,
) -> tuple[int | None, dict | None, str, int]:
    req_headers = dict(headers or {})
    data = raw_body
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    t0 = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_S) as resp:
            code = resp.getcode()
            body_text = resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        code = exc.code
        try:
            body_text = exc.read().decode("utf-8", errors="replace")
        except Exception:
            body_text = str(exc.reason)
    except Exception as exc:
        latency_ms = int((time.monotonic() - t0) * 1000)
        msg = sanitize_text(f"{type(exc).__name__}: {exc}", secrets or [])
        return None, None, msg, latency_ms
    latency_ms = int((time.monotonic() - t0) * 1000)
    safe_text = sanitize_text(body_text, secrets or [])
    parsed = None
    try:
        obj = json.loads(safe_text)
        if isinstance(obj, dict):
            parsed = obj
    except json.JSONDecodeError:
        parsed = None
    return code, parsed, safe_text, latency_ms


def extract_error(code: int | None, parsed: dict | None, raw_text: str) -> str:
    if isinstance(parsed, dict):
        err = parsed.get("error")
        if isinstance(err, dict):
            msg = err.get("message") or err.get("code") or str(err)
            return str(msg)[:240]
        if isinstance(err, str):
            return err[:240]
        if parsed.get("errors"):
            return str(parsed["errors"])[:240]
        if parsed.get("message"):
            return str(parsed["message"])[:240]
    if code is None:
        return raw_text[:240]
    return f"HTTP {code}: {raw_text[:200]}"


def extract_chat_excerpt(parsed: dict | None) -> str:
    if not isinstance(parsed, dict):
        return ""
    choices = parsed.get("choices")
    if isinstance(choices, list) and choices:
        msg = choices[0].get("message", {}) if isinstance(choices[0], dict) else {}
        content = msg.get("content", "")
        if isinstance(content, str):
            return " ".join(content.split())[:80]
    return ""


def base_result(provider: str) -> dict:
    return {
        "provider": provider,
        "status": "KO",
        "http_code": None,
        "model_used": None,
        "models_n1_3_discovered": [],
        "served_by_provider": None,
        "latency_ms": None,
        "zdr_checks": [],
        "response_excerpt": "",
        "error": None,
    }


def validate_openai_compatible(
    provider: str,
    api_key: str,
    override_model: str,
) -> dict:
    spec = OPENAI_COMPAT_PROVIDERS[provider]
    base_url = spec["base_url"]
    secrets = [api_key]
    res = base_result(provider)
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Accept": "application/json",
    }

    if provider == "baseten":
        res["zdr_checks"].append("Endpoint Model APIs inference.baseten.co (ZDR RAM par défaut)")
    elif provider == "nebius":
        res["zdr_checks"].append("Endpoint EU api.tokenfactory.nebius.com")
        res["zdr_checks"].append("Vérifier manuellement le toggle ZDR profil (non exposable par API)")
    elif provider == "deepinfra":
        res["zdr_checks"].append("Endpoint direct api.deepinfra.com (ZDR par défaut)")
    elif provider == "fireworks":
        if api_key.startswith("fpk_"):
            res["zdr_checks"].append("REJET : préfixe fpk_ (Fire Pass)")
            res["error"] = "Clé Fire Pass fpk_ interdite — utiliser une clé prod fw_"
            return res
        if api_key.startswith("fw_"):
            res["zdr_checks"].append("Préfixe clé prod fw_ confirmé")
        else:
            res["zdr_checks"].append("WARN : préfixe clé Fireworks différent de fw_")
        res["zdr_checks"].append("Requête envoyée avec store=false")
    elif provider == "openrouter":
        res["zdr_checks"].append("Requête envoyée avec provider={zdr: true, data_collection: deny}")

    m_code, m_json, _m_raw, _m_lat = http_json(
        f"{base_url}/models",
        method="GET",
        headers=headers,
        secrets=secrets,
    )
    available_ids: list[str] = []
    available_free_ids: list[str] = []
    if m_code == 200 and isinstance(m_json, dict) and isinstance(m_json.get("data"), list):
        for item in m_json["data"]:
            if isinstance(item, dict) and isinstance(item.get("id"), str):
                mid = item["id"]
                available_ids.append(mid)
                if ":free" in mid.lower():
                    available_free_ids.append(mid)
    elif m_code in (401, 403):
        res["http_code"] = m_code
        res["error"] = extract_error(m_code, m_json, _m_raw)
        return res

    discovered = sorted(mid for mid in available_ids if is_n1_3(mid))
    res["models_n1_3_discovered"] = discovered

    chosen_model = ""
    if override_model:
        if is_excluded(override_model):
            res["error"] = f"Modèle exclu par politique N1–3 : {override_model}"
            return res
        chosen_model = override_model
    else:
        available_set = set(available_ids)
        if available_set:
            for cand in spec["candidates"]:
                if cand in available_set and not is_excluded(cand):
                    chosen_model = cand
                    break
            if not chosen_model:
                for cand in spec["candidates"]:
                    cand_low = cand.lower()
                    for mid in discovered:
                        if mid.lower() == cand_low:
                            chosen_model = mid
                            break
                    if chosen_model:
                        break
        if not chosen_model and discovered:
            chosen_model = discovered[0]
        if not chosen_model:
            chosen_model = spec["candidates"][0]

    res["model_used"] = chosen_model

    chat_body: dict = {
        "model": chosen_model,
        "messages": [{"role": "user", "content": "Reply with only: OK"}],
        "max_tokens": 16,
        "temperature": 0,
    }
    if provider == "openrouter":
        chat_body["provider"] = {"zdr": True, "data_collection": "deny"}
    elif provider == "fireworks":
        chat_body["store"] = False

    c_code, c_json, c_raw, c_lat = http_json(
        f"{base_url}/chat/completions",
        method="POST",
        headers=headers,
        payload=chat_body,
        secrets=secrets,
    )
    res["http_code"] = c_code
    res["latency_ms"] = c_lat

    if c_code == 200 and isinstance(c_json, dict):
        res["status"] = "OK"
        res["response_excerpt"] = extract_chat_excerpt(c_json)
        if isinstance(c_json.get("provider"), str):
            res["served_by_provider"] = c_json["provider"]
    else:
        res["status"] = "KO"
        res["error"] = extract_error(c_code, c_json, c_raw)

    if provider == "openrouter":
        neg_model = "nvidia/nemotron-3.5-lightning:free"
        if available_free_ids and neg_model not in available_free_ids:
            neg_model = available_free_ids[0]
        neg_body = {
            "model": neg_model,
            "messages": [{"role": "user", "content": "Reply with only: OK"}],
            "max_tokens": 8,
            "temperature": 0,
            "provider": {"zdr": True, "data_collection": "deny"},
        }
        n_code, n_json, n_raw, _n_lat = http_json(
            f"{base_url}/chat/completions",
            method="POST",
            headers=headers,
            payload=neg_body,
            secrets=secrets,
        )
        if n_code in (400, 403, 404):
            res["zdr_checks"].append(f"zdr_negative_test: PASS (rejet HTTP {n_code} sur {neg_model})")
        elif n_code == 200:
            res["zdr_checks"].append(f"zdr_negative_test: WARN (HTTP 200 accepté sur {neg_model})")
        else:
            detail = extract_error(n_code, n_json, n_raw)
            res["zdr_checks"].append(f"zdr_negative_test: WARN (code {n_code} sur {neg_model}: {detail[:80]})")

    return res


def validate_watsonx(
    api_key: str,
    project_id: str,
    region: str,
    override_model: str,
) -> dict:
    res = base_result("watsonx")
    region = region or "eu-de"
    res["zdr_checks"].append(f"Région {region} (endpoint {region}.ml.cloud.ibm.com)")
    res["zdr_checks"].append("Plan Lite : évaluation/PoC uniquement (hors production)")

    if not project_id:
        res["error"] = "Définir vault_watsonx_project_id dans ../vault_chiffre.yaml"
        return res

    secrets = [api_key]
    form_data = urllib.parse.urlencode(
        {
            "grant_type": "urn:ibm:params:oauth:grant-type:apikey",
            "apikey": api_key,
        }
    ).encode("utf-8")
    iam_code, iam_json, iam_raw, iam_lat = http_json(
        "https://iam.cloud.ibm.com/identity/token",
        method="POST",
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Accept": "application/json",
        },
        raw_body=form_data,
        secrets=secrets,
    )
    if iam_code != 200 or not isinstance(iam_json, dict) or not iam_json.get("access_token"):
        res["http_code"] = iam_code
        res["latency_ms"] = iam_lat
        res["error"] = f"Échec auth IAM IBM: {extract_error(iam_code, iam_json, iam_raw)}"
        return res

    access_token = str(iam_json["access_token"])
    secrets.append(access_token)
    auth_headers = {
        "Authorization": f"Bearer {access_token}",
        "Accept": "application/json",
    }

    base_url = f"https://{region}.ml.cloud.ibm.com"
    api_version = "2026-09-25"
    spec_code, spec_json, _spec_raw, _spec_lat = http_json(
        f"{base_url}/ml/v1/foundation_model_specs?version={api_version}",
        method="GET",
        headers=auth_headers,
        secrets=secrets,
    )
    if spec_code == 400:
        api_version = "2024-05-01"
        spec_code, spec_json, _spec_raw, _spec_lat = http_json(
            f"{base_url}/ml/v1/foundation_model_specs?version={api_version}",
            method="GET",
            headers=auth_headers,
            secrets=secrets,
        )

    granite_ids: list[str] = []
    if spec_code == 200 and isinstance(spec_json, dict) and isinstance(spec_json.get("resources"), list):
        for item in spec_json["resources"]:
            if isinstance(item, dict) and isinstance(item.get("model_id"), str):
                mid = item["model_id"]
                if mid.lower().startswith("ibm/granite-4") and not is_excluded(mid):
                    granite_ids.append(mid)
    res["models_n1_3_discovered"] = sorted(granite_ids)

    chosen_model = ""
    if override_model:
        if is_excluded(override_model):
            res["error"] = f"Modèle exclu par politique N1–3 : {override_model}"
            return res
        chosen_model = override_model
    else:
        granite_set = set(granite_ids)
        for cand in WATSONX_CANDIDATES:
            if cand in granite_set:
                chosen_model = cand
                break
        if not chosen_model and granite_ids:
            chosen_model = granite_ids[0]
        if not chosen_model:
            chosen_model = WATSONX_CANDIDATES[0]

    res["model_used"] = chosen_model
    res["zdr_checks"].append(f"API version={api_version}")

    chat_body = {
        "model_id": chosen_model,
        "project_id": project_id,
        "messages": [{"role": "user", "content": "Reply with only: OK"}],
        "max_tokens": 16,
    }
    c_code, c_json, c_raw, c_lat = http_json(
        f"{base_url}/ml/v1/text/chat?version={api_version}",
        method="POST",
        headers=auth_headers,
        payload=chat_body,
        secrets=secrets,
    )
    res["http_code"] = c_code
    res["latency_ms"] = c_lat

    if c_code == 200 and isinstance(c_json, dict):
        res["status"] = "OK"
        res["response_excerpt"] = extract_chat_excerpt(c_json)
    else:
        res["status"] = "KO"
        res["error"] = extract_error(c_code, c_json, c_raw)

    return res


def main() -> int:
    raw = sys.stdin.read()
    try:
        data = json.loads(raw) if raw.strip() else {}
    except json.JSONDecodeError:
        print(json.dumps({"provider": "unknown", "status": "KO", "error": "Entrée JSON stdin invalide"}))
        return 0

    provider = str(data.get("provider", "")).strip().lower()
    api_key = str(data.get("api_key", "")).strip()
    override_model = str(data.get("model", "")).strip()
    project_id = str(data.get("project_id", "")).strip()
    region = str(data.get("region", "eu-de")).strip() or "eu-de"

    if not api_key:
        print(
            json.dumps(
                {
                    "provider": provider,
                    "status": "SKIP",
                    "reason": "Clé API absente dans Vault",
                },
                ensure_ascii=False,
            )
        )
        return 0

    if provider in OPENAI_COMPAT_PROVIDERS:
        result = validate_openai_compatible(provider, api_key, override_model)
    elif provider == "watsonx":
        result = validate_watsonx(api_key, project_id, region, override_model)
    else:
        result = base_result(provider)
        result["error"] = f"Fournisseur non supporté : {provider}"

    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
