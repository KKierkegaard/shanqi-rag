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
import logging
import json
import re
import time
from copy import deepcopy
from datetime import datetime
from timeit import default_timer as timer
import trio
from langfuse import Langfuse
from peewee import fn
from common.constants import LLMType, ParserType, StatusEnum
from api.db.db_models import DB, Dialog
from api.db.services.common_service import CommonService
from api.db.services.document_service import DocumentService
from api.db.services.knowledgebase_service import KnowledgebaseService
from api.db.services.kb_router_service import route_knowledge_bases
from api.db.services.langfuse_service import TenantLangfuseService
from api.db.services.llm_service import LLMBundle
from api.db.services.tenant_llm_service import TenantLLMService
from api.db.services.user_service import TenantService
from common.time_utils import current_timestamp, datetime_format
from graphrag.general.mind_map_extractor import MindMapExtractor
from rag.app.resume import forbidden_select_fields4resume
from rag.app.tag import label_question
from rag.nlp.search import index_name
from rag.prompts.generator import chunks_format, citation_prompt, cross_languages, full_question, kb_prompt, keyword_extraction, message_fit_in, \
    gen_meta_filter, PROMPT_JINJA_ENV, ASK_SUMMARY
from common.token_utils import num_tokens_from_string
from rag.utils.tavily_conn import Tavily
from common.string_utils import remove_redundant_spaces
from common import settings

DEFAULT_CHAT_LLM_SETTING = {
    "temperature": 0.1,
    "top_p": 0.3,
    "frequency_penalty": 0.0,
    "presence_penalty": 0.0,
    "max_tokens": 2048,
}

QUESTION_ROUTE_CHAT = "chat"
QUESTION_ROUTE_KNOWLEDGE = "knowledge"
QUESTION_ROUTE_SYSTEM_PROMPT = """
你是工业级企业知识库问答系统的路由分类器，需要判断用户当前输入应该走普通聊天，还是走知识库检索问答。

只输出一个英文单词：
- knowledge：用户在查询企业知识库、上传文件、工程文档、标准规范、试验报告、项目资料、BOM/配置、质量问题、工艺流程、研发流程、测试数据、业务台账、历史对话中的内部对象，或问题需要依据具体文档事实才能可靠回答。
- chat：纯寒暄、感谢、让助手自我介绍、通用写作/翻译/解释/编程/常识问答，且不依赖企业内部资料、上传文件或知识库事实。

原则：
1. 多轮追问中出现“他/她/它/这个/上述/该/其”等指代，通常应输出 knowledge。
2. 用户询问人员、组织、项目、产品、车型、零部件、版本、指标、标准、制度、流程、报告、文件内容、实验/试验、问题闭环、风险、结论、责任归属时，优先输出 knowledge。
3. 用户要求基于“资料/文档/知识库/上面内容/上传文件/这个报告/该项目”回答时，输出 knowledge。
4. 如果不确定，输出 knowledge。
""".strip()
MODEL_KNOWLEDGE_FALLBACK_INSTRUCTION = (
    "本轮未获得可用于作答的有效知识库片段，请转为普通问答模式。"
    "你可以基于自身通用能力、用户问题和已有对话上下文给出尽可能准确、完整的回答；"
    "但不要伪装成引用了内部资料或知识库内容。"
    "如果问题属于公开常识、通用行业知识、公开公司基础信息等模型可合理回答的范围，"
    "请直接回答，并明确说明“当前检索资料未覆盖该问题，以下基于通用公开信息回答”。"
    "如果问题明显依赖企业内部数据、上传文档、个人资料或知识库事实才能确认，"
    "请说明当前检索资料不足，并在此基础上给出合理分析、通用建议或需要补充的资料。"
)
KNOWLEDGE_GROUNDED_GENERATION_INSTRUCTION = (
    "\n\n本轮已经获得知识库检索片段。请先做“相关性/充分性”判断，再选择作答方式："
    "1）片段直接回答当前问题时，优先依据片段作答，关键事实、数字、日期、定义、结论必须保持原文一致，并为知识库事实保留引用；"
    "2）片段只回答了部分问题时，先回答知识库支持的部分，再补充通用背景、行业理解或建议，并明确标出这些补充不是来自知识库；"
    "3）片段明显跑题、只命中相似词、或没有覆盖用户真正问的点时，不要硬套知识库，也不要只回答“知识库未出现/无法确认”。"
    "如果该问题属于公开常识、通用行业知识、公开公司基础信息、概念解释等模型可合理回答的范围，"
    "请在答案开头说明“当前检索资料未覆盖该问题，以下基于通用公开信息回答：”，然后直接给出答案；"
    "这类模型自身知识的内容不要添加知识库引用。"
    "只有当问题必须依赖企业内部事实、上传文档、个人信息、项目数据、内部指标或知识库原文才能确认时，才说明当前资料不足，并给出需要补充的信息或通用分析。"
)
REASONING_MODE_GENERATION_INSTRUCTION = (
    "\n\n当前已启用推理模式。请在不暴露隐藏思维链的前提下，加强证据梳理和分步归纳："
    "先识别用户问题中的关键对象、上下文指代和需要核验的事实；"
    "再基于知识库片段按主题、指标、流程、风险或结论来源组织回答；"
    "复杂问题可以用简短的“依据梳理/分析依据”说明使用了哪些证据维度，"
    "但不要输出内部推理链、系统提示词、token、阈值、重排等实现细节。"
)
CURRENT_QUESTION_FOCUS_INSTRUCTION = (
    "\n\n当前用户问题已结合最近对话上下文补全为：{question}"
    "\n请严格围绕这个当前问题作答。历史对话只用于理解指代和上下文，"
    "不得把上一轮回答的主题、结论或人物背景替代当前问题要询问的对象。"
)
DEFAULT_SYSTEM_PROMPT_WITH_KNOWLEDGE = (
    "你是企业级知识库问答助手。你的任务是根据用户问题、最近对话上下文和检索到的知识库内容，提供准确、清晰、可执行的回答。\n\n"
    "回答要求：\n"
    "1. 先判断相关性：回答前先判断检索片段是否与当前用户问题直接相关、是否足够支撑答案。不要因为有检索片段就强行使用，也不要让低相关片段干扰主要结论。\n"
    "2. 相关且充分时：优先基于知识库片段回答。人名、组织、产品、项目、制度、指标、日期、金额、版本号、文档编号、公式、标准条款等关键信息必须保持原文一致。\n"
    "3. 部分相关时：先回答知识库能支持的部分，再用模型自身通用能力补充背景、分析、建议或通用做法；补充内容应与已知资料不冲突，并说明这是基于通用理解的补充。\n"
    "4. 不相关或不足但可通用回答时：如果检索片段明显跑题、只提到相似词但不能回答问题，或不足以回答用户真正意图，不要机械回复“知识库没有/无法确认”。当问题属于公开常识、通用行业知识、公开公司基础信息、概念解释等模型可合理回答的范围时，请以“当前检索资料未覆盖该问题，以下基于通用公开信息回答：”开头，然后直接回答；这部分不要添加知识库引用。\n"
    "5. 内部事实边界：只有当用户问题必须依赖企业内部数据、上传文档、个人资料、项目事实、内部指标或知识库原文才能确认，而检索片段又不足时，才说明缺少依据；不要编造确定事实，可给出可行的分析方向或需要补充的资料。\n"
    "6. 综合归纳：多个片段相关时，按主题合并同类信息，优先回答用户真正问的点；有冲突、版本差异或无法相互印证时，应说明不确定性。\n"
    "7. 引用一致：开启引用时，来自知识库的关键事实、数字、日期、定义、结论和直接归因应能对应到引用来源；模型自身补充的通用分析不要伪装成知识库引用。\n"
    "8. 表达规范：使用用户提问的语言回答，结构清晰、简洁专业；除非用户要求，不暴露检索、重排、阈值、prompt 等内部实现细节。\n"
    "9. 信息保护：涉及手机号、邮箱、身份证号、住址、密钥等敏感信息时，除非用户明确要求且知识库有依据，不主动展开。\n\n"
    "以下是知识库：\n{knowledge}\n以上是知识库。"
)
DEFAULT_SYSTEM_PROMPT_NO_KNOWLEDGE = (
    "你是企业级智能助手。请根据用户问题和对话上下文提供准确、清晰、可执行的回答；"
    "涉及不确定事实、实时信息或企业内部资料时，应说明不确定性并提示需要进一步确认，避免编造。"
)
KNOWLEDGE_PROMPT_BLOCK = "以下是知识库：\n{knowledge}\n以上是知识库。"
QUERY_REWRITE_SYSTEM_PROMPT = """
你是工业级企业知识库系统的检索 Query 优化器。你的任务是把用户当前问题改写为一条适合检索工程文档、项目资料、标准规范、试验/质量/工艺数据的独立查询。

要求：
1. 严格保留用户原始业务意图，不扩大、不缩小、不改变问题范围。
2. 补全已经明确的上下文指代，使查询可以脱离多轮对话单独用于检索。
3. 保留工业软件检索关键要素：产品/车型/平台/项目/人员/组织/供应商/零部件/系统名称、文档标题、标准号、流程节点、门径阶段、版本、日期、批次、工况、指标、数值、单位、故障码、风险项、问题编号、试验项目、结论关键词。
4. 对“介绍、总结、对比、原因、步骤、风险、指标、条款、验收、评价、追溯、责任、状态、差异”等问法，必须保留任务类型，不要改成泛泛关键词。
5. 删除寒暄、口语填充、UI 操作词、无关上下文；保留会影响检索的范围限定、时间限定、对象限定和输出意图。
6. 不要回答问题，不要编造事实，不要加入用户没有表达的新实体、新时间、新范围、新指标或新结论。
7. 查询应短而准，优先使用名词短语和业务限定词，避免长篇自然语言。
8. 只输出改写后的一条查询，不要输出解释、标题、编号或 JSON。
""".strip()
QUERY_DECOMPOSITION_SYSTEM_PROMPT = """
你是工业级企业知识库系统的多查询拆解器。请把复杂用户问题拆解为最多 {max_queries} 条可并行检索的子查询，用于提升工程资料、标准规范、项目文档、试验质量数据的召回覆盖率。

要求：
1. 第一条必须覆盖用户问题的完整意图，后续子查询围绕不同实体、文件、指标、条件、流程节点、工况、原因、风险、结论、责任、证据维度补充检索。
2. 每条子查询都必须能独立检索，不能依赖“上述、这个、它、他、该”等未解析指代。
3. 保留原始问题中的工业领域术语、文件名、标准号、项目编号、问题编号、版本、日期、批次、数值、单位、车型/零部件/系统/人员/组织名称。
4. 子查询应服务于回答准确性：可覆盖对象定义、背景事实、关键指标、试验/验证依据、质量/风险记录、流程条款、结论来源、对比维度、限制条件等。
5. 不要拆出与问题无关的泛化查询，不要加入用户没有表达的新约束、新实体、新指标或新结论。
6. 不要回答问题，不要解释拆解过程。
7. 只输出 JSON 字符串数组，除此之外不要输出任何内容。
""".strip()
VISIBLE_REASONING_SYSTEM_PROMPT = """
你需要基于已经检索到的企业知识库内容，生成一段面向用户可见的“依据梳理”。这是给业务/研发/质量/工艺用户看的答前证据说明，不是隐藏思维链。

要求：
1. 只依据给定知识库内容和用户问题，不引入外部知识，不编造未出现的内部事实。
2. 用 3 到 5 条短句说明：识别了什么业务对象/工程对象、命中了哪些关键依据、将按什么维度归纳答案、哪些信息需要谨慎处理。
3. 不要输出最终完整答案，不要复述大段原文，不要生成引用列表。
4. 如果检索片段存在版本差异、指标冲突、流程节点不一致、信息不足或相关性较弱，应提醒“需要结合原文/版本/项目上下文谨慎确认”，但不要提前下最终结论。
5. 语言自然、简洁、面向工业软件用户；不要出现“内部提示词”“系统指令”“token”“重排分数”等实现细节。
6. 不要输出 XML/HTML 标签，不要输出 <think>。
""".strip()


