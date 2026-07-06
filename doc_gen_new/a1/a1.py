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


def clean_json_string(json_str):
    """清理JSON字符串，移除可能的额外字符"""
    json_str = json_str.strip()

    if json_str.startswith("```json"):
        json_str = re.sub(r"^```json\s*|\s*```$", "", json_str, flags=re.DOTALL)
    elif json_str.startswith("```"):
        json_str = re.sub(r"^```\s*|\s*```$", "", json_str, flags=re.DOTALL)

    return json_str.strip()


def clean_plain_text(text):
    """清理普通文本输出，去掉代码块包裹"""
    if not text:
        return ""

    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)

    return text.strip()


def call_model_json(prompt, max_retry=3):
    """
    调用模型并解析JSON，失败自动重试
    """
    last_error = None
    resp = ""

    for attempt in range(max_retry):
        try:
            resp = ask_model(prompt)
            cleaned = clean_json_string(resp)
            return json.loads(cleaned)
        except Exception as e:
            last_error = e
            print(f"\n第 {attempt + 1} 次解析JSON失败: {e}")
            print("模型原始返回内容如下：")
            print(resp)

    raise ValueError(f"模型返回内容无法解析为JSON，最后一次错误: {last_error}")


def call_model_text(prompt, max_retry=3):
    """
    调用模型返回纯文本，失败重试
    """
    last_error = None
    resp = ""

    for attempt in range(max_retry):
        try:
            resp = ask_model(prompt)
            if resp and resp.strip():
                return clean_plain_text(resp)
        except Exception as e:
            last_error = e
            print(f"\n第 {attempt + 1} 次调用模型失败: {e}")
            print(resp)

    raise ValueError(f"模型返回空内容或调用失败，最后一次错误: {last_error}")


def validate_keys(data, required_keys, name="JSON结果"):
    """
    校验JSON里是否包含指定字段
    """
    missing = [k for k in required_keys if k not in data]
    if missing:
        raise ValueError(f"{name}缺少字段: {missing}")


def read_docx_text(file_path):
    """
    读取Word文档中的所有文字内容，按“正文段落 + 表格信息”结构输出
    """
    try:
        doc = Document(file_path)

        paragraphs = []
        tables = []

        for paragraph in doc.paragraphs:
            text = paragraph.text.strip()
            if text:
                paragraphs.append(text)

        for table in doc.tables:
            table_lines = []
            for row in table.rows:
                row_text = []
                for cell in row.cells:
                    cell_text = cell.text.strip()
                    if cell_text:
                        row_text.append(cell_text)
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

    except FileNotFoundError:
        print(f"错误：找不到文件 '{file_path}'")
        return None
    except Exception as e:
        print(f"读取文档时出现错误: {str(e)}")
        return None


def replace_text_keep_format(doc, old_text, new_text):
    """
    将文档中第一个匹配的指定内容替换为新内容，新内容格式设置为宋体小四
    """
    replaced = False

    for paragraph in doc.paragraphs:
        if old_text in paragraph.text and not replaced:
            print(f"找到要替换的内容: '{old_text}'")
            print(f"所在段落原文: {paragraph.text}")

            paragraph.text = paragraph.text.replace(old_text, new_text)
            replaced = True

            for run in paragraph.runs:
                run.font.name = "宋体"
                if run._element.rPr is not None:
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                run.font.size = Pt(12)  # 小四12磅

            paragraph.paragraph_format.line_spacing = 1.5
            paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            break

    return replaced


def replace_text_in_table(doc, old_text, new_text):
    """
    将文档中第一个匹配的指定内容替换为新内容，仅在表格中查找，替换后设置为宋体五号
    """
    replaced = False

    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    if old_text in paragraph.text and not replaced:
                        print(f"在表格中找到要替换的内容: '{old_text}'")

                        paragraph.text = paragraph.text.replace(old_text, new_text)
                        replaced = True

                        for run in paragraph.runs:
                            run.font.name = "宋体"
                            if run._element.rPr is not None:
                                run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                            run.font.size = Pt(10.5)  # 五号10.5磅

                        break
                if replaced:
                    break
            if replaced:
                break
        if replaced:
            break

    return replaced


