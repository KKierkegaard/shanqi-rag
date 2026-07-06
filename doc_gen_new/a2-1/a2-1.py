# -*- coding: utf-8 -*-
import os
import json
import re
import sys
from datetime import datetime
from docx import Document
from pptx import Presentation
from pptx.util import Pt as pptx_Pt
from pptx.enum.text import PP_ALIGN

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
    """清理普通文本输出，去掉代码块包裹和星号"""
    if not text:
        return ""

    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)

    # 去掉所有星号
    text = text.replace("*", "")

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

        # 读取正文段落
        for paragraph in doc.paragraphs:
            text = paragraph.text.strip()
            if text:
                paragraphs.append(text)

        # 读取表格中的文字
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


def set_text_frame_content(text_frame, new_text, font_name="微软雅黑", font_size=16, line_spacing=1.2):
    """
    清空整个文本框后写入新内容，避免模板示例残留
    """
    text_frame.clear()
    p = text_frame.paragraphs[0]
    run = p.add_run()
    run.text = new_text
    run.font.name = font_name
    run.font.size = pptx_Pt(font_size)
    p.line_spacing = line_spacing


def replace_text_in_slide(presentation, slide_num, old_text, new_text):
    """
    在PPT指定页码的幻灯片中查找包含 old_text 的文本框或表格单元格，
    找到后直接整块替换为 new_text，而不是仅替换 old_text 字符串。
    这样可以避免模板中的“填写指南/示例文字”残留。
    """
    replaced = False

    if slide_num < 1 or slide_num > len(presentation.slides):
        print(f"页码 {slide_num} 无效，总页数为 {len(presentation.slides)}")
        return False

    slide = presentation.slides[slide_num - 1]

    for shape in slide.shapes:
        # 文本框
        if getattr(shape, "has_text_frame", False):
            shape_text = shape.text.strip() if shape.text else ""
            if old_text in shape_text and not replaced:
                print(f"在幻灯片 {slide_num} 中找到要替换的内容: '{old_text}'")
                print(f"原文本: {shape_text}")

                set_text_frame_content(
                    text_frame=shape.text_frame,
                    new_text=new_text,
                    font_name="微软雅黑",
                    font_size=16,
                    line_spacing=1.2
                )
                replaced = True
                break

        # 表格
        elif getattr(shape, "has_table", False):
            table = shape.table
            for row in table.rows:
                for cell in row.cells:
                    cell_text = cell.text.strip() if cell.text else ""
                    if old_text in cell_text and not replaced:
                        print(f"在幻灯片 {slide_num} 的表格中找到要替换的内容: '{old_text}'")
                        print(f"原文本: {cell_text}")

                        set_text_frame_content(
                            text_frame=cell.text_frame,
                            new_text=new_text,
                            font_name="微软雅黑",
                            font_size=11,
                            line_spacing=1.2
                        )
                        replaced = True
                        break
                if replaced:
                    break

    if not replaced:
        print(f"在幻灯片 {slide_num} 中未找到: '{old_text}'")

    return replaced


def generate_outline(product_info, style_constraint):
    """
    先生成全文规划，作为后续逐页生成的统一依据
    """
    prompt = f"""
你是一个资深市场调研报告撰写专家，请基于以下信息生成“市场调研报告写作规划”。

{style_constraint}

要求：
1. 只输出JSON
2. 不要直接输出P1到P11正文
3. 只输出以下字段：
{{
  "topic_summary": "一句话概括本次调研主题和报告方向",
  "research_overview": "调研人员、区域、目的摘要",
  "policy_environment": "政策法规环境摘要",
  "market_volume_trend": "市场容量、趋势、结构摘要",
  "competitive_landscape": "市场主销企业与竞品格局摘要",
  "operation_scenario": "运营场景与市场画像摘要",
  "customer_insight": "经销商、车队、司机等调研结论摘要",
  "customer_focus": "客户核心关注点摘要",
  "benchmark_strategy": "竞品对位与区域打法摘要",
  "product_suggestion": "产品建议、开发方向、核心指标摘要，写成一段话字数少一点",
  "table_plan": "第12页表格建议内容摘要",
  "key_assumptions": "支撑全文逻辑的一组关键假设"
}}

信息池：
{product_info}
"""
    outline = call_model_json(prompt)
    required = [
        "topic_summary",
        "research_overview",
        "policy_environment",
        "market_volume_trend",
        "competitive_landscape",
        "operation_scenario",
        "customer_insight",
        "customer_focus",
        "benchmark_strategy",
        "product_suggestion",
        "table_plan",
        "key_assumptions"
    ]
    validate_keys(outline, required, "outline")
    return outline


