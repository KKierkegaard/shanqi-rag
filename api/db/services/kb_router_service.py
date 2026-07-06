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


DEFAULT_ROUTER_CONFIG = {
    "enabled": False,
    "max_candidates": 5,
    "max_selected": 3,
    "confidence_threshold": 0.6,
    "llm_review": True,
    "fallback_on_low_confidence": True,
    "min_rule_score": 0.1,
    "pagerank_weight": 0.05,
}

ROUTE_META_KEYS = (
    "route",
    "router",
    "keyword",
    "entity",
    "tag",
    "domain",
    "category",
    "vehicle",
    "model",
    "platform",
    "system",
    "component",
    "part",
    "doc",
    "document",
    "business",
    "topic",
)

STOP_TERMS = {
    "true",
    "false",
    "none",
    "null",
    "auto",
    "manual",
    "pages",
    "layout",
    "chunk",
    "parser",
    "naive",
    "one",
    "book",
    "paper",
    "presentation",
    "laws",
    "manual",
    "knowledge",
    "dataset",
    "chinese",
    "english",
    "知识库",
    "数据集",
    "文档",
    "资料",
    "内容",
    "配置",
}

QUERY_ENTITY_TERMS = {
    "vehicle_system": [
        "动力",
        "底盘",
        "车身",
        "内外饰",
        "三电",
        "电池",
        "电驱",
        "电机",
        "电控",
        "BMS",
        "VCU",
        "MCU",
        "热管理",
        "制动",
        "转向",
        "悬架",
        "座舱",
        "智驾",
        "ADAS",
        "自动驾驶",
        "车联网",
        "诊断",
        "标定",
        "NVH",
        "碰撞",
        "耐久",
        "可靠性",
    ],
    "doc_type": [
        "试验报告",
        "测试报告",
        "设计规范",
        "技术规范",
        "标准",
        "法规",
        "BOM",
        "DFMEA",
        "PFMEA",
        "8D",
        "问题单",
        "质量问题",
        "工艺",
        "流程",
        "SOP",
        "验收",
        "评审",
    ],
    "project_phase": [
        "立项",
        "概念",
        "开发",
        "DV",
        "PV",
        "PPAP",
        "SOP",
        "量产",
        "售后",
        "召回",
    ],
}


def _as_bool(value, default=False):
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return bool(value)
    if isinstance(value, str):
        lowered = value.strip().lower()
        if lowered in {"1", "true", "yes", "y", "on", "enabled"}:
            return True
        if lowered in {"0", "false", "no", "n", "off", "disabled"}:
            return False
    return default


def _safe_int(value, default, minimum=1, maximum=20):
    try:
        parsed = int(value)
    except Exception:
        parsed = default
    return max(minimum, min(parsed, maximum))


def _safe_float(value, default=0.0, minimum=0.0, maximum=1.0):
    try:
        parsed = float(value)
    except Exception:
        parsed = default
    return max(minimum, min(parsed, maximum))


def normalize_router_config(config):
    raw_config = config
    if isinstance(raw_config, dict) and (
        "kb_router" in raw_config or "hybrid_kb_router" in raw_config
    ):
        nested_config = raw_config.get("kb_router")
        raw_config = nested_config if nested_config is not None else raw_config.get("hybrid_kb_router")

    if isinstance(raw_config, str):
        stripped = raw_config.strip()
        if stripped.startswith("{"):
            try:
                raw_config = json.loads(stripped)
            except Exception:
                logging.exception("Failed to parse KB router config JSON.")
                raw_config = {}
        else:
            raw_config = {"enabled": _as_bool(stripped, False)}

    if isinstance(raw_config, bool):
        raw_config = {"enabled": raw_config}
    elif raw_config is None:
        raw_config = {}
    elif not isinstance(raw_config, dict):
        raw_config = {}

    normalized = dict(DEFAULT_ROUTER_CONFIG)
    normalized.update(raw_config)
    normalized["enabled"] = _as_bool(normalized.get("enabled"), False)
    normalized["llm_review"] = _as_bool(normalized.get("llm_review"), True)
    if _as_bool(normalized.get("rule_only"), False):
        normalized["llm_review"] = False
    normalized["fallback_on_low_confidence"] = _as_bool(
        normalized.get("fallback_on_low_confidence"),
        True,
    )
    normalized["max_candidates"] = _safe_int(normalized.get("max_candidates"), 5, 1, 20)
    normalized["max_selected"] = _safe_int(normalized.get("max_selected"), 3, 1, 10)
    normalized["confidence_threshold"] = _safe_float(
        normalized.get("confidence_threshold"),
        0.6,
        0.0,
        1.0,
    )
    normalized["min_rule_score"] = _safe_float(
        normalized.get("min_rule_score"),
        0.1,
        0.0,
        100.0,
    )
    normalized["pagerank_weight"] = _safe_float(
        normalized.get("pagerank_weight"),
        0.05,
        0.0,
        1.0,
    )
    return normalized