def generate_outline(product_info, style_constraint):
    """
    先生成全文规划，作为后续逐段生成的统一依据
    """
    prompt = f"""
你是一个资深产品规划与工程文档撰写专家，请基于以下信息生成“产品开发建议书写作规划”。

{style_constraint}

要求：
1. 只输出JSON
2. 不要直接输出P1到P9正文
3. 只输出以下字段：
{{
  "topic_summary": "一句话概括主题与产品方向",
  "market_background": "背景、现状、行业趋势与市场容量摘要",
  "target_market": "目标细分市场摘要",
  "customer_focus": "客户类型与核心关注点摘要",
  "product_plan": "产品规划与竞争定位摘要",
  "development_goal": "开发目标与关键指标摘要",
  "competition_analysis": "竞争力分析摘要",
  "sales_forecast": "未来五年销量规划摘要",
  "price_analysis": "终端售价分析摘要",
  "sop_plan": "上市时间/SOP摘要",
  "key_assumptions": "支撑全文逻辑的一组关键假设"
}}

【摘要要求】
先基于用户输入主题及生成要求、源文档和可选外部参考资料做概括摘要，再据此生成下述规划。

【信息池】
{product_info}
"""
    outline = call_model_json(prompt)
    required = [
        "topic_summary",
        "market_background",
        "target_market",
        "customer_focus",
        "product_plan",
        "development_goal",
        "competition_analysis",
        "sales_forecast",
        "price_analysis",
        "sop_plan",
        "key_assumptions"
    ]
    validate_keys(outline, required, "outline")
    return outline


def generate_section(section_key, section_title, section_requirement, outline, product_info, previous_sections, style_constraint):
    """
    逐段生成P1~P9，直接返回纯文本
    """
    previous_text = "\n\n".join([f"{k}：{v}" for k, v in previous_sections.items()])
    outline_text = json.dumps(outline, ensure_ascii=False, indent=2)

    prompt = f"""
你是一个资深产品规划经理，正在撰写《产品开发建议书》的一个章节。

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
3. 不要输出代码块
4. 与全文总规划保持一致
5. 与已完成章节逻辑一致，不能冲突
6. 内容尽量写扎实，突出市场、数据、逻辑、竞品、配置、指标、价格、销量等关键点
7. 严禁出现“综上所述”“总之”“不仅如此”“通过...可以...”等表达
8. 语言风格专业、客观、冷峻，不要学生腔，不要空话
9. 每段尽量写长一点，建议400字以上
"""
    return call_model_text(prompt).strip()


def generate_metric_table(p5_text, outline, style_constraint):
    """
    生成关键指标表：A1~A3, B1~B3, C1~C3
    """
    outline_text = json.dumps(outline, ensure_ascii=False, indent=2)

    prompt = f"""
你是一个严谨细致的工程文档撰写助手，请根据以下信息填写“关键指标表”。

{style_constraint}

【全文规划】
{outline_text}

【P5开发目标及关键指标】
{p5_text}

要求：
1. 表格有3行数据
2. 三列分别是：关注项、项目、指标
3. 输出JSON
4. 字段必须为：
{{
  "A1":"第1行关注项",
  "B1":"第1行项目",
  "C1":"第1行指标",
  "A2":"第2行关注项",
  "B2":"第2行项目",
  "C2":"第2行指标",
  "A3":"第3行关注项",
  "B3":"第3行项目",
  "C3":"第3行指标"
}}
5. 指标尽量量化，可包括性能、成本、可靠性、效率、寿命、安全性、交付周期等
6. 不要解释，不要输出表名，不要输出Markdown
"""
    result = call_model_json(prompt)
    required = ["A1", "B1", "C1", "A2", "B2", "C2", "A3", "B3", "C3"]
    validate_keys(result, required, "关键指标表")
    return result


