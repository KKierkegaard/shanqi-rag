#
#  Copyright 2024 The InfiniFlow Authors. All Rights Reserved.
#
#  Licensed under the Apache License, Version 2.0 (the "License");
#  you may not use this file except in compliance with the License.
#  You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
#  Unless required by applicable law or agreed to in writing, software
#  distributed under the License is distributed on an "AS IS" BASIS,
#  WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
#  See the License for the specific language governing permissions and
#  limitations under the License.
#
import json
import logging
import re
import urllib.error
import urllib.request
from copy import deepcopy

from common.config_utils import get_base_config


DEFAULT_CONFIG = {
    "enabled": False,
    "provider": "http",
    "endpoint": "",
    "timeout_seconds": 2,
    "max_expansions": 5,
    "offline": {
        "enabled": False,
        "topn": 3,
        "source_fields": ["question_kwd"],
        "fallback_to_content": False,
        "max_seed_chars": 160,
        "seed_limit": 3,
        "concurrency": 2,
    },
    "online": {
        "enabled": False,
        "topn": 3,
        "fallback_on_empty": True,
        "trigger_min_query_chars": 4,
        "trigger_max_query_chars": 24,
        "trigger_top_similarity_below": 0.35,
        "trigger_margin_below": 0.08,
    },
}


def _deep_merge(base, override):
    merged = deepcopy(base)
    for key, value in (override or {}).items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def get_config():
    config = get_base_config("simbert_expansion", {}) or {}
    if not isinstance(config, dict):
        logging.warning("simbert_expansion config must be a mapping, got %s", type(config).__name__)
        config = {}
    return _deep_merge(DEFAULT_CONFIG, config)


def _scope_enabled(config, scope):
    return bool(config.get("enabled") and config.get(scope, {}).get("enabled"))


def offline_enabled():
    return _scope_enabled(get_config(), "offline")


def online_enabled():
    return _scope_enabled(get_config(), "online")


def offline_concurrency():
    config = get_config()
    try:
        return max(1, int(config.get("offline", {}).get("concurrency", 2)))
    except Exception:
        return 2


def _clean_text(text, max_chars=None):
    text = re.sub(r"\s+", " ", str(text or "")).strip()
    if max_chars and len(text) > max_chars:
        text = text[:max_chars].strip()
    return text


def _dedupe_texts(values, limit=None):
    seen = set()
    deduped = []
    for value in values or []:
        text = _clean_text(value)
        if not text or text in seen:
            continue
        seen.add(text)
        deduped.append(text)
        if limit and len(deduped) >= limit:
            break
    return deduped


def _parse_http_response(payload):
    if isinstance(payload, list):
        return payload
    if not isinstance(payload, dict):
        return []
    for key in ("sentences", "questions", "data", "result", "results", "similar_texts"):
        value = payload.get(key)
        if isinstance(value, list):
            return value
    return []


def _expand_by_http(seed, topn, config):
    endpoint = _clean_text(config.get("endpoint"))
    if not endpoint:
        return []

    body = json.dumps({"text": seed, "topn": topn}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        endpoint,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=float(config.get("timeout_seconds", 2))) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
            return _parse_http_response(payload)
    except (urllib.error.URLError, TimeoutError, ValueError, json.JSONDecodeError) as exc:
        logging.warning("SimBERT expansion request failed: %s", exc)
        return []


def expand_text(seed, topn=None, config=None):
    config = config or get_config()
    seed = _clean_text(seed, config.get("offline", {}).get("max_seed_chars"))
    if not seed:
        return []

    provider = _clean_text(config.get("provider", "http")).lower()
    topn = int(topn or config.get("max_expansions", 5))
    if provider != "http":
        logging.warning("Unsupported SimBERT expansion provider: %s", provider)
        return []

    expansions = _expand_by_http(seed, topn, config)
    return [text for text in _dedupe_texts(expansions, topn) if text != seed]


def _field_values(chunk, field):
    value = chunk.get(field)
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def expand_chunk_questions(chunk, config=None):
    config = config or get_config()
    if not _scope_enabled(config, "offline"):
        return []

    offline = config.get("offline", {})
    source_fields = offline.get("source_fields") or ["question_kwd"]
    max_seed_chars = int(offline.get("max_seed_chars", 160))
    seed_limit = int(offline.get("seed_limit", 3))
    topn = int(offline.get("topn", 3))

    seeds = []
    for field in source_fields:
        for value in _field_values(chunk, field):
            seed = _clean_text(value, max_seed_chars)
            if seed:
                seeds.append(seed)

    if not seeds and offline.get("fallback_to_content"):
        content = _clean_text(chunk.get("content_with_weight"), max_seed_chars)
        if content:
            seeds.append(content)

    expansions = []
    for seed in _dedupe_texts(seeds, seed_limit):
        expansions.extend(expand_text(seed, topn, config))
    return _dedupe_texts(expansions, int(config.get("max_expansions", 5)))


def merge_questions(existing_questions, new_questions):
    return _dedupe_texts([*(existing_questions or []), *(new_questions or [])])


def should_expand_online(question, score_state=None, config=None):
    config = config or get_config()
    if not _scope_enabled(config, "online"):
        return False

    online = config.get("online", {})
    q = _clean_text(question)
    if len(q) < int(online.get("trigger_min_query_chars", 4)):
        return False

    score_state = score_state or {}
    if online.get("fallback_on_empty", True) and int(score_state.get("filtered_count", 1)) == 0:
        return True

    top_similarity = score_state.get("top_similarity")
    if top_similarity is not None and float(top_similarity) < float(online.get("trigger_top_similarity_below", 0.35)):
        return True

    margin = score_state.get("top_margin")
    if margin is not None and float(margin) < float(online.get("trigger_margin_below", 0.08)):
        return True

    return len(q) <= int(online.get("trigger_max_query_chars", 24))


def build_online_query(question, config=None):
    config = config or get_config()
    if not _scope_enabled(config, "online"):
        return question

    topn = int(config.get("online", {}).get("topn", 3))
    expansions = expand_text(question, topn, config)
    if not expansions:
        return question
    return "\n".join(_dedupe_texts([question, *expansions], topn + 1))