def _safe_text(value):
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    try:
        return json.dumps(value, ensure_ascii=False)
    except Exception:
        return str(value)


def _contains_cjk(text):
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def _split_terms(text):
    text = _safe_text(text)
    terms = []
    for token in re.findall(r"[a-zA-Z][a-zA-Z0-9_./+-]{1,}|[0-9]+(?:\.[0-9]+)?|[\u4e00-\u9fff]{2,}", text):
        token = token.strip(" .,/\\|;:，。；：、()[]{}<>《》\"'`")
        if not token:
            continue
        lowered = token.lower()
        if lowered in STOP_TERMS or token in STOP_TERMS:
            continue
        if _contains_cjk(token):
            if len(token) > 32:
                continue
        elif len(token) < 2 or len(token) > 48:
            continue
        terms.append(token)
    return terms


def _add_weighted_terms(weighted_terms, terms, weight):
    for term in terms:
        key = term.lower()
        weighted_terms[key] = max(weighted_terms.get(key, 0.0), weight)


def _collect_route_config_values(value, key_hint="", values=None, depth=0):
    values = values if values is not None else []
    if depth > 4 or len(values) >= 80:
        return values

    route_key = any(marker in (key_hint or "").lower() for marker in ROUTE_META_KEYS)
    if isinstance(value, dict):
        for key, item in value.items():
            child_key = f"{key_hint}.{key}" if key_hint else str(key)
            if route_key or any(marker in str(key).lower() for marker in ROUTE_META_KEYS):
                _collect_route_config_values(item, child_key, values, depth + 1)
        return values

    if isinstance(value, (list, tuple, set)):
        for item in value:
            _collect_route_config_values(item, key_hint, values, depth + 1)
        return values

    if route_key and value not in (None, "", [], {}):
        values.append(_safe_text(value))
    return values


def _kb_id(kb):
    return _safe_text(getattr(kb, "id", "")).strip()


def build_kb_profile(kb):
    name = _safe_text(getattr(kb, "name", ""))
    description = _safe_text(getattr(kb, "description", ""))
    parser_id = _safe_text(getattr(kb, "parser_id", ""))
    language = _safe_text(getattr(kb, "language", ""))
    parser_config = getattr(kb, "parser_config", {}) or {}
    route_config_values = _collect_route_config_values(parser_config)

    weighted_terms = {}
    _add_weighted_terms(weighted_terms, _split_terms(name), 3.0)
    _add_weighted_terms(weighted_terms, _split_terms(description), 1.2)
    _add_weighted_terms(weighted_terms, _split_terms(" ".join(route_config_values)), 3.5)
    _add_weighted_terms(weighted_terms, _split_terms(parser_id), 0.4)
    _add_weighted_terms(weighted_terms, _split_terms(language), 0.2)

    profile_text = " ".join(
        [name, description, parser_id, language, " ".join(route_config_values)]
    ).lower()
    return {
        "kb_id": _kb_id(kb),
        "name": name,
        "description": description,
        "parser_id": parser_id,
        "pagerank": getattr(kb, "pagerank", 0) or 0,
        "profile_text": profile_text,
        "weighted_terms": weighted_terms,
    }


def extract_query_entities(question):
    question = _safe_text(question)
    lower_question = question.lower()
    entities = {}
    for category, terms in QUERY_ENTITY_TERMS.items():
        matched = []
        for term in terms:
            if term.lower() in lower_question:
                matched.append(term)
        if matched:
            entities[category] = matched

    model_codes = re.findall(r"\b[a-zA-Z]{1,6}[-_]?\d{1,5}[a-zA-Z0-9_-]*\b", question)
    if model_codes:
        entities["model_or_code"] = list(dict.fromkeys(model_codes))

    standards = re.findall(
        r"\b(?:GB/T|GB|ISO|SAE|QC/T|DIN|JIS|ECE|UN R)[ -]?[A-Z0-9./-]+\b",
        question,
        flags=re.IGNORECASE,
    )
    if standards:
        entities["standard_code"] = list(dict.fromkeys(standards))

    return entities


