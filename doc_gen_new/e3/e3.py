# -*- coding: utf-8 -*-
import os
import json
import re
import sys
from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH

# 获取当前文件所在目录的父目录（即doc_gen目录）
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)

# 将父目录添加到Python路径
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from tools.model_call import ask_model
from tools.reference_loader import build_reference_context, read_uploaded_references


def compact_context(text, query="", max_chars=5000):
    """按主题关键词保留最相关片段，避免小上下文模型超限。"""
    text = re.sub(r"\n{3,}", "\n\n", text or "").strip()
    if len(text) <= max_chars:
        return text

    terms = {
        item.lower()
        for item in re.findall(r"[\u4e00-\u9fff]{2,}|[A-Za-z0-9][A-Za-z0-9_.+-]{1,}", query or "")
        if len(item.strip()) >= 2
    }
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n|\n", text) if part.strip()]
    scored = []
    for idx, paragraph in enumerate(paragraphs):
        lowered = paragraph.lower()
        score = sum(1 for term in terms if term in lowered)
        if idx < 12:
            score += 1
        scored.append((score, idx, paragraph))

    selected = []
    total = 0
    for _, _, paragraph in sorted(scored, key=lambda item: (-item[0], item[1])):
        if total >= max_chars:
            break
        remain = max_chars - total
        selected.append(paragraph[:remain])
        total += len(selected[-1]) + 2

    selected.sort(key=lambda paragraph: text.find(paragraph[:30]) if paragraph else 10**9)
    return "\n\n".join(selected).strip()


def read_docx_text(file_path):
    """读取Word文档中的正文与表格文字"""
    try:
        doc = Document(file_path)
        paragraphs = []
        tables = []

        for p in doc.paragraphs:
            t = p.text.strip()
            if t:
                paragraphs.append(t)

        for table in doc.tables:
            table_lines = []
            for row in table.rows:
                row_text = []
                for cell in row.cells:
                    ct = cell.text.strip()
                    if ct:
                        row_text.append(ct)
                if row_text:
                    table_lines.append(" | ".join(row_text))
            if table_lines:
                tables.append("\n".join(table_lines))

        result = ""
        if paragraphs:
            result += "【正文段落】\n" + "\n".join(paragraphs)
        if tables:
            if result:
                result += "\n\n"
            result += "【表格信息】\n" + "\n\n".join(tables)

        return result.strip()
    except Exception as e:
        print(f"读取文档失败: {e}")
        return ""


def read_docx_summary(file_path, topic):
    """先对源文档做概括摘要"""
    source_text = compact_context(read_docx_text(file_path), topic, max_chars=6000)
    prompt = f"""
你是资深整车试验任务书编制专家，请先对以下源文档做概括摘要。

要求：
1. 只输出纯文本摘要
2. 摘要应简短、客观、适合作为上下文前置摘要
3. 只保留与项目来源、项目目标、风险、试验方法相关的信息
4. 不要输出代码块、不要加引号

【用户输入主题及生成要求】
{topic}

【源文档信息】
{source_text}
"""
    return ask_model(prompt)


def clean_json_string(json_str):
    """清理JSON字符串，移除代码块包裹"""
    json_str = json_str.strip()

    if json_str.startswith("```json"):
        json_str = re.sub(r"^```json\s*|\s*```$", "", json_str, flags=re.DOTALL)
    elif json_str.startswith("```"):
        json_str = re.sub(r"^```\s*|\s*```$", "", json_str, flags=re.DOTALL)

    return json_str.strip()


def clean_plain_text(text):
    """清理普通文本输出，去掉代码块和引号"""
    if not text:
        return ""

    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z0-9_]*\s*", "", t)
        t = re.sub(r"\s*```$", "", t)

    if t.startswith('"') and t.endswith('"') and len(t) >= 2:
        t = t[1:-1].strip()
    if t.startswith("'") and t.endswith("'") and len(t) >= 2:
        t = t[1:-1].strip()

    return t.strip()


def call_model_json(prompt, max_retry=3):
    """调用模型并解析JSON，失败自动重试"""
    last_error = None
    resp = ""

    for attempt in range(max_retry):
        try:
            resp = ask_model(prompt)
            cleaned = clean_json_string(resp)
            return json.loads(cleaned)
        except Exception as e:
            last_error = e
            print(f"第 {attempt + 1} 次解析JSON失败: {e}")
            print("模型原始返回内容如下：")
            print(resp)

    raise ValueError(f"模型返回内容无法解析为JSON，最后一次错误: {last_error}")


def call_model_text(prompt, max_retry=3):
    """调用模型返回纯文本，失败重试"""
    last_error = None
    resp = ""

    for attempt in range(max_retry):
        try:
            resp = ask_model(prompt)
            if resp and resp.strip():
                return clean_plain_text(resp)
        except Exception as e:
            last_error = e
            print(f"第 {attempt + 1} 次调用模型失败: {e}")
            print(resp)

    raise ValueError(f"模型返回空内容或调用失败，最后一次错误: {last_error}")


