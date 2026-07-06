# -*- coding: utf-8 -*-
import os
import json
import re
from openai import OpenAI
from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
import sys# 获取当前文件所在目录的父目录（即doc_gen目录）
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)

# 将父目录添加到Python路径
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)
from tools.model_call import ask_model
from tools.reference_loader import build_reference_context, read_uploaded_references

# --- 基础清理与读取函数（保留自源代码） ---

def clean_json_string(json_str):
    """清理JSON字符串，移除可能的额外字符"""
    json_str = json_str.strip()
    if json_str.startswith('```json'):
        json_str = re.sub(r'^```json\s*|\s*```$', '', json_str, flags=re.DOTALL)
    elif json_str.startswith('```'):
        json_str = re.sub(r'^```\s*|\s*```$', '', json_str, flags=re.DOTALL)
    return json_str.strip()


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


def clean_plain_text(text):
    """清理普通文本输出，去掉代码块包裹"""
    if not text:
        return ""

    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```[a-zA-Z0-9_]*\s*", "", t)
        t = re.sub(r"\s*```$", "", t)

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


def read_docx_text(file_path):
    """读取Word文档中的正文与表格文本"""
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
    source_text = read_docx_text(file_path)
    prompt = f"""
你是资深重卡制造工艺工程师，请先对以下源文档做概括摘要。

要求：
1. 只输出纯文本摘要
2. 摘要应简短、客观、适合作为上下文前置摘要
3. 只保留与项目来源、工艺类型、变化点、试制方案相关的信息
4. 不要输出代码块、不要加引号

【用户输入主题及生成要求】
{topic}

【源文档信息】
{source_text}
"""
    return call_model_text(prompt)


def set_cell_font(paragraph, font_name='宋体', font_size=12, is_bold=False):
    """通用格式设置函数"""
    for run in paragraph.runs:
        run.font.name = font_name
        run._element.rPr.rFonts.set(qn('w:eastAsia'), font_name)
        run.font.size = Pt(font_size)
        run.font.bold = is_bold
    paragraph.paragraph_format.line_spacing = 1.5
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY


def replace_text_keep_format(doc, old_text, new_text):
    replaced = False
    for paragraph in doc.paragraphs:
        if old_text in paragraph.text and not replaced:
            print(f"匹配到占位符: {old_text}")
            paragraph.text = paragraph.text.replace(old_text, new_text)
            set_cell_font(paragraph, font_name='宋体', font_size=14) # 宋体四
            replaced = True
    return replaced


def replace_first_t_title(doc, new_title):
    """替换文档中第一个T占位符，黑体一号居中"""
    replaced = False

    for paragraph in doc.paragraphs:
        if "T" in paragraph.text and not replaced:
            print("匹配到标题占位符: T")
            paragraph.text = paragraph.text.replace("T", new_title, 1)
            replaced = True

            for run in paragraph.runs:
                run.font.name = "黑体"
                run._element.rPr.rFonts.set(qn('w:eastAsia'), "黑体")
                run.font.size = Pt(26)  # 一号约26磅
                run.font.bold = False

            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            break

    return replaced