def _score_profile(question, query_terms, entities, profile, pagerank_weight):
    lower_question = _safe_text(question).lower()
    score = 0.0
    semantic_score = 0.0
    matched_terms = []
    matched_entities = {}

    for term_key, weight in profile["weighted_terms"].items():
        term = term_key
        term_hit = False
        if term and term in lower_question:
            term_hit = True
            term_score = weight + min(len(term) / 20.0, 1.0)
        elif term in query_terms:
            term_hit = True
            term_score = weight * 0.7
        else:
            term_score = 0.0

        if term_hit:
            score += term_score
            semantic_score += term_score
            matched_terms.append(term)

    profile_text = profile.get("profile_text", "")
    for category, values in entities.items():
        for value in values:
            lowered = value.lower()
            if lowered and lowered in profile_text:
                matched_entities.setdefault(category, []).append(value)
                score += 4.0
                semantic_score += 4.0

    try:
        pagerank = float(profile.get("pagerank") or 0)
    except Exception:
        pagerank = 0.0
    if pagerank > 0:
        score += min(pagerank, 10.0) * pagerank_weight

    matched_terms = list(dict.fromkeys(matched_terms))[:12]
    return {
        "kb_id": profile["kb_id"],
        "name": profile["name"],
        "score": round(score, 4),
        "semantic_score": round(semantic_score, 4),
        "matched_terms": matched_terms,
        "matched_entities": matched_entities,
        "pagerank": profile.get("pagerank", 0),
    }


def _rule_confidence(scored_items):
    positives = [item for item in scored_items if item.get("semantic_score", 0) > 0]
    if not positives:
        return 0.0

    top = positives[0]
    top_score = float(top.get("score", 0.0))
    second_score = float(positives[1].get("score", 0.0)) if len(positives) > 1 else 0.0
    coverage = min(top_score / 12.0, 0.4)
    separation = min(max(top_score - second_score, 0.0) / max(top_score, 1.0), 0.25)
    evidence = min(len(top.get("matched_terms", [])) / 8.0, 0.15)
    return round(min(0.9, 0.35 + coverage + separation + evidence), 3)


def _fallback_decision(original_ids, reason, enabled=False, entities=None, scored_items=None):
    return {
        "enabled": enabled,
        "route_type": "hybrid_kb_router",
        "selected_kb_ids": original_ids,
        "candidate_kb_ids": original_ids,
        "original_kb_ids": original_ids,
        "confidence": 0.0,
        "fallback": True,
        "fallback_reason": reason,
        "reason": reason,
        "matched_entities": entities or {},
        "rule_scores": (scored_items or [])[:8],
        "llm_reviewed": False,
    }


def _extract_json_object(answer):
    answer = re.sub(r"^.*?</think>", "", answer or "", flags=re.DOTALL).strip()
    answer = re.sub(r"^```(?:json)?", "", answer, flags=re.IGNORECASE).strip()
    answer = re.sub(r"```$", "", answer).strip()
    match = re.search(r"\{[\s\S]*\}", answer)
    if not match:
        return {}
    try:
        return json.loads(match.group(0))
    except Exception:
        logging.exception("Failed to parse KB router LLM JSON: %s", answer[:500])
        return {}


def _llm_review_route(chat_mdl, question, candidates, max_selected, fallback_confidence):
    candidate_ids = {item["kb_id"] for item in candidates}
    candidate_payload = [
        {
            "kb_id": item["kb_id"],
            "name": item.get("name", ""),
            "score": item.get("score", 0),
            "matched_terms": item.get("matched_terms", [])[:8],
            "matched_entities": item.get("matched_entities", {}),
        }
        for item in candidates
    ]
    system_prompt = """
你是企业 RAG 的知识库路由复核器。请根据用户问题和候选知识库，选择最应该检索的知识库。

要求：
1. 只能从候选 kb_id 中选择，最多选择 {max_selected} 个。
2. 如果问题需要多个库联合回答，可以选择多个。
3. 如果候选都不可靠，返回空数组并给出低置信度。
4. 只输出 JSON，不要输出解释性正文。

JSON 格式：
{{
  "selected_kb_ids": ["kb_id"],
  "confidence": 0.0,
  "reason": "简短原因",
  "matched_entities": {{}}
}}
""".strip().format(max_selected=max_selected)
    user_payload = {
        "question": question,
        "candidates": candidate_payload,
    }
    try:
        answer = chat_mdl.chat(
            system_prompt,
            [{"role": "user", "content": json.dumps(user_payload, ensure_ascii=False)}],
            {"temperature": 0.05, "top_p": 0.2, "max_tokens": 512},
            with_reasoning=False,
        )
        if isinstance(answer, tuple):
            answer = answer[0]
        parsed = _extract_json_object(answer)
    except Exception:
        logging.exception("KB router LLM review failed.")
        return None

    selected_ids = []
    for kb_id in parsed.get("selected_kb_ids", []) or []:
        kb_id = _safe_text(kb_id).strip()
        if kb_id in candidate_ids and kb_id not in selected_ids:
            selected_ids.append(kb_id)
        if len(selected_ids) >= max_selected:
            break

    if not selected_ids:
        return {
            "selected_kb_ids": [],
            "confidence": _safe_float(parsed.get("confidence"), 0.0, 0.0, 1.0),
            "reason": _safe_text(parsed.get("reason", "LLM review returned no KB.")),
            "matched_entities": parsed.get("matched_entities") if isinstance(parsed.get("matched_entities"), dict) else {},
        }

    return {
        "selected_kb_ids": selected_ids,
        "confidence": _safe_float(parsed.get("confidence"), fallback_confidence, 0.0, 1.0),
        "reason": _safe_text(parsed.get("reason", "LLM reviewed candidate KBs.")),
        "matched_entities": parsed.get("matched_entities") if isinstance(parsed.get("matched_entities"), dict) else {},
    }