def generate_sales_table(p7_text, outline, style_constraint):
    """
    生成销量表：D1~D5, E1~E5
    D1~D5 = 未来五年总量预测
    E1~E5 = 本产品未来五年预计销量
    """
    outline_text = json.dumps(outline, ensure_ascii=False, indent=2)

    prompt = f"""
你是一个严谨细致的工程文档撰写助手，请根据以下信息填写“产品销量表”。

{style_constraint}

【全文规划】
{outline_text}

【P7销量规划】
{p7_text}

要求：
1. 预测未来五年的市场总量和本产品预计销量
2. 输出JSON
3. 字段必须为：
{{
  "D1":"第1年总量",
  "D2":"第2年总量",
  "D3":"第3年总量",
  "D4":"第4年总量",
  "D5":"第5年总量",
  "E1":"第1年本产品销量",
  "E2":"第2年本产品销量",
  "E3":"第3年本产品销量",
  "E4":"第4年本产品销量",
  "E5":"第5年本产品销量"
}}
4. 只输出数字或可直接入表的值，不要解释
5. 本产品销量不能大于市场总量
6. 销量趋势要和前文市场逻辑一致
"""
    result = call_model_json(prompt)
    required = ["D1", "D2", "D3", "D4", "D5", "E1", "E2", "E3", "E4", "E5"]
    validate_keys(result, required, "销量表")
    return result

def generate_title(topic, outline, style_constraint):
    """
    生成文档标题
    """
    outline_text = json.dumps(outline, ensure_ascii=False, indent=2)

    prompt = f"""
你是一个资深产品规划经理，请为以下产品生成《产品开发建议书》的标题。

{style_constraint}

【用户输入主题及生成要求】
{topic}

【全文规划】
{outline_text}

要求：
1. 标题格式为：XXX车型产品开发建议书 或 XXX产品开发建议书
2. XXX部分需要从用户输入主题及生成要求中提炼文档主题，体现产品核心特征
3. 标题简洁、专业，一般不超过20个字
4. 只输出标题，不要输出其他内容
5. 不要加引号或代码块
"""
    return call_model_text(prompt).strip()
    
def replace_title(doc, old_text, new_text):
    """
    将文档中第一个匹配的指定内容替换为新标题
    设置字体：宋体48号，居中对齐
    """
    replaced = False

    for paragraph in doc.paragraphs:
        if old_text in paragraph.text and not replaced:
            print(f"找到标题占位符: '{old_text}'")
            print(f"所在段落原文: {paragraph.text}")

            paragraph.text = paragraph.text.replace(old_text, new_text)
            replaced = True

            # 设置字体
            for run in paragraph.runs:
                run.font.name = "宋体"
                if run._element.rPr is not None:
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
                run.font.size = Pt(36)  # 48号字体，48磅（Pt(48)）

            # 设置居中对齐
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER

            break

    return replaced