def generate_section(section_key, section_title, section_requirement, outline, product_info, previous_sections, style_constraint):
    """
    逐页生成 P1~P11，直接返回纯文本
    """
    previous_text = "\n\n".join([f"{k}：{v}" for k, v in previous_sections.items()])
    outline_text = json.dumps(outline, ensure_ascii=False, indent=2)

    prompt = f"""
你是一个资深市场调研报告撰写人员，正在撰写《市场调研报告》的一个页面正文。

{style_constraint}

【全文总规划】
{outline_text}

【信息池】
{product_info}

【已完成页面】
{previous_text if previous_text else "无"}

【当前页面编号】
{section_key}

【当前页面标题】
{section_title}

【当前页面写作要求】
{section_requirement}

输出要求：
1. 只输出当前页正文，不要输出JSON
2. 不要输出标题，只输出正文内容
3. 不要输出代码块
4. 与全文总规划保持一致
5. 与已完成页面逻辑一致，不能冲突
6. P1~P9建议控制在180~300字
7. P10、P11建议控制在80~180字
8. 语言风格专业、客观、冷静，不要学生腔
9. 严禁出现“综上所述”“总之”“不仅如此”“通过...可以...”等表达
10. 涉及准确数据的部分，优先从信息池提取；信息不足时，可合理推断，但必须与全文逻辑一致
"""
    return call_model_text(prompt).strip()


def generate_table_content(outline, product_info, style_constraint):
    """
    生成第12页表格 t1~t8
    """
    outline_text = json.dumps(outline, ensure_ascii=False, indent=2)

    prompt = f"""
你是一个严谨细致的工程文档撰写助手，请根据以下信息填写第12页表格内容。

{style_constraint}

【全文规划】
{outline_text}

【信息池】
{product_info}

要求：
1. 输出JSON
2. 字段必须为：
{{
  "t1":"建议类别",
  "t2":"相关系统",
  "t3":"客户描述",
  "t4":"对标分析",
  "t5":"建议类别",
  "t6":"相关系统",
  "t7":"客户描述",
  "t8":"对标分析"
}}
3. t1~t4对应第1行，t5~t8对应新增第2行，字段含义一致
4. t1/t5要求生成建议类别，如市场问题、需求管理、产品建议
5. t2/t6要求生成相关系统，如驾驶室造型、动力链、底盘、智能化配置等
6. t3/t7要求生成一段客户原话风格描述，尽量贴近访谈表达
7. t4/t8要求生成对标分析结论，语言简洁，适合直接入表
8. 不要解释，不要输出Markdown，不要输出代码块
"""
    result = call_model_json(prompt)
    required = ["t1", "t2", "t3", "t4", "t5", "t6", "t7", "t8"]
    validate_keys(result, required, "第12页表格")
    return result

def generate_title(topic, outline, style_constraint):
    """
    生成调研报告标题
    """
    outline_text = json.dumps(outline, ensure_ascii=False, indent=2)

    prompt = f"""
你是一个资深市场调研报告撰写人员，请为以下调研报告生成标题。

{style_constraint}

【用户输入主题及生成要求】
{topic}

【全文规划】
{outline_text}

要求：
1. 标题格式为：XXX调研报告
2. XXX部分需要从用户输入主题及生成要求中提炼文档主题，体现调研的核心内容
3. 标题简洁、专业，一般不超过20个字
4. 只输出标题，不要输出其他内容
5. 不要加引号或代码块
"""
    return call_model_text(prompt).strip()