def route_knowledge_bases(question, kbs, chat_mdl=None, config=None):
    original_kbs = list(kbs or [])
    original_ids = [_kb_id(kb) for kb in original_kbs if _kb_id(kb)]
    router_config = normalize_router_config(config)

    if not router_config["enabled"]:
        return original_kbs, _fallback_decision(original_ids, "router_disabled", enabled=False)
    if len(original_kbs) <= 1:
        return original_kbs, _fallback_decision(original_ids, "single_or_empty_kb", enabled=True)
    if not (question or "").strip():
        return original_kbs, _fallback_decision(original_ids, "empty_question", enabled=True)

    entities = extract_query_entities(question)
    query_terms = set(term.lower() for term in _split_terms(question))
    profiles = [build_kb_profile(kb) for kb in original_kbs]
    scored_items = [
        _score_profile(
            question,
            query_terms,
            entities,
            profile,
            router_config["pagerank_weight"],
        )
        for profile in profiles
    ]
    scored_items.sort(
        key=lambda item: (
            item.get("semantic_score", 0.0),
            item.get("score", 0.0),
            item.get("pagerank", 0),
        ),
        reverse=True,
    )

    positives = [
        item for item in scored_items
        if item.get("semantic_score", 0.0) >= router_config["min_rule_score"]
    ]
    if not positives:
        decision = _fallback_decision(
            original_ids,
            "no_rule_match",
            enabled=True,
            entities=entities,
            scored_items=scored_items,
        )
        logging.info("Hybrid KB router fallback: %s", decision)
        return original_kbs, decision

    max_candidates = min(router_config["max_candidates"], len(positives))
    max_selected = min(router_config["max_selected"], len(original_kbs))
    candidates = positives[:max_candidates]
    selected_ids = [item["kb_id"] for item in candidates[:max_selected]]
    confidence = _rule_confidence(candidates)
    reason = "rule_match"
    llm_reviewed = False
    llm_entities = {}

    if router_config["llm_review"] and chat_mdl and len(candidates) > 1:
        llm_decision = _llm_review_route(
            chat_mdl,
            question,
            candidates,
            max_selected,
            confidence,
        )
        if llm_decision is not None:
            llm_reviewed = True
            selected_ids = llm_decision["selected_kb_ids"]
            confidence = llm_decision["confidence"]
            reason = llm_decision["reason"] or "llm_review"
            llm_entities = llm_decision.get("matched_entities") or {}

    if not selected_ids:
        decision = _fallback_decision(
            original_ids,
            "empty_selection",
            enabled=True,
            entities=entities,
            scored_items=scored_items,
        )
        decision["llm_reviewed"] = llm_reviewed
        logging.info("Hybrid KB router fallback: %s", decision)
        return original_kbs, decision

    if (
        router_config["fallback_on_low_confidence"]
        and confidence < router_config["confidence_threshold"]
    ):
        decision = _fallback_decision(
            original_ids,
            "low_confidence",
            enabled=True,
            entities=entities,
            scored_items=scored_items,
        )
        decision["confidence"] = confidence
        decision["llm_reviewed"] = llm_reviewed
        decision["reason"] = reason
        logging.info("Hybrid KB router fallback: %s", decision)
        return original_kbs, decision

    kb_by_id = {_kb_id(kb): kb for kb in original_kbs}
    selected_kbs = [kb_by_id[kb_id] for kb_id in selected_ids if kb_id in kb_by_id]
    if not selected_kbs:
        decision = _fallback_decision(
            original_ids,
            "selected_kb_not_found",
            enabled=True,
            entities=entities,
            scored_items=scored_items,
        )
        logging.info("Hybrid KB router fallback: %s", decision)
        return original_kbs, decision

    decision = {
        "enabled": True,
        "route_type": "hybrid_kb_router",
        "selected_kb_ids": [_kb_id(kb) for kb in selected_kbs],
        "candidate_kb_ids": [item["kb_id"] for item in candidates],
        "original_kb_ids": original_ids,
        "confidence": confidence,
        "fallback": False,
        "fallback_reason": "",
        "reason": reason,
        "matched_entities": llm_entities or entities,
        "rule_scores": scored_items[:8],
        "llm_reviewed": llm_reviewed,
    }
    logging.info("Hybrid KB router decision: %s", decision)
    return selected_kbs, decision