def validate_keys(data, required_keys, name="JSON结果"):
    missing = [k for k in required_keys if k not in data]
    if missing:
        raise ValueError(f"{name}缺少字段: {missing}")


def set_paragraph_font(paragraph, font_name="宋体", font_size=10.5, bold=False, align=None):
    for run in paragraph.runs:
        run.font.name = font_name
        if run._element.rPr is not None:
            run._element.rPr.rFonts.set(qn("w:eastAsia"), font_name)
        run.font.size = Pt(font_size)
        run.font.bold = bold

    if align is not None:
        paragraph.alignment = align


def iter_all_paragraphs(doc):
    """按文档阅读顺序返回正文段落与表格段落"""
    for p in doc.paragraphs:
        yield p

    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    yield p


def replace_nth_text(doc, target, new_text, nth=1, font_name="宋体", font_size=10.5, bold=False, align=None):
    """替换全局第n次出现的target"""
    count = 0
    for p in iter_all_paragraphs(doc):
        if target in p.text:
            remain = p.text.count(target)
            for _ in range(remain):
                count += 1
                if count == nth:
                    p.text = p.text.replace(target, new_text, 1)
                    set_paragraph_font(p, font_name=font_name, font_size=font_size, bold=bold, align=align)
                    return True
    return False


def replace_first_placeholder(doc, placeholder, new_text, font_name="宋体", font_size=10.5, bold=False, align=None):
    """替换第一个占位符并设置格式"""
    for p in iter_all_paragraphs(doc):
        if placeholder in p.text:
            p.text = p.text.replace(placeholder, new_text, 1)
            set_paragraph_font(p, font_name=font_name, font_size=font_size, bold=bold, align=align)
            return True
    return False


def generate_outline(product_info, style_constraint):
    """生成试验任务书总规划"""
    prompt = f"""
你是资深整车试验与标定工程专家，请基于信息池生成《试验任务书》写作规划。

{style_constraint}

要求：
1. 只输出JSON
2. 不要直接输出P1~P8正文
3. 只输出以下字段：
{{
  "project_name": "文档名称，类似XXX实验任务书",
  "task_source_core": "任务来源与项目背景摘要",
  "project_goal_core": "项目目标与关键指标摘要",
  "risk_core": "风险项说明摘要",
  "calibration_core": "标定说明摘要",
  "standard_core": "试验引用标准摘要",
  "acceptance_core": "标定验收方法摘要",
  "performance_method_1_core": "实验方法-性能1摘要",
  "performance_method_2_core": "实验方法-性能2摘要",
  "key_assumptions": "支撑全文的一组关键假设"
}}

信息池：
{product_info}
"""

    outline = call_model_json(prompt)
    required = [
        "project_name",
        "task_source_core",
        "project_goal_core",
        "risk_core",
        "calibration_core",
        "standard_core",
        "acceptance_core",
        "performance_method_1_core",
        "performance_method_2_core",
        "key_assumptions"
    ]
    validate_keys(outline, required, "outline")
    return outline


def generate_project_name(topic, outline, product_info, style_constraint):
    """生成文档名称"""
    outline_text = json.dumps(outline, ensure_ascii=False, indent=2)
    prompt = f"""
你是资深整车试验工程师，请生成文档名称，类似XXX试验任务书

{style_constraint}

【用户输入主题及生成要求（优先）】
{topic}

【总规划】
{outline_text}

【信息池】
{product_info}

输出要求：
1. 类似：XXX实验任务书
2. 简洁专业，通常8~30字
3. 不要引号，不要代码块，不要解释
"""
    name = call_model_text(prompt).strip()
    if not name:
        name = topic
    return name


def generate_section(section_key, section_title, section_requirement, outline, product_info, previous_sections, style_constraint):
    """分段生成P1~P8纯文本"""
    previous_text = "\n\n".join([f"{k}：{v}" for k, v in previous_sections.items()])
    outline_text = json.dumps(outline, ensure_ascii=False, indent=2)

    prompt = f"""
你是资深整车试验任务书编制专家，正在撰写《试验任务书》的一个章节。

{style_constraint}

【全文总规划】
{outline_text}

【信息池】
{product_info}

【已完成章节】
{previous_text if previous_text else "无"}

【当前章节编号】
{section_key}

【当前章节标题】
{section_title}

【当前章节写作要求】
{section_requirement}

输出要求：
1. 只输出当前章节正文，不要输出JSON
2. 不要输出标题，只输出正文内容
3. 不要输出代码块，不要引号
4. 与总规划和前文逻辑一致
5. 内容可直接用于工程文档
6. 涉及准确数据时优先从用户输入主题及生成要求、源文档摘要、源文档原文和外部参考资料中提取；若外部参考资料中有对应数据则直接采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
"""
    return call_model_text(prompt).strip()