def generate_doc_title(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    """生成标题，用户输入主题及生成要求优先"""
    requirement = "根据输入主题及生成要求和信息池生成一个文档标题，格式类似：新能源2.0 H平台 6×4 钢厂倒短换电牵引车，只输出标题。"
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
    prompt = (
        "你是工艺同步分析报告撰写助手。"
        f"要求：{requirement}"
        f"用户输入主题及生成要求（优先）：{topic}。"
        f"信息池：{product_info}。"
        "输出要求：只输出纯文本标题，不要引号，不要代码块，不要解释。"
    )
    title = call_model_text(prompt)
    if not title:
        title = topic
    return title

# --- 主程序 ---

def main():
    print("启动 E2 生成脚本...")
    source_path = os.path.join(current_dir, "e2源文档.docx")
    source_text = read_docx_text(source_path)
    if not source_text:
        return

    topic = input("请输入文档主题及生成要求: ").strip()
    if not topic:
        raise ValueError("主题及生成要求不能为空。")

    source_summary = read_docx_summary(source_path, topic)
    reference_text, reference_instruction = read_uploaded_references()
    knowledge_text_1 = reference_text
    knowledge_text_2 = ""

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

    print("正在生成E2工艺分析内容...")
    requirement = """
    P1任务来源：模仿格式“本任务来源于[项目名]任务，任务编号[编号]”。
    P2工艺类型及生产地点：根据信息池判断生产地点（如北郊、新基地）。包含冲压、装焊、涂装、总装等工艺。
    P3变化点说明：说明在XXX车型基础上变化，包含项目负责人、车型编号、主要变化点列表（变化点1、2...）。
    P4变化点工艺方案：从你给出的四种情况中选择或组合（工装增加、吊装方案、方案验证、无变化）。
    以下是一些例子：
P1是任务来源， 例如：本任务来源于 S ZQ 任务，任务编号 SZQ-2022-0105 ，其基本信息参见对应项目。 
P2是工艺类型以及生产地点，例如：
工艺同步分析过程中涉及到的工艺类型以及生产地点如下，本任务所涉及产品工艺类型见表1所选：
1）白车身冲压，在北郊园区车身厂冲压车间生产；
2）白车身装焊，在北郊园区车身厂装焊车间生产；
3）白车身涂装，在北郊园区车身厂涂装车间生产；
4）车架加工，在新基地车架厂生产；
5）车架涂装，在新基地车架厂生产；
6）驾驶室装配，在北郊园区总装配厂内饰线生产；
7）燃油燃气车底盘装配，在北郊园区总装配厂总装配线生产；
8）新能源车型底盘装配，在北郊园区越野车厂总装配线生产。
9）试制车型在试制厂生产，其中所涉及到的各工艺类型均按照上述产线考虑，在批产过程中涉及到的产线调整（如由北郊产线调整至新基地），请承制单位按照对应产线进行匹配。
该车型需要委外生产，主要信息为：（需要委外生产的请填写） 
P3是变化点说明，要求为：该车型在XXX基础上进行变化，项目负责人为：XXX，车型编号为：DHXXXXX，主要变化点（变化点依据《设计任务联系单》，如图 1）如下：
变化点1：详细变化内容；
变化点2：详细变化内容。
P4是变化点工艺方案，如：
情况一：该系统工艺方案与现有车型一致，需要增加工装以保证生产，工装的费用为XXX元，试制过程采用XX方案/制作工装等。
情况二：该系统与现有车型保持一致，【在试制过程中使用天车加吊装吊具进行吊装】。
情况三：该系统经过分析，现有的工艺方案不满足，采用方案为xxxx，在试制过程中需进行该方案的验证，待验证完成后确定。
情况四：该系统工艺方案与现有车型一致，无变化。 
涉及准确数据的部分，优先从信息池中提取，不要编造数据。如果信息池中没有明确数据，可以基于用户输入主题及生成要求、源文档和模板要求进行保守推断。
    """

    style_constraint = """
    写作风格：资深重卡制造工艺工程师口吻，专业、严谨。直接输出内容，严禁废话。
    """

    prompt = f"你是一个重卡工艺专家。基于以下信息池完成工艺同步分析报告。{style_constraint} 要求：{requirement} 信息池：{product_info}。以JSON格式输出，参数是P1到P4。"

    content_json = call_model_json(prompt)
    print("生成内容成功：", list(content_json.keys()))

    template_path = os.path.join(current_dir, "E2-1220-CPR3.1.21-V2 工艺同步开发工艺方案报告模版.docx")
    if not os.path.exists(template_path):
        print(f"错误：找不到模板 {template_path}")
        return

    doc = Document(template_path)

    doc_title = generate_doc_title(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    if replace_first_t_title(doc, doc_title):
        print(f"✅ 标题已替换: {doc_title}")
    else:
        print("⚠️ 未找到标题占位符 T")

    print("开始替换文档占位符...")
    for i in range(1, 5):
        key = f"P{i}"
        if key in content_json:
            success = replace_text_keep_format(doc, key, content_json[key])
            if not success:
                print(f"⚠️ 警告：文档中未找到 {key}")
        else:
            print(f"❌ 错误：AI未生成 {key} 的内容")

    output_path = os.path.join(current_dir, "E2-1220-CPR3.1.21-V2 工艺同步开发工艺方案报告.docx")
    doc.save(output_path)
    print(f"✅ 处理完成！已保存至: {output_path}")

if __name__ == "__main__":
    main()