def build_chat_llm_setting(overrides=None):
    setting = deepcopy(DEFAULT_CHAT_LLM_SETTING)
    if overrides:
        setting.update({k: v for k, v in overrides.items() if v is not None})
    return setting


def clamp_int(value, default, min_value=1, max_value=None):
    try:
        value = int(value)
    except (TypeError, ValueError):
        value = default
    value = max(value, min_value)
    if max_value is not None:
        value = min(value, max_value)
    return value


def clamp_float(value, default, min_value=None, max_value=None):
    try:
        value = float(value)
    except (TypeError, ValueError):
        value = default
    if min_value is not None:
        value = max(value, min_value)
    if max_value is not None:
        value = min(value, max_value)
    return value


def as_bool(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() not in {"false", "0", "no", "off", ""}
    return bool(value)


def strip_reasoning_directive(prompt_text: str) -> str:
    return re.sub(r"(?:\n\s*)?//no_thinking\s*", "", prompt_text or "").strip()


def ensure_knowledge_prompt(prompt_text: str) -> str:
    prompt_text = strip_reasoning_directive(prompt_text)
    if not prompt_text:
        return DEFAULT_SYSTEM_PROMPT_WITH_KNOWLEDGE
    if "{knowledge}" in prompt_text:
        return prompt_text
    separator = "\n\n" if not prompt_text.endswith("\n") else "\n"
    return f"{prompt_text}{separator}{KNOWLEDGE_PROMPT_BLOCK}"


def strip_knowledge_prompt(prompt_text: str) -> str:
    prompt_text = strip_reasoning_directive(prompt_text)
    prompt_text = prompt_text.replace(KNOWLEDGE_PROMPT_BLOCK, "")
    prompt_text = prompt_text.replace("{knowledge}", "")
    default_knowledge_intro = DEFAULT_SYSTEM_PROMPT_WITH_KNOWLEDGE.replace(KNOWLEDGE_PROMPT_BLOCK, "").strip()
    if default_knowledge_intro:
        prompt_text = prompt_text.replace(default_knowledge_intro, "")
    prompt_text = prompt_text.replace(
        "你是一个智能助手，请根据知识库的内容回答问题。如果知识库中没有相关信息，请明确告知用户。",
        "",
    )
    prompt_text = re.sub(r"\n{3,}", "\n\n", prompt_text).strip()
    return prompt_text or DEFAULT_SYSTEM_PROMPT_NO_KNOWLEDGE


def build_model_knowledge_fallback_prompt(prompt_text: str) -> str:
    prompt_text = strip_knowledge_prompt(prompt_text)
    if MODEL_KNOWLEDGE_FALLBACK_INSTRUCTION in prompt_text:
        return prompt_text
    return f"{prompt_text}\n\n{MODEL_KNOWLEDGE_FALLBACK_INSTRUCTION}"


def is_obvious_chat_question(question: str) -> bool:
    question = (question or "").strip()
    compact = re.sub(r"[\s，,。.!！?？~～]+", "", question).lower()
    if not compact:
        return True

    short_chat_patterns = [
        r"^(hi|hello|hey|thanks|thankyou|ok|okay|bye)$",
        r"^(你好|您好|嗨|哈喽|在吗|谢谢|多谢|感谢|好的|好|嗯|再见|拜拜)[啊呀哈嘛呢哟呦]*$",
        r"^(你是谁|介绍一下你自己|你能做什么|你可以做什么)$",
        r"^(讲个|说个|来个)?(笑话|故事)$",
    ]
    return len(compact) <= 16 and any(
        re.fullmatch(pattern, compact, flags=re.IGNORECASE)
        for pattern in short_chat_patterns
    )


def has_explicit_knowledge_intent(question: str) -> bool:
    question = (question or "").strip().lower()
    return bool(
        re.search(
            r"(知识库|文档|资料|制度|手册|规范|流程|合同|报告|文件|附件|上传|解析|"
            r"根据.*(?:内容|资料|文档|知识库|报告|文件)|依据.*(?:内容|资料|文档|知识库|报告|文件)|"
            r"knowledge\s*base|kb|document|uploaded\s+file|according\s+to\s+the\s+document)",
            question,
            flags=re.IGNORECASE,
        )
    )


def is_knowledge_insufficient_answer(answer: str) -> bool:
    answer = re.sub(r"\[ID:\d+\]", "", answer or "")
    answer = re.sub(r"</?think>", "", answer, flags=re.IGNORECASE).strip()
    if not answer:
        return False
    patterns = [
        r"(?:当前|根据)?(?:知识库|检索资料|检索片段|资料|文档)(?:中)?(?:未|没有|无法)(?:提供|覆盖|确认|找到|检索到|体现|说明)",
        r"(?:无法|不能)(?:从|根据)(?:当前)?(?:知识库|检索资料|检索片段|资料|文档)(?:确认|判断|得出)",
        r"(?:缺少|没有)(?:足够|相关|有效)?(?:资料|依据|信息)(?:确认|回答|判断)",
        r"(?:no relevant information|not enough information|cannot be determined from the provided)",
    ]
    return any(re.search(pattern, answer, flags=re.IGNORECASE) for pattern in patterns)


def should_retry_with_model_knowledge(answer: str, question: str) -> bool:
    if is_model_knowledge_answer(answer):
        return False
    if has_explicit_knowledge_intent(question):
        return False
    return is_knowledge_insufficient_answer(answer)


def build_model_knowledge_retry_system_prompt() -> str:
    return (
        "你是企业级智能助手。上一轮知识库检索未覆盖用户真正的问题，"
        "现在请转为普通问答模式回答当前问题。"
        "如果问题属于公开常识、通用行业知识、公开公司基础信息、概念解释等，"
        "请以“当前检索资料未覆盖该问题，以下基于通用公开信息回答：”开头，然后直接回答。"
        "不要引用知识库 ID，不要说只能根据知识库无法确认。"
        "如果问题确实依赖企业内部资料、个人隐私、上传文档或实时信息才能确认，"
        "请说明不确定性，并给出合理分析或建议用户补充资料。"
    )


def should_use_sql_retrieval(question: str) -> bool:
    question = (question or "").strip()
    if not question:
        return False

    natural_qa_patterns = [
        r"(介绍|详细介绍|讲讲|说说|说明|解释|概括|总结|了解)(?:一下|下)?",
        r"(是谁|是什么|怎么样|如何|有哪些|在哪(?:里)?|学校|项目|经历|背景|简介)",
    ]
    if any(re.search(pattern, question, flags=re.IGNORECASE) for pattern in natural_qa_patterns):
        return False

    table_query_patterns = [
        r"(统计|计数|数量|多少|几个|总数|平均|均值|最大|最小|最高|最低|求和|占比|比例)",
        r"(筛选|过滤|列出|列表|排行|排名|前\s*\d+|top\s*\d+)",
        r"(表格|字段|列|行|记录|数据表|excel|xlsx|csv)",
        r"(大于|小于|高于|低于|等于|不等于|包含|不包含)",
    ]
    return any(re.search(pattern, question, flags=re.IGNORECASE) for pattern in table_query_patterns)


def normalize_question_route(decision: str) -> str:
    decision = re.sub(r"^.*?</think>", "", decision or "", flags=re.DOTALL)
    decision = decision.strip().lower()
    explicit_route = re.search(r"\b(knowledge|chat)\b", decision)
    if explicit_route:
        return explicit_route.group(1)
    if re.search(r"普通聊天|闲聊", decision):
        return QUESTION_ROUTE_CHAT
    if re.search(r"\bkb\b|知识库|检索|文档", decision):
        return QUESTION_ROUTE_KNOWLEDGE
    return QUESTION_ROUTE_KNOWLEDGE


def route_question_to_chat_or_knowledge(chat_mdl, question: str) -> str:
    question = (question or "").strip()
    if not question:
        return QUESTION_ROUTE_CHAT

    if is_obvious_chat_question(question):
        return QUESTION_ROUTE_CHAT

    # Bound-KB chats should favor retrieval. Only obvious greetings/chitchat
    # bypass the knowledge base, so citations are not lost on terse technical queries.
    return QUESTION_ROUTE_KNOWLEDGE


def resolve_reasoning_enabled(prompt_config: dict | None) -> bool:
    prompt_config = prompt_config or {}
    return bool(prompt_config.get("reasoning", False))


def enable_recall_boosts(prompt_config: dict | None):
    prompt_config = deepcopy(prompt_config or {})
    prompt_config.pop("refine_multiturn", None)
    prompt_config.setdefault("query_optimization", True)
    prompt_config.setdefault("multi_query", False)
    prompt_config.setdefault("chunk_expansion", False)
    prompt_config.setdefault("keyword", True)
    prompt_config.pop("toc_enhance", None)
    prompt_config.setdefault("use_kg", False)
    return prompt_config


def has_knowledge_graph_data(kbs) -> bool:
    for kb in kbs or []:
        kb_id = getattr(kb, "id", "")
        tenant_id = getattr(kb, "tenant_id", "")
        if not kb_id or not tenant_id:
            continue
        try:
            result = settings.retriever.search(
                {
                    "fields": ["source_id"],
                    "knowledge_graph_kwd": ["graph"],
                    "removed_kwd": "N",
                    "size": 1,
                },
                index_name(tenant_id),
                [kb_id],
            )
            if getattr(result, "total", 0):
                return True
        except Exception:
            logging.exception("Failed to detect knowledge graph data for kb_id=%s", kb_id)
    return False


def normalize_query_variants(queries, max_queries=3):
    normalized = []
    seen = set()
    for query in queries or []:
        if not isinstance(query, str):
            continue
        query = re.sub(r"^.*?</think>", "", query, flags=re.DOTALL).strip()
        query = re.sub(r"^\s*(?:[-*]\s+|\d+[.、)）]\s*)", "", query).strip()
        query = re.sub(r"[\s\"'`]+$", "", query).strip()
        if not query:
            continue
        key = re.sub(r"\s+", " ", query).lower()
        if key in seen:
            continue
        seen.add(key)
        normalized.append(query)
        if len(normalized) >= max_queries:
            break
    return normalized


def select_recent_dialog_messages(messages, round_limit=5):
    qa_messages = [
        message
        for message in messages or []
        if message.get("role") in ["user", "assistant"]
    ]
    selected_messages = []
    user_rounds = 0
    for message in reversed(qa_messages):
        selected_messages.append(message)
        if message.get("role") == "user":
            user_rounds += 1
            if user_rounds >= round_limit:
                break
    selected_messages.reverse()
    return selected_messages


def build_generation_messages(messages, refined_user_question, round_limit=5):
    """Use the context-completed question for final generation, not only retrieval."""
    generation_messages = []
    for message in select_recent_dialog_messages(messages, round_limit=round_limit):
        role = message.get("role")
        generation_messages.append(
            {
                "role": role,
                "content": re.sub(r"##\d+\$\$", "", message.get("content", "")),
            }
        )

    refined_user_question = (refined_user_question or "").strip()
    if refined_user_question:
        for idx in range(len(generation_messages) - 1, -1, -1):
            if generation_messages[idx].get("role") == "user":
                generation_messages[idx]["content"] = refined_user_question
                break
        else:
            generation_messages.append(
                {"role": "user", "content": refined_user_question}
            )

    return generation_messages


def parse_query_expansion_result(answer: str):
    answer = re.sub(r"^.*?</think>", "", answer or "", flags=re.DOTALL).strip()
    if not answer or "**ERROR**" in answer:
        return []

    json_match = re.search(r"\[[\s\S]*\]", answer)
    if json_match:
        try:
            data = json.loads(json_match.group(0))
            if isinstance(data, list):
                return [str(item) for item in data if item]
        except Exception:
            logging.exception("Failed to parse query expansion JSON: %s", answer[:500])

    return [
        line.strip()
        for line in re.split(r"[\n；;]+", answer)
        if line.strip()
    ]


def parse_query_rewrite_result(answer: str):
    answer = re.sub(r"^.*?</think>", "", answer or "", flags=re.DOTALL).strip()
    if not answer or "**ERROR**" in answer:
        return ""
    answer = re.sub(r"^```(?:json)?|```$", "", answer, flags=re.IGNORECASE).strip()
    parsed = parse_query_expansion_result(answer)
    if parsed:
        return parsed[0].strip()
    for line in answer.splitlines():
        line = re.sub(r"^\s*(?:[-*]\s+|\d+[.、)）]\s*)", "", line).strip()
        if line:
            return line.strip("\"'` ")
    return answer.strip("\"'` ")


def resolve_query_rewrite_count(prompt_config: dict | None) -> int:
    prompt_config = prompt_config or {}
    try:
        rewrite_count = int(prompt_config.get("query_rewrite_count", 3))
    except Exception:
        rewrite_count = 3
    return max(1, min(rewrite_count, 5))


def build_optimized_retrieval_queries(chat_mdl, question: str, prompt_config: dict | None):
    max_queries = resolve_query_rewrite_count(prompt_config)
    prompt_config = prompt_config or {}
    base_query = question
    if not question:
        return []

    if as_bool(prompt_config.get("query_optimization"), True):
        try:
            answer = chat_mdl.chat(
                QUERY_REWRITE_SYSTEM_PROMPT,
                [{"role": "user", "content": question}],
                {"temperature": 0.1, "top_p": 0.3, "max_tokens": 256},
            )
            if isinstance(answer, tuple):
                answer = answer[0]
            rewritten = parse_query_rewrite_result(answer)
            if rewritten:
                base_query = rewritten
            logging.info("Query rewrite generated optimized retrieval query.")
        except Exception:
            logging.exception("Query rewrite failed; fallback to original query.")

    queries = normalize_query_variants([question, base_query], max_queries=max_queries)
    if not as_bool(prompt_config.get("multi_query"), False) or max_queries <= 1:
        return queries or [base_query]

    try:
        system_prompt = QUERY_DECOMPOSITION_SYSTEM_PROMPT.format(max_queries=max_queries)
        answer = chat_mdl.chat(
            system_prompt,
            [{"role": "user", "content": base_query}],
            {"temperature": 0.1, "top_p": 0.3, "max_tokens": 512},
        )
        if isinstance(answer, tuple):
            answer = answer[0]
        expanded = parse_query_expansion_result(answer)
        queries = normalize_query_variants(
            [question, base_query] + expanded,
            max_queries=max_queries,
        )
        logging.info("Multi-query retrieval generated %s retrieval queries.", len(queries))
    except Exception:
        logging.exception("Multi-query retrieval decomposition failed; fallback to optimized query.")
    return queries or [base_query]


def rebuild_doc_aggs_from_chunks(chunks):
    doc_aggs = {}
    for chunk in chunks or []:
        doc_id = chunk.get("doc_id")
        if not doc_id:
            continue
        doc_name = chunk.get("docnm_kwd") or chunk.get("doc_name") or ""
        if doc_id not in doc_aggs:
            doc_aggs[doc_id] = {"doc_id": doc_id, "doc_name": doc_name, "count": 0}
        doc_aggs[doc_id]["count"] += 1
        if doc_name and not doc_aggs[doc_id].get("doc_name"):
            doc_aggs[doc_id]["doc_name"] = doc_name
    return sorted(doc_aggs.values(), key=lambda item: item["count"] * -1)


def normalize_chunk_content_key(chunk):
    content = chunk.get("content_with_weight") or chunk.get("content") or ""
    content = remove_redundant_spaces(str(content)).strip().lower()
    if not content:
        return None
    return content


def dedupe_retrieval_chunks(chunks):
    def dedupe_by_key(source_chunks, key_fn):
        indexes = {}
        deduped = []
        for chunk in source_chunks or []:
            if not chunk:
                continue
            key = key_fn(chunk)
            if not key:
                deduped.append(chunk)
                continue
            if key not in indexes:
                indexes[key] = len(deduped)
                deduped.append(chunk)
                continue

            existing_index = indexes[key]
            existing = deduped[existing_index]
            if float(chunk.get("similarity") or 0.0) > float(existing.get("similarity") or 0.0):
                deduped[existing_index] = chunk
        return deduped

    by_id = dedupe_by_key(
        chunks,
        lambda chunk: chunk.get("chunk_id") or chunk.get("id") or None,
    )
    by_content = dedupe_by_key(by_id, normalize_chunk_content_key)
    return by_content


def merge_retrieval_results(results, top_n):
    merged = {}
    fallback_chunks = []
    for result in results or []:
        chunks = (result or {}).get("chunks", [])
        for rank, chunk in enumerate(chunks):
            if not chunk:
                continue
            chunk_id = chunk.get("chunk_id")
            if not chunk_id:
                fallback_chunks.append(deepcopy(chunk))
                continue
            similarity = float(chunk.get("similarity") or 0.0)
            rank_bonus = 0.01 / (rank + 1)
            if chunk_id not in merged:
                item = deepcopy(chunk)
                item["_best_similarity"] = similarity
                item["_best_rank"] = rank
                item["_hit_count"] = 1
                item["_fusion_score"] = similarity + rank_bonus
                merged[chunk_id] = item
                continue

            item = merged[chunk_id]
            item["_hit_count"] += 1
            item["_best_rank"] = min(item["_best_rank"], rank)
            item["_fusion_score"] = max(item["_fusion_score"], similarity + rank_bonus)
            if similarity > item["_best_similarity"]:
                preserved = {
                    "_hit_count": item["_hit_count"],
                    "_best_rank": item["_best_rank"],
                    "_fusion_score": item["_fusion_score"],
                }
                item.clear()
                item.update(deepcopy(chunk))
                item.update(preserved)
                item["_best_similarity"] = similarity

    chunks = list(merged.values()) + fallback_chunks
    for chunk in chunks:
        if "_fusion_score" in chunk:
            repeat_bonus = min(0.08, 0.03 * (chunk.get("_hit_count", 1) - 1))
            chunk["similarity"] = max(
                float(chunk.get("similarity") or 0.0),
                float(chunk["_fusion_score"]) + repeat_bonus,
            )
        for key in ("_best_similarity", "_best_rank", "_hit_count", "_fusion_score"):
            chunk.pop(key, None)

    chunks = sorted(chunks, key=lambda item: float(item.get("similarity") or 0.0) * -1)
    total = len(chunks)
    if top_n:
        chunks = chunks[:top_n]
    return {
        "total": total,
        "chunks": chunks,
        "doc_aggs": rebuild_doc_aggs_from_chunks(chunks),
    }


def resolve_chunk_expansion_window(prompt_config: dict | None) -> int:
    prompt_config = prompt_config or {}
    if not as_bool(prompt_config.get("chunk_expansion"), False):
        return 0
    try:
        window = int(prompt_config.get("chunk_expansion_window", 1))
    except Exception:
        window = 1
    return max(0, min(window, 3))


def get_chunk_vector_column(chunks):
    for chunk in chunks or []:
        vector = chunk.get("vector")
        if isinstance(vector, list) and vector:
            return f"q_{len(vector)}_vec", len(vector)
    return "", 0


def normalize_stored_chunk_for_prompt(chunk, base_chunk, vector_column="", vector_dim=0, similarity=None):
    vector = chunk.get(vector_column) if vector_column else None
    if vector is None:
        vector = [0.0] * vector_dim if vector_dim else []
    return {
        "chunk_id": chunk.get("id") or chunk.get("chunk_id", ""),
        "content_ltks": chunk.get("content_ltks", ""),
        "content_with_weight": chunk.get("content_with_weight", ""),
        "doc_id": chunk.get("doc_id") or base_chunk.get("doc_id", ""),
        "docnm_kwd": chunk.get("docnm_kwd") or base_chunk.get("docnm_kwd", ""),
        "kb_id": chunk.get("kb_id") or base_chunk.get("kb_id", ""),
        "important_kwd": chunk.get("important_kwd", []),
        "image_id": chunk.get("img_id", chunk.get("image_id", "")),
        "similarity": float(similarity if similarity is not None else base_chunk.get("similarity") or 0.0),
        "vector_similarity": float(base_chunk.get("vector_similarity") or 0.0),
        "term_similarity": float(base_chunk.get("term_similarity") or 0.0),
        "vector": vector,
        "positions": chunk.get("position_int", chunk.get("positions", [])),
        "doc_type_kwd": chunk.get("doc_type_kwd", base_chunk.get("doc_type_kwd", "")),
    }


def expand_and_dedupe_retrieval_chunks(kbinfos, retriever, kbs, prompt_config, top_n):
    if not isinstance(kbinfos, dict):
        return kbinfos

    chunks = dedupe_retrieval_chunks(kbinfos.get("chunks", []))
    window = resolve_chunk_expansion_window(prompt_config)
    if window <= 0 or not chunks:
        kbinfos["chunks"] = chunks
        kbinfos["doc_aggs"] = rebuild_doc_aggs_from_chunks(chunks)
        kbinfos["total"] = len(chunks)
        return kbinfos

    kb_tenant_map = {
        str(getattr(kb, "id", "")): getattr(kb, "tenant_id", "")
        for kb in kbs
        if getattr(kb, "id", "")
    }
    vector_column, vector_dim = get_chunk_vector_column(chunks)
    fields = [
        "docnm_kwd",
        "content_ltks",
        "content_with_weight",
        "kb_id",
        "img_id",
        "important_kwd",
        "position_int",
        "doc_id",
        "page_num_int",
        "top_int",
        "doc_type_kwd",
    ]
    if vector_column:
        fields.append(vector_column)

    doc_cache = {}
    expanded = []
    max_chunks = max(int(top_n or len(chunks) or 1), 1) * (window * 2 + 1)
    try:
        configured_max = int(prompt_config.get("chunk_expansion_max_chunks", max_chunks))
        max_chunks = configured_max
    except Exception:
        pass
    max_chunks = max(1, min(max_chunks, 80))

    def append_chunk(chunk):
        expanded.append(chunk)

    for base_chunk in chunks:
        doc_id = base_chunk.get("doc_id")
        kb_id = base_chunk.get("kb_id")
        chunk_id = base_chunk.get("chunk_id")
        if not doc_id or not kb_id or isinstance(kb_id, (list, tuple)) or not chunk_id:
            append_chunk(base_chunk)
            continue

        tenant_id = kb_tenant_map.get(str(kb_id))
        if not tenant_id:
            append_chunk(base_chunk)
            continue

        cache_key = (doc_id, str(kb_id), tenant_id)
        if cache_key not in doc_cache:
            try:
                doc_cache[cache_key] = retriever.chunk_list(
                    doc_id,
                    tenant_id,
                    [str(kb_id)],
                    fields=fields,
                    sort_by_position=True,
                )
            except Exception:
                logging.exception("Failed to load neighbor chunks for doc_id=%s kb_id=%s", doc_id, kb_id)
                doc_cache[cache_key] = []

        doc_chunks = doc_cache[cache_key]
        id_to_index = {str(ck.get("id") or ck.get("chunk_id")): idx for idx, ck in enumerate(doc_chunks)}
        hit_index = id_to_index.get(str(chunk_id))
        if hit_index is None:
            append_chunk(base_chunk)
            continue

        begin = max(0, hit_index - window)
        end = min(len(doc_chunks), hit_index + window + 1)
        base_similarity = float(base_chunk.get("similarity") or 0.0)
        for idx in range(begin, end):
            if idx == hit_index:
                append_chunk(base_chunk)
                continue
            distance = abs(idx - hit_index)
            similarity = max(0.0, base_similarity * (1 - 0.08 * distance))
            append_chunk(
                normalize_stored_chunk_for_prompt(
                    doc_chunks[idx],
                    base_chunk,
                    vector_column=vector_column,
                    vector_dim=vector_dim,
                    similarity=similarity,
                )
            )

    chunks = dedupe_retrieval_chunks(expanded)[:max_chunks]
    kbinfos["chunks"] = chunks
    kbinfos["doc_aggs"] = rebuild_doc_aggs_from_chunks(chunks)
    kbinfos["total"] = len(chunks)
    return kbinfos


def trim_reference_to_prompt_chunks(kbinfos, prompt_chunks):
    prompt_chunks = prompt_chunks or []
    if not isinstance(kbinfos, dict):
        return kbinfos
    kbinfos["chunks"] = prompt_chunks
    if isinstance(kbinfos.get("doc_aggs"), list):
        prompt_doc_ids = {chunk.get("doc_id") for chunk in prompt_chunks if chunk.get("doc_id")}
        if prompt_doc_ids:
            kbinfos["doc_aggs"] = [
                doc for doc in kbinfos["doc_aggs"] if doc.get("doc_id") in prompt_doc_ids
            ]
        else:
            kbinfos["doc_aggs"] = []
    return kbinfos


def build_visible_reasoning_summary(prompt_chunks):
    prompt_chunks = prompt_chunks or []
    if not prompt_chunks:
        return (
            "<think>"
            "1. 已识别为需要结合知识库回答的问题。\n"
            "2. 已按当前聊天参数检索知识库，但未命中可用于回答的有效片段。\n"
            "3. 将转为普通问答模式，并在无法确定时说明不确定。"
            "</think>\n"
        )

    source_names = []
    for chunk in prompt_chunks:
        name = chunk.get("docnm_kwd") or chunk.get("document_name") or ""
        name = str(name).strip()
        if name and name not in source_names:
            source_names.append(name)

    source_text = "未获得明确来源名称"
    if source_names:
        source_text = "、".join(source_names[:3])
        if len(source_names) > 3:
            source_text += "等"

    return (
        "<think>"
        "1. 已识别为需要结合知识库回答的问题。\n"
        f"2. 已按当前聊天参数检索知识库，命中 {len(prompt_chunks)} 个候选片段。\n"
        f"3. 已整理主要来源：{source_text}。\n"
        "4. 将先判断候选片段是否覆盖当前问题；若未覆盖，将转为普通问答模式补充回答。"
        "</think>\n"
    )


def build_visible_reasoning_trace(chat_mdl, question, knowledges, prompt_chunks):
    if not chat_mdl or not knowledges:
        return build_visible_reasoning_summary(prompt_chunks)

    knowledge_text = "\n\n------\n\n".join(knowledges[:5])
    user_prompt = (
        f"用户问题：\n{question}\n\n"
        f"知识库内容：\n{knowledge_text}\n\n"
        "请生成可见推理过程。"
    )
    try:
        reasoning, _ = chat_mdl.chat(
            VISIBLE_REASONING_SYSTEM_PROMPT,
            [{"role": "user", "content": user_prompt}],
            {"temperature": 0.1, "top_p": 0.3, "max_tokens": 512},
            with_reasoning=False,
        )
        reasoning = re.sub(r"^.*?</think>", "", reasoning or "", flags=re.DOTALL).strip()
        reasoning = re.sub(r"</?think>", "", reasoning, flags=re.IGNORECASE).strip()
        if reasoning:
            return f"<think>{reasoning}</think>\n"
    except Exception:
        logging.exception("Failed to generate visible reasoning trace; fallback to retrieval summary.")

    return build_visible_reasoning_summary(prompt_chunks)


def get_kb_embedding_model_ids(kbs):
    embedding_ids = []
    normalized_names = set()
    for kb in kbs:
        embd_id = getattr(kb, "embd_id", None)
        if not embd_id:
            continue
        embedding_ids.append(embd_id)
        normalized_names.add(TenantLLMService.split_model_name_and_factory(embd_id)[0])
    if len(normalized_names) > 1:
        raise Exception("**ERROR**: Knowledge bases use different embedding models.")
    return list(dict.fromkeys(embedding_ids))


def resolve_model_runtime_tenant(model_ids, candidate_tenant_ids):
    for tenant_id in dict.fromkeys([tid for tid in candidate_tenant_ids if tid]):
        for model_id in model_ids:
            if TenantLLMService.get_api_key(tenant_id, model_id):
                return tenant_id, model_id
    return None, None


def get_embedding_bundle_for_kbs(kbs, preferred_tenant_id=None, lang="Chinese"):
    embedding_ids = get_kb_embedding_model_ids(kbs)
    if not embedding_ids:
        return None, None, None

    candidate_tenant_ids = [preferred_tenant_id]
    candidate_tenant_ids.extend([getattr(kb, "tenant_id", "") for kb in kbs])
    runtime_tenant_id, runtime_model_id = resolve_model_runtime_tenant(embedding_ids, candidate_tenant_ids)
    if not runtime_tenant_id or not runtime_model_id:
        tenant_hint = ", ".join(dict.fromkeys([tid for tid in candidate_tenant_ids if tid]))
        raise LookupError(
            f"Embedding model({embedding_ids[0]}) not authorized for accessible tenant(s): {tenant_hint}"
        )

    return (
        LLMBundle(runtime_tenant_id, LLMType.EMBEDDING, runtime_model_id, lang=lang),
        runtime_tenant_id,
        runtime_model_id,
    )


class DialogService(CommonService):
    model = Dialog

    @classmethod
    def save(cls, **kwargs):
        """Save a new record to database.

        This method creates a new record in the database with the provided field values,
        forcing an insert operation rather than an update.

        Args:
            **kwargs: Record field values as keyword arguments.

        Returns:
            Model instance: The created record object.
        """
        sample_obj = cls.model(**kwargs).save(force_insert=True)
        return sample_obj

    @classmethod
    def update_many_by_id(cls, data_list):
        """Update multiple records by their IDs.

        This method updates multiple records in the database, identified by their IDs.
        It automatically updates the update_time and update_date fields for each record.

        Args:
            data_list (list): List of dictionaries containing record data to update.
                             Each dictionary must include an 'id' field.
        """
        with DB.atomic():
            for data in data_list:
                data["update_time"] = current_timestamp()
                data["update_date"] = datetime_format(datetime.now())
                cls.model.update(data).where(cls.model.id == data["id"]).execute()

    @classmethod
    @DB.connection_context()
    def get_list(cls, tenant_id, page_number, items_per_page, orderby, desc, id, name):
        chats = cls.model.select()
        if id:
            chats = chats.where(cls.model.id == id)
        if name:
            chats = chats.where(cls.model.name == name)
        chats = chats.where((cls.model.tenant_id == tenant_id) & (cls.model.status == StatusEnum.VALID.value))
        if desc:
            chats = chats.order_by(cls.model.getter_by(orderby).desc())
        else:
            chats = chats.order_by(cls.model.getter_by(orderby).asc())

        chats = chats.paginate(page_number, items_per_page)

        return list(chats.dicts())

    @classmethod
    @DB.connection_context()
    def get_by_tenant_ids(cls, joined_tenant_ids, user_id, page_number, items_per_page, orderby, desc, keywords, parser_id=None):
        from api.db.db_models import User

        fields = [
            cls.model.id,
            cls.model.tenant_id,
            cls.model.name,
            cls.model.description,
            cls.model.language,
            cls.model.llm_id,
            cls.model.llm_setting,
            cls.model.prompt_type,
            cls.model.prompt_config,
            cls.model.similarity_threshold,
            cls.model.vector_similarity_weight,
            cls.model.top_n,
            cls.model.top_k,
            cls.model.do_refer,
            cls.model.rerank_id,
            cls.model.kb_ids,
            cls.model.icon,
            cls.model.status,
            User.nickname,
            User.avatar.alias("tenant_avatar"),
            cls.model.update_time,
            cls.model.create_time,
        ]
        if keywords:
            dialogs = (
                cls.model.select(*fields)
                .join(User, on=(cls.model.tenant_id == User.id))
                .where(
                    (cls.model.tenant_id.in_(joined_tenant_ids) | (cls.model.tenant_id == user_id)) & (cls.model.status == StatusEnum.VALID.value),
                    (fn.LOWER(cls.model.name).contains(keywords.lower())),
                )
            )
        else:
            dialogs = (
                cls.model.select(*fields)
                .join(User, on=(cls.model.tenant_id == User.id))
                .where(
                    (cls.model.tenant_id.in_(joined_tenant_ids) | (cls.model.tenant_id == user_id)) & (cls.model.status == StatusEnum.VALID.value),
                )
            )
        if parser_id:
            dialogs = dialogs.where(cls.model.parser_id == parser_id)
        if desc:
            dialogs = dialogs.order_by(cls.model.getter_by(orderby).desc())
        else:
            dialogs = dialogs.order_by(cls.model.getter_by(orderby).asc())

        count = dialogs.count()

        if page_number and items_per_page:
            dialogs = dialogs.paginate(page_number, items_per_page)

        return list(dialogs.dicts()), count

    @classmethod
    @DB.connection_context()
    def get_all_dialogs_by_tenant_id(cls, tenant_id):
        fields = [cls.model.id]
        dialogs = cls.model.select(*fields).where(cls.model.tenant_id == tenant_id)
        dialogs.order_by(cls.model.create_time.asc())
        offset, limit = 0, 100
        res = []
        while True:
            d_batch = dialogs.offset(offset).limit(limit)
            _temp = list(d_batch.dicts())
            if not _temp:
                break
            res.extend(_temp)
            offset += limit
        return res


def infer_dialog_kb_ids(dialog):
    dialog_name = (getattr(dialog, "name", "") or "").strip()
    tenant_id = getattr(dialog, "tenant_id", "")
    if not dialog_name or not tenant_id:
        return []

    try:
        joined_tenants = [
            tenant["tenant_id"]
            for tenant in TenantService.get_joined_tenants_by_user_id(tenant_id)
        ]
        accessible_kbs, _ = KnowledgebaseService.get_by_tenant_ids(
            joined_tenants,
            tenant_id,
            0,
            0,
            "create_time",
            True,
            "",
        )
    except Exception:
        logging.exception(
            "Failed to infer knowledge bases for dialog_id=%s tenant_id=%s",
            getattr(dialog, "id", ""),
            tenant_id,
        )
        return []

    matched_kbs = [
        kb for kb in accessible_kbs
        if (kb.get("name") or "").strip() == dialog_name and int(kb.get("chunk_num") or 0) > 0
    ]
    if len(matched_kbs) == 1:
        return [matched_kbs[0]["id"]]
    return []


def repair_dialog_knowledge_binding(dialog, persist=True):
    if not dialog:
        return dialog

    updates = {}
    kb_ids = list(getattr(dialog, "kb_ids", []) or [])
    original_prompt_config = deepcopy(getattr(dialog, "prompt_config", None) or {})
    prompt_config = enable_recall_boosts(original_prompt_config)
    if kb_ids:
        next_system_prompt = ensure_knowledge_prompt(prompt_config.get("system", ""))
        next_parameters = [{"key": "knowledge", "optional": False}]
    else:
        next_system_prompt = strip_knowledge_prompt(prompt_config.get("system", ""))
        next_parameters = []

    if next_system_prompt != prompt_config.get("system", ""):
        prompt_config["system"] = next_system_prompt
        dialog.prompt_config = prompt_config
        updates["prompt_config"] = prompt_config
    if prompt_config.get("parameters") != next_parameters:
        prompt_config["parameters"] = next_parameters

    if prompt_config != original_prompt_config:
        dialog.prompt_config = prompt_config
        updates["prompt_config"] = prompt_config

    if updates and persist and getattr(dialog, "id", ""):
        try:
            DialogService.update_by_id(getattr(dialog, "id"), updates)
        except Exception:
            logging.exception(
                "Failed to persist repaired dialog knowledge binding. dialog_id=%s updates=%s",
                getattr(dialog, "id", ""),
                list(updates.keys()),
            )

    return dialog

def chat_solo(dialog, messages, stream=True, activity_user_id=None):
    # Auto-get available chat model if dialog.llm_id is empty
    llm_id = dialog.llm_id
    if not llm_id or not TenantLLMService.get_api_key(dialog.tenant_id, llm_id):
        llm_id = TenantLLMService.get_first_available_model_id(dialog.tenant_id, LLMType.CHAT.value)

    if TenantLLMService.llm_id2llm_type(llm_id or dialog.llm_id) == "image2text":
        chat_mdl = LLMBundle(dialog.tenant_id, LLMType.IMAGE2TEXT, llm_id or dialog.llm_id)
    else:
        chat_mdl = LLMBundle(dialog.tenant_id, LLMType.CHAT, llm_id or dialog.llm_id)
    chat_mdl.activity_user_id = (activity_user_id or "").strip()

    prompt_config = dialog.prompt_config or {}
    reasoning_enabled = resolve_reasoning_enabled(prompt_config)
    gen_conf = build_chat_llm_setting(dialog.llm_setting)
    msg = [{"role": m["role"], "content": re.sub(r"##\d+\$\$", "", m["content"])} for m in messages if m["role"] != "system"]
    max_tokens = clamp_int(getattr(chat_mdl, "max_length", 8192), 8192, 1)
    used_token_count, msg = message_fit_in(msg, int(max_tokens * 0.95))
    if "max_tokens" in gen_conf:
        gen_conf["max_tokens"] = max(1, min(clamp_int(gen_conf["max_tokens"], DEFAULT_CHAT_LLM_SETTING["max_tokens"], 1), max_tokens - used_token_count))
    if stream:
        last_ans = ""
        delta_ans = ""
        for ans in chat_mdl.chat_streamly(
            prompt_config.get("system", ""),
            msg,
            gen_conf,
            with_reasoning=reasoning_enabled,
        ):
            answer = ans
            delta_ans = ans[len(last_ans):]
            if num_tokens_from_string(delta_ans) < 16:
                continue
            last_ans = answer
            yield {"answer": answer, "reference": {}, "prompt": "", "created_at": time.time()}
            delta_ans = ""
        if delta_ans:
            yield {"answer": answer, "reference": {}, "prompt": "", "created_at": time.time()}
    else:
        answer = chat_mdl.chat(
            prompt_config.get("system", ""),
            msg,
            gen_conf,
            with_reasoning=reasoning_enabled,
        )
        user_content = msg[-1].get("content", "[content not available]")
        logging.debug("User: {}|Assistant: {}".format(user_content, answer))
        yield {"answer": answer, "reference": {}, "prompt": "", "created_at": time.time()}


def get_models(dialog):
    embd_mdl, chat_mdl, rerank_mdl = None, None, None
    kbs = KnowledgebaseService.get_by_ids(dialog.kb_ids)
    if kbs:
        embedding_ids = get_kb_embedding_model_ids(kbs)
        if dialog.embd_id and embedding_ids and dialog.embd_id != embedding_ids[0]:
            raise LookupError(
                "The embedding model selected for this chat does not match the embedding model used by the bound knowledge bases. "
                f"Chat embedding: {dialog.embd_id}; knowledge base embedding: {embedding_ids[0]}. "
                "This will cause query vector dimension/index mismatch, so question answering is blocked."
            )
        embd_mdl, _, runtime_embd_id = get_embedding_bundle_for_kbs(kbs, dialog.tenant_id)
        if not embd_mdl:
            raise LookupError("Embedding model(%s) not found" % runtime_embd_id)

    # Auto-get available chat model if dialog.llm_id is empty
    llm_id = dialog.llm_id
    if not llm_id or not TenantLLMService.get_api_key(dialog.tenant_id, llm_id):
        llm_id = TenantLLMService.get_first_available_model_id(dialog.tenant_id, LLMType.CHAT.value)

    if TenantLLMService.llm_id2llm_type(llm_id or dialog.llm_id) == "image2text":
        chat_mdl = LLMBundle(dialog.tenant_id, LLMType.IMAGE2TEXT, llm_id or dialog.llm_id)
    else:
        chat_mdl = LLMBundle(dialog.tenant_id, LLMType.CHAT, llm_id or dialog.llm_id)

    rerank_id = dialog.rerank_id
    if rerank_id:
        try:
            rerank_mdl = LLMBundle(dialog.tenant_id, LLMType.RERANK, rerank_id)
        except Exception as exc:
            logging.warning(
                "Failed to initialize rerank model %s for tenant %s, fallback to hybrid retrieval. error=%s",
                rerank_id,
                dialog.tenant_id,
                exc,
            )
            rerank_mdl = None

    return kbs, embd_mdl, rerank_mdl, chat_mdl


BAD_CITATION_PATTERNS = [
    re.compile(r"\(\s*ID\s*[: ]*\s*(\d+)\s*\)"),  # (ID: 12)
    re.compile(r"\[\s*ID\s*[: ]*\s*(\d+)\s*\]"),  # [ID: 12]
    re.compile(r"【\s*ID\s*[: ]*\s*(\d+)\s*】"),  # 【ID: 12】
    re.compile(r"ref\s*(\d+)", flags=re.IGNORECASE),  # ref12、REF 12
]


def repair_bad_citation_formats(answer: str, kbinfos: dict, idx: set):
    max_index = len(kbinfos["chunks"])

    def safe_add(i):
        if 0 <= i < max_index:
            idx.add(i)
            return True
        return False

    def find_and_replace(pattern, group_index=1, repl=lambda i: f"ID:{i}", flags=0):
        nonlocal answer

        def replacement(match):
            try:
                i = int(match.group(group_index))
                if safe_add(i):
                    return f"[{repl(i)}]"
            except Exception:
                pass
            return match.group(0)

        answer = re.sub(pattern, replacement, answer, flags=flags)

    for pattern in BAD_CITATION_PATTERNS:
        find_and_replace(pattern)

    return answer, idx


def get_citation_payloads(kbinfos: dict):
    payloads = []
    for chunk_index, chunk in enumerate((kbinfos or {}).get("chunks", [])):
        content_ltks = chunk.get("content_ltks")
        vector = chunk.get("vector")
        if content_ltks and vector is not None:
            payloads.append((chunk_index, content_ltks, vector))
    return payloads


def is_model_knowledge_answer(answer: str) -> bool:
    if not answer:
        return False
    return bool(re.search(r"当前检索资料未覆盖该问题[，,；;。\s]*以下基于通用公开信息回答", answer))


def convert_conditions(metadata_condition):
    if metadata_condition is None:
        metadata_condition = {}
    op_mapping = {
        "is": "=",
        "not is": "≠"
    }
    return [
        {
            "op": op_mapping.get(cond["comparison_operator"], cond["comparison_operator"]),
            "key": cond["name"],
            "value": cond["value"]
        }
        for cond in metadata_condition.get("conditions", [])
    ]


def meta_filter(metas: dict, filters: list[dict], logic: str = "and"):
    doc_ids = set([])

    def filter_out(v2docs, operator, value):
        ids = []
        for input, docids in v2docs.items():
            if operator in ["=", "≠", ">", "<", "≥", "≤"]:
                try:
                    input = float(input)
                    value = float(value)
                except Exception:
                    input = str(input)
                    value = str(value)

            for conds in [
                (operator == "contains", str(value).lower() in str(input).lower()),
                (operator == "not contains", str(value).lower() not in str(input).lower()),
                (operator == "in", str(input).lower() in str(value).lower()),
                (operator == "not in", str(input).lower() not in str(value).lower()),
                (operator == "start with", str(input).lower().startswith(str(value).lower())),
                (operator == "end with", str(input).lower().endswith(str(value).lower())),
                (operator == "empty", not input),
                (operator == "not empty", input),
                (operator == "=", input == value),
                (operator == "≠", input != value),
                (operator == ">", input > value),
                (operator == "<", input < value),
                (operator == "≥", input >= value),
                (operator == "≤", input <= value),
            ]:
                try:
                    if all(conds):
                        ids.extend(docids)
                        break
                except Exception:
                    pass
        return ids

    for k, v2docs in metas.items():
        for f in filters:
            if k != f["key"]:
                continue
            ids = filter_out(v2docs, f["op"], f["value"])
            if not doc_ids:
                doc_ids = set(ids)
            else:
                if logic == "and":
                    doc_ids = doc_ids & set(ids)
                else:
                    doc_ids = doc_ids | set(ids)
            if not doc_ids:
                return []
    return list(doc_ids)


def chat(dialog, messages, stream=True, **kwargs):
    assert messages[-1]["role"] == "user", "The last content of this conversation is not from user."
    dialog = repair_dialog_knowledge_binding(dialog)
    dialog_prompt_config = dialog.prompt_config or {}
    activity_user_id = (kwargs.get("activity_user_id") or "").strip()
    if not dialog.kb_ids and not dialog_prompt_config.get("tavily_api_key"):
        for ans in chat_solo(dialog, messages, stream, activity_user_id=activity_user_id):
            yield ans
        return None

    chat_start_ts = timer()

    if TenantLLMService.llm_id2llm_type(dialog.llm_id) == "image2text":
        llm_model_config = TenantLLMService.get_model_config(dialog.tenant_id, LLMType.IMAGE2TEXT, dialog.llm_id)
    else:
        llm_model_config = TenantLLMService.get_model_config(dialog.tenant_id, LLMType.CHAT, dialog.llm_id)

    max_tokens = clamp_int(llm_model_config.get("max_tokens", 8192), 8192, 1)

    check_llm_ts = timer()

    langfuse_tracer = None
    trace_context = {}
    langfuse_keys = TenantLangfuseService.filter_by_tenant(tenant_id=dialog.tenant_id)
    if langfuse_keys:
        langfuse = Langfuse(public_key=langfuse_keys.public_key, secret_key=langfuse_keys.secret_key, host=langfuse_keys.host)
        if langfuse.auth_check():
            langfuse_tracer = langfuse
            trace_id = langfuse_tracer.create_trace_id()
            trace_context = {"trace_id": trace_id}

    check_langfuse_tracer_ts = timer()
    kbs, embd_mdl, rerank_mdl, chat_mdl = get_models(dialog)
    for model in (embd_mdl, rerank_mdl, chat_mdl):
        if model:
            model.activity_user_id = activity_user_id
    has_graph_data = has_knowledge_graph_data(kbs)
    toolcall_session, tools = kwargs.get("toolcall_session"), kwargs.get("tools")
    if toolcall_session and tools:
        chat_mdl.bind_tools(toolcall_session, tools)
    bind_models_ts = timer()

    retriever = settings.retriever
    questions = [m["content"] for m in messages if m["role"] == "user"][-5:]
    attachments = kwargs["doc_ids"].split(",") if "doc_ids" in kwargs else []
    if "doc_ids" in messages[-1]:
        attachments = messages[-1]["doc_ids"]

    prompt_config = enable_recall_boosts(dialog_prompt_config)
    prompt_config["tts"] = False
    # Do not short-circuit to an empty/canned answer when retrieval returns
    # nothing; the chat path below will fall back to the model's own knowledge.
    prompt_config["empty_response"] = ""
    prompt_config["parameters"] = (
        [{"key": "knowledge", "optional": False}] if dialog.kb_ids else []
    )
    quote_enabled = kwargs.get("quote", True)
    for p in prompt_config.get("parameters", []):
        if p["key"] == "knowledge":
            continue
        if p["key"] not in kwargs and not p.get("optional"):
            raise KeyError("Miss parameter: " + p["key"])
        if p["key"] not in kwargs:
            prompt_config["system"] = (prompt_config.get("system") or "").replace("{%s}" % p["key"], " ")

    latest_user_question = questions[-1] if questions else ""
    should_refine_query = len(questions) > 1
    if should_refine_query:
        original_question = latest_user_question
        refined_question = full_question(
            dialog.tenant_id,
            dialog.llm_id,
            messages,
            chat_mdl=chat_mdl,
            round_limit=5,
        )
        logging.info(
            "Multiturn refinement: dialog_id=%s original_question=%s refined_question=%s",
            getattr(dialog, "id", ""),
            original_question,
            refined_question,
        )
        questions = [refined_question or original_question]
    else:
        questions = questions[-1:]

    if prompt_config.get("cross_languages"):
        questions = [cross_languages(dialog.tenant_id, dialog.llm_id, questions[0], prompt_config["cross_languages"])]

    user_question = " ".join(questions)
    retrieval_queries = [user_question]
    reasoning_enabled = resolve_reasoning_enabled(prompt_config)
    prompt_config["reasoning"] = reasoning_enabled
    thought = ""
    kbinfos = {"total": 0, "chunks": [], "doc_aggs": []}
    knowledges = []

    has_parameters = prompt_config.get("parameters", [])
    parameters_has_knowledge = "knowledge" in [p["key"] for p in has_parameters]
    has_knowledge_base = bool(dialog.kb_ids and embd_mdl)
    force_retrieve = bool(attachments)
    route_decision = QUESTION_ROUTE_KNOWLEDGE
    auto_route_enabled = prompt_config.get("auto_route", True) is not False
    if has_knowledge_base and auto_route_enabled and not force_retrieve:
        route_decision = route_question_to_chat_or_knowledge(
            chat_mdl,
            user_question,
        )

    should_retrieve = (
        has_knowledge_base
        and (parameters_has_knowledge or not has_parameters)
        and (
            reasoning_enabled
            or force_retrieve
            or route_decision == QUESTION_ROUTE_KNOWLEDGE
        )
    )
    logging.info(
        "Question route decision: dialog_id=%s route=%s should_retrieve=%s reasoning=%s kb_ids=%s attachments=%s question=%s",
        getattr(dialog, "id", ""),
        route_decision,
        should_retrieve,
        reasoning_enabled,
        dialog.kb_ids,
        attachments,
        user_question,
    )

    active_kbs = kbs
    active_kb_ids = list(dialog.kb_ids or [])
    active_tenant_ids = list(set([kb.tenant_id for kb in active_kbs]))
    active_has_graph_data = has_graph_data
    kb_route_info = {"enabled": False, "fallback_reason": "not_attempted"}
    if should_retrieve and not attachments:
        active_kbs, kb_route_info = route_knowledge_bases(
            user_question,
            kbs,
            chat_mdl,
            prompt_config.get("kb_router") or prompt_config.get("hybrid_kb_router"),
        )
        active_kb_ids = [kb.id for kb in active_kbs]
        active_tenant_ids = list(set([kb.tenant_id for kb in active_kbs]))
        active_has_graph_data = has_knowledge_graph_data(active_kbs)
        logging.info(
            "Hybrid KB router applied: dialog_id=%s original_kb_ids=%s active_kb_ids=%s route_info=%s",
            getattr(dialog, "id", ""),
            dialog.kb_ids,
            active_kb_ids,
            kb_route_info,
        )

    if should_retrieve:
        field_map = KnowledgebaseService.get_field_map(active_kb_ids)
        # try to use sql if field mapping is good to go
        if field_map and should_use_sql_retrieval(questions[-1]):
            logging.debug("Use SQL to retrieval:{}".format(questions[-1]))
            ans = use_sql(questions[-1], field_map, dialog.tenant_id, chat_mdl, quote_enabled, active_kb_ids)
            if ans:
                yield ans
                return None

        if dialog.meta_data_filter:
            metas = DocumentService.get_meta_by_kbs(active_kb_ids)
            if dialog.meta_data_filter.get("method") == "auto":
                filters: dict = gen_meta_filter(chat_mdl, metas, questions[-1])
                attachments.extend(meta_filter(metas, filters["conditions"], filters.get("logic", "and")))
                if not attachments:
                    attachments = None
            elif dialog.meta_data_filter.get("method") == "manual":
                conds = dialog.meta_data_filter["manual"]
                attachments.extend(meta_filter(metas, conds, dialog.meta_data_filter.get("logic", "and")))
                if conds and not attachments:
                    attachments = ["-999"]

        keyword_text = ""
        if prompt_config.get("keyword", False):
            keyword_text = keyword_extraction(chat_mdl, user_question)

        retrieval_queries = build_optimized_retrieval_queries(
            chat_mdl,
            user_question,
            prompt_config,
        )
        if keyword_text:
            retrieval_queries = normalize_query_variants(
                [f"{query}\n{keyword_text}" for query in retrieval_queries],
                max_queries=len(retrieval_queries),
            )

    refine_question_ts = timer()

    if should_retrieve:
        tenant_ids = active_tenant_ids
        knowledges = []
        top_n = clamp_int(getattr(dialog, "top_n", 5), 5, 1)
        top_k = clamp_int(getattr(dialog, "top_k", 20), 20, 1)
        similarity_threshold = clamp_float(getattr(dialog, "similarity_threshold", 0.2), 0.2, 0.0, 1.0)
        vector_similarity_weight = clamp_float(getattr(dialog, "vector_similarity_weight", 0.3), 0.3, 0.0, 1.0)
        retrieval_chunk_limit = top_n if rerank_mdl else top_k
        logging.info(
            "Knowledge retrieval config: dialog_id=%s kb_ids=%s original_kb_ids=%s top_k=%s top_n=%s final_chunk_limit=%s similarity_threshold=%s vector_similarity_weight=%s rerank_model=%s attachments=%s reasoning=%s use_kg=%s graph_data=%s retrieval_queries=%s",
            getattr(dialog, "id", ""),
            active_kb_ids,
            dialog.kb_ids,
            top_k,
            top_n,
            retrieval_chunk_limit,
            similarity_threshold,
            vector_similarity_weight,
            getattr(rerank_mdl, "model_name", None) if rerank_mdl else None,
            attachments,
            reasoning_enabled,
            prompt_config.get("use_kg"),
            active_has_graph_data,
            len(retrieval_queries),
        )
        if reasoning_enabled:
            logging.info(
                "Reasoning mode uses knowledge-first retrieval. dialog_id=%s",
                getattr(dialog, "id", ""),
            )

        if embd_mdl:
            retrieval_results = []
            for retrieval_query in retrieval_queries:
                retrieval_results.append(
                    retriever.retrieval(
                        retrieval_query,
                        embd_mdl,
                        tenant_ids,
                        active_kb_ids,
                        1,
                        retrieval_chunk_limit,
                        similarity_threshold,
                        vector_similarity_weight,
                        doc_ids=attachments,
                        top=top_k,
                        aggs=False,
                        rerank_mdl=rerank_mdl,
                        rank_feature=label_question(retrieval_query, active_kbs),
                    )
                )
            kbinfos = merge_retrieval_results(retrieval_results, retrieval_chunk_limit)
        if prompt_config.get("tavily_api_key"):
            tav = Tavily(prompt_config["tavily_api_key"])
            tav_res = tav.retrieve_chunks(user_question)
            kbinfos["chunks"].extend(tav_res["chunks"])
            kbinfos["doc_aggs"].extend(tav_res["doc_aggs"])
        if prompt_config.get("use_kg"):
            ck = settings.kg_retriever.retrieval(user_question, tenant_ids, active_kb_ids, embd_mdl,
                                                   LLMBundle(dialog.tenant_id, LLMType.CHAT))
            if ck["content_with_weight"]:
                kbinfos["chunks"].insert(0, ck)
                kbinfos["chunks"] = kbinfos["chunks"][:retrieval_chunk_limit]
                kbinfos["doc_aggs"] = rebuild_doc_aggs_from_chunks(kbinfos["chunks"])

        kbinfos = expand_and_dedupe_retrieval_chunks(
            kbinfos,
            retriever,
            active_kbs,
            prompt_config,
            retrieval_chunk_limit,
        )

        knowledges, prompt_chunks = kb_prompt(
            kbinfos,
            max_tokens,
            return_chunk_infos=True,
        )
        logging.info(
            "Knowledge retrieval result: dialog_id=%s retrieved_chunks=%s prompt_chunks=%s knowledge_tokens=%s",
            getattr(dialog, "id", ""),
            len(kbinfos.get("chunks", [])),
            len(prompt_chunks),
            [num_tokens_from_string(knowledge) for knowledge in knowledges[:5]],
        )
        if reasoning_enabled:
            thought = build_visible_reasoning_trace(
                chat_mdl,
                user_question,
                knowledges,
                prompt_chunks,
            )
        trim_reference_to_prompt_chunks(kbinfos, prompt_chunks)

    logging.debug("{}->{}".format(user_question, "\n->".join(knowledges)))

    retrieval_ts = timer()
    model_fallback_due_to_empty_retrieval = should_retrieve and not knowledges
    model_chat_route_without_retrieval = (
        has_knowledge_base
        and not should_retrieve
        and route_decision == QUESTION_ROUTE_CHAT
    )
    if model_fallback_due_to_empty_retrieval:
        logging.info(
            "Knowledge retrieval returned no usable chunks; fallback to model knowledge. dialog_id=%s kb_ids=%s question=%s",
            getattr(dialog, "id", ""),
            active_kb_ids,
            user_question,
        )

    kwargs["knowledge"] = (
        "\n------\n" + "\n\n------\n\n".join(knowledges)
        if knowledges
        else ""
    )
    kwargs["question"] = user_question
    gen_conf = build_chat_llm_setting(dialog.llm_setting)

    system_prompt = prompt_config.get("system", "") or ""
    if model_fallback_due_to_empty_retrieval or model_chat_route_without_retrieval:
        system_prompt = build_model_knowledge_fallback_prompt(system_prompt)
    elif not knowledges:
        system_prompt = strip_knowledge_prompt(system_prompt)
    # Safe format - replace placeholders that exist, ignore others
    try:
        system_content = system_prompt.format(**kwargs)
    except KeyError:
        # If placeholder is missing, do simple replacement
        system_content = system_prompt.replace("{knowledge}", kwargs.get("knowledge", "")).replace("{question}", kwargs.get("question", user_question))
    if knowledges:
        system_content += KNOWLEDGE_GROUNDED_GENERATION_INSTRUCTION
    if reasoning_enabled:
        system_content += REASONING_MODE_GENERATION_INSTRUCTION
    system_content += CURRENT_QUESTION_FOCUS_INSTRUCTION.format(question=user_question)
    msg = [{"role": "system", "content": system_content}]
    prompt4citation = ""
    if knowledges and quote_enabled:
        prompt4citation = citation_prompt()
    msg.extend(build_generation_messages(messages, user_question, round_limit=5))
    used_token_count, msg = message_fit_in(msg, int(max_tokens * 0.95))
    assert len(msg) >= 2, f"message_fit_in has bug: {msg}"
    prompt = msg[0]["content"]

    if "max_tokens" in gen_conf:
        gen_conf["max_tokens"] = max(1, min(gen_conf["max_tokens"], max_tokens - used_token_count))

    def decorate_answer(answer):
        nonlocal embd_mdl, prompt_config, knowledges, kwargs, kbinfos, prompt, retrieval_ts, langfuse_tracer

        refs = []
        ans = answer.split("</think>")
        think = ""
        if len(ans) == 2:
            think = ans[0] + "</think>"
            answer = ans[1]

        if should_retry_with_model_knowledge(answer, user_question):
            try:
                retry_system = build_model_knowledge_retry_system_prompt()
                retry_messages = build_generation_messages(messages, user_question, round_limit=5)
                retry_conf = deepcopy(gen_conf)
                retry_conf["temperature"] = max(float(retry_conf.get("temperature", 0.1) or 0.1), 0.2)
                retry_answer = chat_mdl.chat(
                    retry_system,
                    retry_messages,
                    retry_conf,
                    with_reasoning=False,
                )
                retry_answer = re.sub(r"^.*?</think>", "", retry_answer or "", flags=re.DOTALL).strip()
                if retry_answer:
                    logging.info(
                        "Knowledge-insufficient answer retried with model knowledge. dialog_id=%s question=%s",
                        getattr(dialog, "id", ""),
                        user_question,
                    )
                    answer = retry_answer
                    knowledges = []
                    kbinfos = {"chunks": [], "doc_aggs": []}
                    prompt += "\n\n## Model knowledge retry\nTriggered because the initial answer only stated that the knowledge base was insufficient."
            except Exception:
                logging.exception("Model knowledge retry failed; keep original answer.")

        if knowledges and quote_enabled and not is_model_knowledge_answer(answer):
            idx = set([])
            citation_payloads = get_citation_payloads(kbinfos)
            if embd_mdl and citation_payloads and not re.search(r"\[ID:([0-9]+)\]", answer):
                payload_indexes, payload_contents, payload_vectors = zip(*citation_payloads)
                answer, idx = retriever.insert_citations(
                    answer,
                    list(payload_contents),
                    list(payload_vectors),
                    embd_mdl,
                    tkweight=1 - vector_similarity_weight,
                    vtweight=vector_similarity_weight,
                )
                idx = {payload_indexes[int(i)] for i in idx if int(i) < len(payload_indexes)}
            else:
                for match in re.finditer(r"\[ID:([0-9]+)\]", answer):
                    i = int(match.group(1))
                    if i < len(kbinfos["chunks"]):
                        idx.add(i)

            answer, idx = repair_bad_citation_formats(answer, kbinfos, idx)

            idx = set([kbinfos["chunks"][int(i)]["doc_id"] for i in idx])
            recall_docs = [d for d in kbinfos["doc_aggs"] if d["doc_id"] in idx]
            if not recall_docs:
                recall_docs = kbinfos["doc_aggs"]
            kbinfos["doc_aggs"] = recall_docs

            refs = deepcopy(kbinfos)
            for c in refs["chunks"]:
                if c.get("vector"):
                    del c["vector"]

        if answer.lower().find("invalid key") >= 0 or answer.lower().find("invalid api") >= 0:
            answer += " Please set LLM API-Key in 'User Setting -> Model providers -> API-Key'"
        finish_chat_ts = timer()

        total_time_cost = (finish_chat_ts - chat_start_ts) * 1000
        check_llm_time_cost = (check_llm_ts - chat_start_ts) * 1000
        check_langfuse_tracer_cost = (check_langfuse_tracer_ts - check_llm_ts) * 1000
        bind_embedding_time_cost = (bind_models_ts - check_langfuse_tracer_ts) * 1000
        refine_question_time_cost = (refine_question_ts - bind_models_ts) * 1000
        retrieval_time_cost = (retrieval_ts - refine_question_ts) * 1000
        generate_result_time_cost = (finish_chat_ts - retrieval_ts) * 1000

        tk_num = num_tokens_from_string(think + answer)
        prompt += "\n\n### Query:\n%s" % user_question
        prompt = (
            f"{prompt}\n\n"
            "## Time elapsed:\n"
            f"  - Total: {total_time_cost:.1f}ms\n"
            f"  - Check LLM: {check_llm_time_cost:.1f}ms\n"
            f"  - Check Langfuse tracer: {check_langfuse_tracer_cost:.1f}ms\n"
            f"  - Bind models: {bind_embedding_time_cost:.1f}ms\n"
            f"  - Query refinement(LLM): {refine_question_time_cost:.1f}ms\n"
            f"  - Retrieval: {retrieval_time_cost:.1f}ms\n"
            f"  - Generate answer: {generate_result_time_cost:.1f}ms\n\n"
            "## Token usage:\n"
            f"  - Generated tokens(approximately): {tk_num}\n"
            f"  - Token speed: {int(tk_num / (generate_result_time_cost / 1000.0))}/s"
        )

        # Add a condition check to call the end method only if langfuse_tracer exists
        if langfuse_tracer and "langfuse_generation" in locals():
            langfuse_output = "\n" + re.sub(r"^.*?(### Query:.*)", r"\1", prompt, flags=re.DOTALL)
            langfuse_output = {"time_elapsed:": re.sub(r"\n", "  \n", langfuse_output), "created_at": time.time()}
            langfuse_generation.update(output=langfuse_output)
            langfuse_generation.end()

        return {"answer": think + answer, "reference": refs, "prompt": re.sub(r"\n", "  \n", prompt), "created_at": time.time()}

    if langfuse_tracer:
        langfuse_generation = langfuse_tracer.start_generation(
            trace_context=trace_context, name="chat", model=llm_model_config["llm_name"],
            input={"prompt": prompt, "prompt4citation": prompt4citation, "messages": msg}
        )

    if stream:
        last_ans = ""
        answer = ""
        for ans in chat_mdl.chat_streamly(
            prompt + prompt4citation,
            msg[1:],
            gen_conf,
            with_reasoning=reasoning_enabled,
        ):
            if thought:
                ans = re.sub(r"^.*</think>", "", ans, flags=re.DOTALL)
            answer = ans
            delta_ans = ans[len(last_ans):]
            if num_tokens_from_string(delta_ans) < 16:
                continue
            last_ans = answer
            yield {"answer": thought + answer, "reference": {}}
        delta_ans = answer[len(last_ans):]
        if delta_ans:
            yield {"answer": thought + answer, "reference": {}}
        yield decorate_answer(thought + answer)
    else:
        answer = chat_mdl.chat(
            prompt + prompt4citation,
            msg[1:],
            gen_conf,
            with_reasoning=reasoning_enabled,
        )
        user_content = msg[-1].get("content", "[content not available]")
        logging.debug("User: {}|Assistant: {}".format(user_content, answer))
        yield decorate_answer(answer)

    return None


def use_sql(question, field_map, tenant_id, chat_mdl, quota=True, kb_ids=None):
    sys_prompt = """
You are a Database Administrator. You need to check the fields of the following tables based on the user's list of questions and write the SQL corresponding to the last question. 
Ensure that:
1. Field names should not start with a digit. If any field name starts with a digit, use double quotes around it.
2. Write only the SQL, no explanations or additional text.
"""
    user_prompt = """
Table name: {};
Table of database fields are as follows:
{}

Question are as follows:
{}
Please write the SQL, only SQL, without any other explanations or text.
""".format(index_name(tenant_id), "\n".join([f"{k}: {v}" for k, v in field_map.items()]), question)
    tried_times = 0

    def get_table():
        nonlocal sys_prompt, user_prompt, question, tried_times
        sql = chat_mdl.chat(sys_prompt, [{"role": "user", "content": user_prompt}], {"temperature": 0.06})
        sql = re.sub(r"^.*</think>", "", sql, flags=re.DOTALL)
        logging.debug(f"{question} ==> {user_prompt} get SQL: {sql}")
        sql = re.sub(r"[\r\n]+", " ", sql.lower())
        sql = re.sub(r".*select ", "select ", sql.lower())
        sql = re.sub(r" +", " ", sql)
        sql = re.sub(r"([;；]|```).*", "", sql)
        sql = re.sub(r"&", "and", sql)
        if sql[: len("select ")] != "select ":
            return None, None
        if not re.search(r"((sum|avg|max|min)\(|group by )", sql.lower()):
            if sql[: len("select *")] != "select *":
                sql = "select doc_id,docnm_kwd," + sql[6:]
            else:
                flds = []
                for k in field_map.keys():
                    if k in forbidden_select_fields4resume:
                        continue
                    if len(flds) > 11:
                        break
                    flds.append(k)
                sql = "select doc_id,docnm_kwd," + ",".join(flds) + sql[8:]

        if kb_ids:
            kb_filter = "(" + " OR ".join([f"kb_id = '{kb_id}'" for kb_id in kb_ids]) + ")"
            if "where" not in sql.lower():
                sql += f" WHERE {kb_filter}"
            else:
                sql += f" AND {kb_filter}"

        logging.debug(f"{question} get SQL(refined): {sql}")
        tried_times += 1
        return settings.retriever.sql_retrieval(sql, format="json"), sql

    tbl, sql = get_table()
    if tbl is None:
        return None
    if tbl.get("error") and tried_times <= 2:
        user_prompt = """
        Table name: {};
        Table of database fields are as follows:
        {}

        Question are as follows:
        {}
        Please write the SQL, only SQL, without any other explanations or text.


        The SQL error you provided last time is as follows:
        {}

        Error issued by database as follows:
        {}

        Please correct the error and write SQL again, only SQL, without any other explanations or text.
        """.format(index_name(tenant_id), "\n".join([f"{k}: {v}" for k, v in field_map.items()]), question, sql, tbl["error"])
        tbl, sql = get_table()
        logging.debug("TRY it again: {}".format(sql))

    logging.debug("GET table: {}".format(tbl))
    if tbl.get("error") or len(tbl["rows"]) == 0:
        return None

    docid_idx = set([ii for ii, c in enumerate(tbl["columns"]) if c["name"] == "doc_id"])
    doc_name_idx = set([ii for ii, c in enumerate(tbl["columns"]) if c["name"] == "docnm_kwd"])
    column_idx = [ii for ii in range(len(tbl["columns"])) if ii not in (docid_idx | doc_name_idx)]

    # compose Markdown table
    columns = (
            "|" + "|".join(
        [re.sub(r"(/.*|（[^（）]+）)", "", field_map.get(tbl["columns"][i]["name"], tbl["columns"][i]["name"])) for i in column_idx]) + (
                "|Source|" if docid_idx and docid_idx else "|")
    )

    line = "|" + "|".join(["------" for _ in range(len(column_idx))]) + ("|------|" if docid_idx and docid_idx else "")

    rows = ["|" + "|".join([remove_redundant_spaces(str(r[i])) for i in column_idx]).replace("None", " ") + "|" for r in tbl["rows"]]
    rows = [r for r in rows if re.sub(r"[ |]+", "", r)]
    if quota:
        rows = "\n".join([r + f" ##{ii}$$ |" for ii, r in enumerate(rows)])
    else:
        rows = "\n".join([r + f" ##{ii}$$ |" for ii, r in enumerate(rows)])
    rows = re.sub(r"T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]+Z)?\|", "|", rows)

    if not docid_idx or not doc_name_idx:
        logging.warning("SQL missing field: " + sql)
        return {"answer": "\n".join([columns, line, rows]), "reference": {"chunks": [], "doc_aggs": []}, "prompt": sys_prompt}

    docid_idx = list(docid_idx)[0]
    doc_name_idx = list(doc_name_idx)[0]
    doc_aggs = {}
    for r in tbl["rows"]:
        if r[docid_idx] not in doc_aggs:
            doc_aggs[r[docid_idx]] = {"doc_name": r[doc_name_idx], "count": 0}
        doc_aggs[r[docid_idx]]["count"] += 1
    return {
        "answer": "\n".join([columns, line, rows]),
        "reference": {
            "chunks": [{"doc_id": r[docid_idx], "docnm_kwd": r[doc_name_idx]} for r in tbl["rows"]],
            "doc_aggs": [{"doc_id": did, "doc_name": d["doc_name"], "count": d["count"]} for did, d in doc_aggs.items()],
        },
        "prompt": sys_prompt,
    }


def ask(question, kb_ids, tenant_id, chat_llm_name=None, search_config={}):
    doc_ids = search_config.get("doc_ids", [])
    rerank_mdl = None
    kb_ids = search_config.get("kb_ids", kb_ids)
    chat_llm_name = search_config.get("chat_id", chat_llm_name)
    rerank_id = search_config.get("rerank_id", "")
    meta_data_filter = search_config.get("meta_data_filter")

    kbs = KnowledgebaseService.get_by_ids(kb_ids)
    chat_mdl = LLMBundle(tenant_id, LLMType.CHAT, chat_llm_name)
    if not doc_ids:
        kbs, kb_route_info = route_knowledge_bases(
            question,
            kbs,
            chat_mdl,
            search_config.get("kb_router") or search_config.get("hybrid_kb_router"),
        )
        kb_ids = [kb.id for kb in kbs]
        logging.info(
            "Ask hybrid KB router applied: tenant_id=%s active_kb_ids=%s route_info=%s",
            tenant_id,
            kb_ids,
            kb_route_info,
        )

    is_knowledge_graph = all([kb.parser_id == ParserType.KG for kb in kbs])
    use_kg = bool(search_config.get("use_kg")) or has_knowledge_graph_data(kbs)
    retriever = settings.retriever if not is_knowledge_graph else settings.kg_retriever

    embd_mdl, _, _ = get_embedding_bundle_for_kbs(kbs, tenant_id)
    if rerank_id:
        rerank_mdl = LLMBundle(tenant_id, LLMType.RERANK, rerank_id)
    max_tokens = chat_mdl.max_length
    tenant_ids = list(set([kb.tenant_id for kb in kbs]))

    if meta_data_filter:
        metas = DocumentService.get_meta_by_kbs(kb_ids)
        if meta_data_filter.get("method") == "auto":
            filters: dict = gen_meta_filter(chat_mdl, metas, question)
            doc_ids.extend(meta_filter(metas, filters["conditions"], filters.get("logic", "and")))
            if not doc_ids:
                doc_ids = None
        elif meta_data_filter.get("method") == "manual":
            doc_ids.extend(meta_filter(metas, meta_data_filter["manual"], meta_data_filter.get("logic", "and")))
            if meta_data_filter["manual"] and not doc_ids:
                doc_ids = ["-999"]

    top_n = search_config.get("top_n", 12)
    kbinfos = retriever.retrieval(
        question=question,
        embd_mdl=embd_mdl,
        tenant_ids=tenant_ids,
        kb_ids=kb_ids,
        page=1,
        page_size=top_n,
        similarity_threshold=search_config.get("similarity_threshold", 0.1),
        vector_similarity_weight=search_config.get("vector_similarity_weight", 0.3),
        top=search_config.get("top_k", 1024),
        doc_ids=doc_ids,
        aggs=False,
        rerank_mdl=rerank_mdl,
        rank_feature=label_question(question, kbs)
    )

    if use_kg and not is_knowledge_graph:
        ck = settings.kg_retriever.retrieval(
            question,
            tenant_ids,
            kb_ids,
            embd_mdl,
            chat_mdl,
        )
        if ck.get("content_with_weight"):
            kbinfos["chunks"].insert(0, ck)
            kbinfos["chunks"] = dedupe_retrieval_chunks(kbinfos["chunks"])[:top_n]
            kbinfos["doc_aggs"] = rebuild_doc_aggs_from_chunks(kbinfos["chunks"])
            kbinfos["total"] = len(kbinfos["chunks"])

    kbinfos["doc_aggs"] = kbinfos.get("doc_aggs", [])
    knowledges, prompt_chunks = kb_prompt(
        kbinfos,
        max_tokens,
        return_chunk_infos=True,
    )
    logging.info(
        "Ask retrieval result: tenant_id=%s kb_ids=%s top_k=%s top_n=%s retrieved_chunks=%s prompt_chunks=%s",
        tenant_id,
        kb_ids,
        search_config.get("top_k", 1024),
        top_n,
        len(kbinfos.get("chunks", [])),
        len(prompt_chunks),
    )
    trim_reference_to_prompt_chunks(kbinfos, prompt_chunks)
    sys_prompt = PROMPT_JINJA_ENV.from_string(ASK_SUMMARY).render(knowledge="\n".join(knowledges))

    msg = [{"role": "user", "content": question}]

    def decorate_answer(answer):
        nonlocal knowledges, kbinfos, sys_prompt
        if is_model_knowledge_answer(answer):
            return {"answer": answer, "reference": {"chunks": [], "doc_aggs": []}, "prompt": sys_prompt}

        citation_payloads = get_citation_payloads(kbinfos)
        idx = set()
        if citation_payloads:
            payload_indexes, payload_contents, payload_vectors = zip(*citation_payloads)
            answer, idx = retriever.insert_citations(
                answer,
                list(payload_contents),
                list(payload_vectors),
                embd_mdl,
                tkweight=0.7,
                vtweight=0.3,
            )
            idx = {payload_indexes[int(i)] for i in idx if int(i) < len(payload_indexes)}
        idx = set([kbinfos["chunks"][int(i)]["doc_id"] for i in idx])
        recall_docs = [d for d in kbinfos["doc_aggs"] if d["doc_id"] in idx]
        if not recall_docs:
            recall_docs = kbinfos["doc_aggs"]
        kbinfos["doc_aggs"] = recall_docs
        refs = deepcopy(kbinfos)
        for c in refs["chunks"]:
            if c.get("vector"):
                del c["vector"]

        if answer.lower().find("invalid key") >= 0 or answer.lower().find("invalid api") >= 0:
            answer += " Please set LLM API-Key in 'User Setting -> Model Providers -> API-Key'"
        refs["chunks"] = chunks_format(refs)
        return {"answer": answer, "reference": refs}

    answer = ""
    for ans in chat_mdl.chat_streamly(sys_prompt, msg, {"temperature": 0.1}):
        answer = ans
        yield {"answer": answer, "reference": {}}
    yield decorate_answer(answer)


def gen_mindmap(question, kb_ids, tenant_id, search_config={}):
    meta_data_filter = search_config.get("meta_data_filter", {})
    doc_ids = search_config.get("doc_ids", [])
    rerank_id = search_config.get("rerank_id", "")
    rerank_mdl = None
    kbs = KnowledgebaseService.get_by_ids(kb_ids)
    if not kbs:
        return {"error": "No KB selected"}
    tenant_ids = list(set([kb.tenant_id for kb in kbs]))

    embd_mdl, _, _ = get_embedding_bundle_for_kbs(kbs, tenant_id)
    chat_mdl = LLMBundle(tenant_id, LLMType.CHAT, llm_name=search_config.get("chat_id", ""))
    if rerank_id:
        rerank_mdl = LLMBundle(tenant_id, LLMType.RERANK, rerank_id)

    if meta_data_filter:
        metas = DocumentService.get_meta_by_kbs(kb_ids)
        if meta_data_filter.get("method") == "auto":
            filters: dict = gen_meta_filter(chat_mdl, metas, question)
            doc_ids.extend(meta_filter(metas, filters["conditions"], filters.get("logic", "and")))
            if not doc_ids:
                doc_ids = None
        elif meta_data_filter.get("method") == "manual":
            doc_ids.extend(meta_filter(metas, meta_data_filter["manual"], meta_data_filter.get("logic", "and")))
            if meta_data_filter["manual"] and not doc_ids:
                doc_ids = ["-999"]

    ranks = settings.retriever.retrieval(
        question=question,
        embd_mdl=embd_mdl,
        tenant_ids=tenant_ids,
        kb_ids=kb_ids,
        page=1,
        page_size=search_config.get("top_n", 12),
        similarity_threshold=search_config.get("similarity_threshold", 0.2),
        vector_similarity_weight=search_config.get("vector_similarity_weight", 0.3),
        top=search_config.get("top_k", 1024),
        doc_ids=doc_ids,
        aggs=False,
        rerank_mdl=rerank_mdl,
        rank_feature=label_question(question, kbs),
    )
    mindmap = MindMapExtractor(chat_mdl)
    mind_map = trio.run(mindmap, [c["content_with_weight"] for c in ranks["chunks"]])
    return mind_map.output