def replace_title_in_slide(presentation, slide_num, old_text, new_text):
    """
    在PPT指定页码的幻灯片中替换标题
    设置字体：微软雅黑 44号 加粗 黑色，居中对齐
    """
    replaced = False

    if slide_num < 1 or slide_num > len(presentation.slides):
        print(f"页码 {slide_num} 无效，总页数为 {len(presentation.slides)}")
        return False

    slide = presentation.slides[slide_num - 1]

    for shape in slide.shapes:
        # 文本框
        if getattr(shape, "has_text_frame", False):
            shape_text = shape.text.strip() if shape.text else ""
            if old_text in shape_text and not replaced:
                print(f"在幻灯片 {slide_num} 中找到标题占位符: '{old_text}'")
                print(f"原文本: {shape_text}")

                # 清空文本框并写入新标题
                shape.text_frame.clear()
                p = shape.text_frame.paragraphs[0]
                p.alignment = PP_ALIGN.CENTER
                run = p.add_run()
                run.text = new_text
                run.font.name = "微软雅黑"
                run.font.size = pptx_Pt(40)
                run.font.bold = True
                #run.font.color.rgb = None  # 黑色是默认颜色

                replaced = True
                break

        # 表格
        elif getattr(shape, "has_table", False):
            table = shape.table
            for row in table.rows:
                for cell in row.cells:
                    cell_text = cell.text.strip() if cell.text else ""
                    if old_text in cell_text and not replaced:
                        print(f"在幻灯片 {slide_num} 的表格中找到标题占位符: '{old_text}'")
                        print(f"原文本: {cell_text}")

                        cell.text_frame.clear()
                        p = cell.text_frame.paragraphs[0]
                        p.alignment = PP_ALIGN.CENTER
                        run = p.add_run()
                        run.text = new_text
                        run.font.name = "微软雅黑"
                        run.font.size = pptx_Pt(44)
                        run.font.bold = True
                        run.font.color.rgb = None

                        replaced = True
                        break
                if replaced:
                    break

    if not replaced:
        print(f"在幻灯片 {slide_num} 中未找到标题占位符: '{old_text}'")

    return replaced

if __name__ == "__main__":
    # 1. 读取本次上传的外部参考资料（未上传则为空）
    source_file = os.path.join(current_dir, "a2源文档.docx")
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
你是资深市场研究与产品策划专家，请先对以下源文档做概括摘要。

