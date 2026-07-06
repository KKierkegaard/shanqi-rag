# -*- coding: utf-8 -*-
import os
import re
import sys
from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn

# 获取当前文件所在目录的父目录（即doc_gen目录）
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)

# 将父目录添加到Python路径
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from tools.model_call import ask_model
from tools.reference_loader import build_reference_context, read_uploaded_references


def read_docx_text(file_path):
    """读取Word文档中的正文与表格文本"""
    try:
        doc = Document(file_path)
        parts = []

        for p in doc.paragraphs:
            t = p.text.strip()
            if t:
                parts.append(t)

        for table in doc.tables:
            for row in table.rows:
                row_text = []
                for cell in row.cells:
                    ct = cell.text.strip()
                    if ct:
                        row_text.append(ct)
                if row_text:
                    parts.append(" | ".join(row_text))

        return "\n".join(parts)
    except Exception as e:
        print(f"读取失败: {e}")
        return ""


def read_docx_summary(file_path, topic):
    """先对源文档做概括摘要"""
    source_text = read_docx_text(file_path)
    prompt = f"""
你是项目文档助手，请先对以下源文档做概括摘要。

要求：
1. 只输出纯文本摘要
2. 摘要应简短、客观、适合作为上下文前置摘要
3. 只保留与项目背景、项目编码、项目名称、项目经理、预算、费用支出相关的信息
4. 不要输出代码块、不要加引号

【用户输入主题及生成要求】
{topic}

【源文档信息】
{source_text}
"""
    return ask_model(prompt)


def clean_plain_text(text):
    """清理普通文本输出，去掉代码块包裹与引号"""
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

    raise ValueError(f"模型返回空内容或调用失败，最后一次错误: {last_error}")


def build_info_pool(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    return f"""
【用户输入主题及生成要求】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()


def generate_field(field_name, field_requirement, topic, info_pool):
    prompt = f"""
你是项目预算执行报告撰写助手。

【用户输入主题及生成要求】
{topic}

【字段名称】
{field_name}

【字段要求】
{field_requirement}

【信息池】
{info_pool}

要求：
1. 只输出该字段内容
2. 外部参考资料有明确内容时优先采用，并结合源文档提取；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档和模板要求生成
3. 内容要简洁、保守、真实
4. 不要输出代码块、不要加引号、不要解释
5. 涉及生成人员姓名，编码或费用的，只输出姓名，编码或费用，不要输出其他内容。项目计划写简单点，一两句话。
"""
    return call_model_text(prompt)


def replace_placeholder_in_tables(doc, placeholder, new_text, font_size=11):
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    if placeholder in paragraph.text:
                        paragraph.text = paragraph.text.replace(placeholder, new_text, 1)
                        for run in paragraph.runs:
                            run.font.name = "宋体"
                            if run._element.rPr is not None:
                                run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                            run.font.size = Pt(font_size)
                            run.font.bold = False
                        return True
    return False


def main():
    template_file = os.path.join(current_dir, "E9-2160-V2 项目预算执行报告模版.docx")
    source_file = os.path.join(current_dir, "e9-1源文档.docx")
    output_file = os.path.join(current_dir, "E9-2160-V2 项目预算执行报告.docx")

    topic = input("请输入项目主题及生成要求: ").strip()
    if not topic:
        raise ValueError("主题及生成要求不能为空")

    source_text = read_docx_text(source_file)
    source_summary = read_docx_summary(source_file, topic)
    reference_text, reference_instruction = read_uploaded_references()
    knowledge_text_1 = reference_text
    knowledge_text_2 = ""

    info_pool = build_info_pool(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)

    field_requirements = {
        "P0": "项目编码，填写SIPD中项目注册编码。只输出数据。",
        "P1": "项目名称，填写SIPD中项目注册名称。只输出名称。",
        "P2": "项目经理，填写SIPD中项目经理。只输出人名",
        "P3": "项目管理人员，填写技术协同中心对应的项目管理人员。只输出人名",
        "P4": "项目计划，填写项目的开发周期计划。一两句话。",
        "P5": "项目预算总费用(元)，填写公司立项时批准的项目预算费用。只输出数字，如800000，不要加万元",
        "P6": "项目号(财务)，填写公司立项后的项目号。只输出数据",
        "P7": "预算号，填写财务统一的预算号。只输出数据",
        "PA": "设计预算，填写设计阶段预算的费用。只输出数字",
        "PB": "设计实际支出，填写设计阶段实际支出的费用。只输出数字，如800000，不要加万元",
        "PC": "试制预算，填写试制阶段预算的费用。只输出数字，如800000，不要加万元",
        "PDD": "试制实际支出，填写试制阶段实际支出的费用。只输出数字，如800000，不要加万元",
        "PE": "试验预算，填写试验阶段预算的费用。只输出数字，如800000，不要加万元",
        "PF": "试验实际支出，填写试验阶段实际支出的费用。只输出数字，如800000，不要加万元",
        "PG": "其他预算，填写其他预算的费用。只输出数字，如800000，不要加万元",
        "PH": "其他实际支出，填写其他过程实际支出的费用。只输出数字，如800000，不要加万元",
        "PI": "预算偏差分析，通过项目实际支出费用和预算费用的偏差，围绕项目设计、试制、试验等开发过程分析项目费用产生偏差的原因，从而判断项目是否达到预期的目标与效果。",
        "PJ": "结论和建议，通过预算偏差分析得出该项目预算费用执行结论，从项目设计、试制、试验等开发过程提出合理的建议。"
    }

    # 先生成全部字段内容
    generated = {}
    for key, requirement in field_requirements.items():
        print(f"正在生成 {key}...")
        generated[key] = generate_field(key, requirement, topic, info_pool)
        print(f"{key} 生成完成")

    doc = Document(template_file)

    # 替换模板中对应占位符
    for key, value in generated.items():
        success = replace_placeholder_in_tables(doc, key, value, font_size=11)
        if not success:
            print(f"⚠️ 未在模板中找到占位符 {key}")

    doc.save(output_file)
    print(f"✅ 文档已保存: {output_file}")


if __name__ == "__main__":
    main()