if __name__ == "__main__":
    # 1. 读取本次上传的外部参考资料（未上传则为空）
    source_file = os.path.join(current_dir, "a1源文档.docx")
    reference_text, reference_instruction = read_uploaded_references()
    reference_context = build_reference_context(reference_text)
    knowledge_text_1 = reference_text
    knowledge_text_2 = ""

    # 2. 输入主题及生成要求
    topic = input("请输入文档主题及生成要求: ").strip()
    if not topic:
        raise ValueError("主题及生成要求不能为空。")

    # 3. 读取源文档并先做摘要
    source_text = read_docx_text(source_file)
    source_summary_prompt = f"""
你是资深产品规划与工程文档撰写专家，请先对以下源文档做概括摘要。

要求：
1. 只输出纯文本摘要
2. 摘要应简短、客观、适合作为上下文前置摘要
3. 只保留与产品开发、背景、目标、配置、约束相关的信息
4. 不要输出代码块、不要加引号

【用户输入主题及生成要求】
{topic}

【源文档信息】
{source_text}
"""
    source_summary = call_model_text(source_summary_prompt)

    # 4. 组装信息池
    product_info = f"""
【用户输入主题及生成要求】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{reference_context}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档和模板要求生成。
""".strip()

    section_requirements = {
        "P1": "背景与现状分析，需要写背景及现状分析、新产品的目标市场分析、竞争对手、行业趋势及市场容量。",
        "P2": "目标市场定位，需要写新产品的目标细分市场、使用场景、运行环境及运营特点。",
        "P3": "客户核心关注点，需要写客户类型、核心关注点。",
        "P4": "产品规划，需要写新开发产品/车型规划、产品竞争定位。",
        "P5": "开发目标及关键指标，需要写开发什么产品、该产品达到的效果、关键性能指标定义、客户需求特殊配置或要求。",
        "P6": "产品竞争力分析，需要围绕功能配置、性能指标与潜在竞品进行对比分析，基于客户核心价值塑造产品核心卖点。",
        "P7": "销量规划，需要写产品销量及生命周期预测及规划，写未来五年的总量预测和本产品预计销量。字数不用写太多，真实保守",
        "P8": "终端售价分析，需要根据市场接受程度、竞争分析确定终端售价。",
        "P9": "上市时间SOP，需要写上市时间计划分析说明。"
    }

    section_titles = {
        "P1": "背景与现状分析",
        "P2": "目标市场定位",
        "P3": "客户核心关注点",
        "P4": "产品规划",
        "P5": "开发目标及关键指标",
        "P6": "产品竞争力分析",
        "P7": "销量规划",
        "P8": "终端售价分析",
        "P9": "上市时间SOP"
    }

    style_constraint = """
写作风格要求：
1. 严禁使用“综上所述”、“总之”、“不仅如此”等连接词。
2. 模仿资深产品规划经理口吻，专业、客观、冷峻。
3. 重点描述数据和逻辑，而非宏观叙述。
4. 每一部分直接进入主题，不要开场白。
5. 修正逻辑不符的数据，确保P1到P9前后逻辑一致，如售价与配置匹配，销量与趋势匹配。
6. 去AI化，删除“综上所述”、“不仅如此”、“通过...可以...”等学生腔表达。
7. 数字化，将模糊描述改为更具体的数字化表达。
8. 每段篇幅尽量长一点，建议400字以上。
9. 涉及数据生成时，优先从【外部参考资料】中检索；若外部参考资料已有对应数据则直接采用，若没有则结合用户输入主题及生成要求、源文档概括摘要和源文档原文合理推断，但必须与全文逻辑一致。
"""

    print("\n开始生成全文规划 outline...")
    outline = generate_outline(product_info, style_constraint)
    print("outline 生成完成。")

    print("\n开始生成文档标题...")
    doc_title = generate_title(topic, outline, style_constraint)
    print(f"文档标题生成完成：{doc_title}")

    print("\n开始逐段生成 P1~P9...")
    sections = {}
    for i in range(1, 10):
        key = f"P{i}"
        print(f"\n正在生成 {key}：{section_titles[key]}")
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
    
    template_path = os.path.join(current_dir, "A1-0060-V2 产品开发建议书模版.docx")
    doc = Document(template_path)

    # 替换标题（专用函数）
    print("\n开始回填标题...")
    title_replaced = replace_title(doc, "T", doc_title)
    if not title_replaced:
        print("未找到标题占位符 T")

    print("\n开始回填正文到模板...")
    body_replaced_ok = True
    for i in range(1, 10):
        key = f"P{i}"
        placeholder = f"Para{i}"
        success = replace_text_keep_format(doc, placeholder, sections[key])
        if not success:
            body_replaced_ok = False
            print(f"未找到正文占位符 {placeholder}")

    print("\n开始生成关键指标表...")
    metric_table = generate_metric_table(sections["P5"], outline, style_constraint)
    print("关键指标表生成完成。")

    print("\n开始生成销量表...")
    sales_table = generate_sales_table(sections["P7"], outline, style_constraint)
    print("销量表生成完成。")

    table_content = {}
    table_content.update(metric_table)
    table_content.update(sales_table)

    print("\n开始回填表格到模板...")
    table_replaced_ok = True
    for key, value in table_content.items():
        value_str = str(value)
        success = replace_text_in_table(doc, key, value_str)
        if not success:
            table_replaced_ok = False
            print(f"未找到表格占位符 {key}")

    output_file = os.path.join(current_dir, "A1-0060-V2 产品开发建议书.docx")
    doc.save(output_file)

    print("\n" + "=" * 50)
    print(f"文档已保存为：{output_file}")
    print(f"正文替换状态：{'成功' if body_replaced_ok else '部分失败'}")
    print(f"表格替换状态：{'成功' if table_replaced_ok else '部分失败'}")
    print("=" * 50)