要求：
1. 只输出纯文本摘要
2. 摘要应简短、客观、适合作为上下文前置摘要
3. 只保留与市场调研、目标用户、竞品、场景、需求相关的信息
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
        "P1": "调研人员、调研地方、调研目的。",
        "P2": "细分市场概述——政策法规环境，如地方政策法规变化、区域市场导向。",
        "P3": "细分市场概述——市场容量及趋势，说清楚市场总体销量、近期变化及细分市场能源形势、结构、马力等情况。",
        "P4": "细分市场概述——竞争格局，说清楚该市场主销企业及产品信息，如车型、动力等。",
        "P5": "市场及客户需求——运营场景，说清楚货物、载重、路线、工况、运价、管控、基础设施等。",
        "P6": "市场及客户需求——经销商/车队/用户调研情况，说清楚客户类型、运营模式、挣钱方式、核心诉求、关注点、产品价值认知、特殊需求等。",
        "P7": "市场及客户需求——客户关注点，输出结论，如关注点排序、核心需求、特殊需求。",
        "P8": "竞品对标分析——产品对位及打法，如以产品平台对位为基准，明确区域具体打法。",
        "P9": "竞品对标分析——竞品对标及竞争力评估，如竞品车型配置、性能、价格、金融、服务等信息，并进行评估。可以写成配置对标：xxx的形式，但不要单独写小标题。",
        "P10": "产品建议，如初步明确项目方向、开发目标及核心指标，写成一段话字数少一点。",
        "P11": "产品建议，如建议开发XXX，字数少一点。"
    }

    section_titles = {
        "P1": "调研概况",
        "P2": "政策法规环境",
        "P3": "市场容量及趋势",
        "P4": "竞争格局",
        "P5": "运营场景",
        "P6": "调研情况",
        "P7": "客户关注点",
        "P8": "产品对位及打法",
        "P9": "竞品对标及竞争力评估",
        "P10": "产品建议",
        "P11": "建议开发方向"
    }

    style_constraint = """
写作风格要求：
1. 严禁使用“综上所述”、“总之”、“不仅如此”等连接词。
2. 模仿资深市场研究与产品规划人员口吻，专业、客观、冷静。
3. 重点描述事实、差异、数据、判断，不要空泛叙述。
4. 每一页直接进入主题，不要开场白。
5. 保证P1到P11前后逻辑一致，如运营工况支撑客户关注点，客户关注点支撑竞品评估和产品建议。
6. 去AI化，删除“通过...可以...”“显著提升”“非常明显”等空泛表达。
7. 数字化，将模糊描述尽量改为更具体的比例、区间、结构占比或趋势判断。
8. PPT页面文字可适度简洁，不必像Word那样长。
9. 涉及准确数据生成时，优先检索【外部参考资料】；若外部参考资料已有对应数据则直接采用，若没有则结合用户输入主题及生成要求、源文档概括摘要和源文档原文合理推断，但不能与全文冲突。
"""

    print("\n开始生成全文规划 outline...")
    outline = generate_outline(product_info, style_constraint)
    print("outline 生成完成。")

    print("\n开始生成报告标题...")
    report_title = generate_title(topic, outline, style_constraint)
    print(f"报告标题生成完成：{report_title}")

    print("\n开始逐页生成 P1~P11...")
    sections = {}
    for i in range(1, 12):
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

    # 5. 打开PPT模板
    ppt_path = os.path.join(current_dir, "A2-0090-V2 市场调研报告模版.pptx")
    if not os.path.exists(ppt_path):
        raise FileNotFoundError(f"文件不存在: {ppt_path}")

    print(f"\n正在打开PPT文件: {ppt_path}")
    prs = Presentation(ppt_path)
    print(f"PPT总页数: {len(prs.slides)}")

    print("\n开始替换第一页标题...")
    title_replaced = replace_title_in_slide(prs, 1, "T", report_title)
    if not title_replaced:
        print("未找到第一页标题占位符 T")

    # 第一页D：当前日期（XXXX年X月），微软雅黑居中24号加粗
    date_text = f"{datetime.now().year}年{datetime.now().month}月"
    date_replaced = replace_title_in_slide(prs, 1, "D", date_text)
    if date_replaced:
        # 重新按要求设置D格式：微软雅黑24号加粗居中
        slide = prs.slides[0]
        for shape in slide.shapes:
            if getattr(shape, "has_text_frame", False):
                txt = shape.text.strip() if shape.text else ""
                if txt == date_text:
                    p = shape.text_frame.paragraphs[0]
                    p.alignment = PP_ALIGN.CENTER
                    if p.runs:
                        run = p.runs[0]
                        run.font.name = "微软雅黑"
                        run.font.size = pptx_Pt(24)
                        run.font.bold = True
                    break
            elif getattr(shape, "has_table", False):
                for row in shape.table.rows:
                    for cell in row.cells:
                        txt = cell.text.strip() if cell.text else ""
                        if txt == date_text:
                            p = cell.text_frame.paragraphs[0]
                            p.alignment = PP_ALIGN.CENTER
                            if p.runs:
                                run = p.runs[0]
                                run.font.name = "微软雅黑"
                                run.font.size = pptx_Pt(24)
                                run.font.bold = True
                            break
    else:
        print("未找到第一页日期占位符 D")

    # 6. 回填 P1~P11（默认第3页到第13页）
    print("\n开始回填正文到PPT模板...")
    body_replaced_ok = True
    for i in range(1, 12):
        key = f"P{i}"
        success = replace_text_in_slide(prs, i + 2, key, sections[key])
        if not success:
            body_replaced_ok = False
            print(f"未找到正文占位符 {key}")

    # 7. 生成第12页表格内容
    print("\n开始生成第12页表格内容...")
    table_content = generate_table_content(outline, product_info, style_constraint)
    print("第12页表格内容生成完成。")

    # 8. 回填第12页表格
    # 注意：如果你的模板中表格页实际不是第12页，请修改这里
    table_slide_num = 12

    print(f"\n开始回填第{table_slide_num}页表格...")
    table_replaced_ok = True
    for key, value in table_content.items():
        value_str = str(value)
        success = replace_text_in_slide(prs, table_slide_num, key, value_str)
        if not success:
            table_replaced_ok = False
            print(f"未找到表格占位符 {key}")

    # 9. 保存输出
    output_path = os.path.join(current_dir, "A2-0090-V2 市场调研报告.pptx")
    prs.save(output_path)

    print("\n" + "=" * 50)
    print(f"PPT已保存为：{output_path}")
    print(f"正文替换状态：{'成功' if body_replaced_ok else '部分失败'}")
    print(f"表格替换状态：{'成功' if table_replaced_ok else '部分失败'}")
    print("=" * 50)