def main():
    print("启动 E3 生成脚本...")
    topic = input("请输入文档主题及生成要求: ").strip()
    if not topic:
        raise ValueError("主题及生成要求不能为空。")
    source_path = os.path.join(current_dir, "E3-1280-CPR3.1.27-V2 试验任务书[模板+填写指南].docx")
    reference_text, reference_instruction = read_uploaded_references()
    knowledge_text_1 = reference_text
    knowledge_text_2 = ""

    source_text = compact_context(read_docx_text(source_path), topic, max_chars=4500)
    source_summary = compact_context(read_docx_summary(source_path, topic), topic, max_chars=1600)
    knowledge_text_1 = compact_context(knowledge_text_1, topic, max_chars=3500)
    knowledge_text_2 = compact_context(knowledge_text_2, topic, max_chars=3500)

    product_info = f"""
【用户输入主题及生成要求】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()

    style_constraint = """
写作风格要求：
1. 语言专业、客观、工程化，直接进入主题。
2. 严禁使用“综上所述”“总之”等空泛表达。
3. 优先提取信息池中的已有数据；缺失时可合理推断。
4. 输出必须可直接用于试验任务书。
5. 所有生成的内容最前面不用空两格。
"""

    section_requirements = {
        "P1": "生成任务来源。参考：根据XXX年开发计划，为提升XXX竞争力，开发XXXX车型，重点搭载新开发的XXXX、XXXX零部件系统，项目编号：SZQ-20XX-XXXX。",
        "P2": "生成项目目标。需含立项目标、关键指标和围绕目标的验证策划，可包含条目化内容。",
        "P3": "生成风险项说明。需覆盖新结构、新系统、新动力匹配、主观评价及目标达成验证等核心风险。",
        "P4": "生成标定说明。明确哪些控制策略需完成标定后再启动性能试验。",
        "P5": "生成试验引用标准。优先输出标准编号+名称，按行组织。",
        "P6": "生成标定验收方法。说明验收组成、方法依据和功能/性能验收方式。",
        "P7": "生成实验方法-性能（1）。明确参考标准、工况、对比样车和评价方法。不要有x.x.x或者x.x.x.x的编号。",
        "P8": "生成实验方法-性能（2）。明确动力性/换挡策略等典型试验项目与执行方式。不要有x.x.x或者x.x.x.x的编号。"
    }

    section_titles = {
        "P1": "任务来源",
        "P2": "项目目标",
        "P3": "风险项说明",
        "P4": "标定说明",
        "P5": "试验引用标准",
        "P6": "标定验收方法",
        "P7": "实验方法-性能1",
        "P8": "实验方法-性能2"
    }

    print("开始生成outline...")
    outline = generate_outline(product_info, style_constraint)
    print("outline生成完成。")

    print("开始生成项目名称...")
    project_name = generate_project_name(topic, outline, product_info, style_constraint)
    print(f"项目名称：{project_name}")

    print("开始分段生成P1~P8...")
    sections = {}
    for i in range(1, 9):
        key = f"P{i}"
        section_text = generate_section(
            section_key=key,
            section_title=section_titles[key],
            section_requirement=section_requirements[key],
            outline=outline,
            product_info=product_info,
            previous_sections=sections,
            style_constraint=style_constraint
        )
        sections[key] = section_text
        print(f"{key} 生成完成，字数：{len(section_text)}")

    template_path = os.path.join(current_dir, "E3-1280-CPR3.1.27-V2 试验任务书模版.docx")
    output_path = os.path.join(current_dir, "E3-1280-CPR3.1.27-V2 试验任务书.docx")

    doc = Document(template_path)

    title_text = f"{project_name}"
    ok_t1 = replace_first_placeholder(
        doc,
        "T1",
        title_text,
        font_name="黑体",
        font_size=26,
        bold=False,
        align=WD_ALIGN_PARAGRAPH.CENTER
    )

    ok_t2 = replace_first_placeholder(
        doc,
        "T2",
        title_text,
        font_name="黑体",
        font_size=16,
        bold=False,
        align=WD_ALIGN_PARAGRAPH.CENTER
    )

    all_ok = True
    for i in range(1, 9):
        key = f"Para{i}"
        ok = replace_first_placeholder(doc, key, sections[f"P{i}"])
        if not ok:
            all_ok = False
            print(f"未找到占位符：{key}")

    doc.save(output_path)

    print("=" * 50)
    print(f"文档已保存：{output_path}")
    print(f"第一个T替换：{'成功' if ok_t1 else '失败'}")
    print(f"第二个T替换：{'成功' if ok_t2 else '失败'}")
    print(f"P1~P8替换：{'成功' if all_ok else '部分失败'}")
    print("=" * 50)


if __name__ == "__main__":
    main()
