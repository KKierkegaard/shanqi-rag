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

    text = text.replace("*", "")
    return text.strip()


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
            print(f"\n第 {attempt + 1} 次解析JSON失败: {e}")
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
            print(f"\n第 {attempt + 1} 次调用模型失败: {e}")
            print(resp)

    raise ValueError(f"模型返回空内容或调用失败，最后一次错误: {last_error}")


def validate_keys(data, required_keys, name="JSON结果"):
    """校验JSON里是否包含指定字段"""
    missing = [k for k in required_keys if k not in data]
    if missing:
        raise ValueError(f"{name}缺少字段: {missing}")


def set_text_frame_content(text_frame, new_text, font_name="微软雅黑", font_size=14, line_spacing=1.3, bold=False, align_center=False):
    """清空整个文本框后写入新内容，避免模板示例残留"""
    text_frame.clear()
    p = text_frame.paragraphs[0]
    if align_center:
        p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = new_text
    run.font.name = font_name
    run.font.size = pptx_Pt(font_size)
    run.font.bold = bold
    p.line_spacing = line_spacing


def set_table_cell_content(text_frame, new_text, font_name="微软雅黑", font_size=14, line_spacing=1.2, bold=False, align_center=False):
    """清空表格单元格后写入新内容"""
    text_frame.clear()
    p = text_frame.paragraphs[0]
    if align_center:
        p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = new_text
    run.font.name = font_name
    run.font.size = pptx_Pt(font_size)
    run.font.bold = bold
    p.line_spacing = line_spacing


def replace_text_in_slide(presentation, slide_num, old_text, new_text, font_name="微软雅黑", font_size=14, line_spacing=1.3, bold=False, align_center=False):
    """在PPT指定页码中查找包含 old_text 的文本框或表格单元格，找到后整块替换"""
    replaced = False

    if slide_num < 1 or slide_num > len(presentation.slides):
        print(f"页码 {slide_num} 无效，总页数为 {len(presentation.slides)}")
        return False

    slide = presentation.slides[slide_num - 1]

    for shape in slide.shapes:
        if getattr(shape, "has_text_frame", False):
            shape_text = shape.text.strip() if shape.text else ""
            if old_text in shape_text and not replaced:
                print(f"在幻灯片 {slide_num} 中找到要替换的内容: '{old_text}'")
                print(f"原文本: {shape_text[:120]}")
                set_text_frame_content(
                    text_frame=shape.text_frame,
                    new_text=new_text,
                    font_name=font_name,
                    font_size=font_size,
                    line_spacing=line_spacing,
                    bold=bold,
                    align_center=align_center
                )
                replaced = True
                break
        elif getattr(shape, "has_table", False):
            table = shape.table
            for row in table.rows:
                for cell in row.cells:
                    cell_text = cell.text.strip() if cell.text else ""
                    if old_text in cell_text and not replaced:
                        print(f"在幻灯片 {slide_num} 的表格中找到要替换的内容: '{old_text}'")
                        print(f"原文本: {cell_text}")
                        set_table_cell_content(
                            text_frame=cell.text_frame,
                            new_text=new_text,
                            font_name=font_name,
                            font_size=font_size,
                            line_spacing=1.2,
                            bold=bold,
                            align_center=align_center
                        )
                        replaced = True
                        break
                if replaced:
                    break

    if not replaced:
        print(f"在幻灯片 {slide_num} 中未找到: '{old_text}'")

    return replaced


def generate_outline(product_info, style_constraint):
    """先生成全文规划，作为后续逐页生成的统一依据"""
    prompt = f"""
你是一个资深整车技术路线与初步方案文档撰写专家，请基于以下信息生成“整车技术路线和初步方案”写作规划。

{style_constraint}

要求：
1. 只输出JSON
2. 不要直接输出p1到p23正文
3. 只输出以下字段：
{{
  "topic_summary": "一句话概括项目主题和整车开发方向",
  "market_analysis": "细分市场增量、品牌结构、驱动形式、货箱类型等摘要",
  "policy_analysis": "节能、环保、安全、智能化等政策法规摘要",
  "competitor_trend": "竞品新车型、新配置、产品亮点与开发方向摘要",
  "customer_demand": "客户关注点变化、个性化需求、群体变化摘要",
  "current_product_gap": "现有平台竞争力、优势、差距与改进方向摘要",
  "project_goal": "平台定位、产品目标、产品亮点、核心技术布局摘要",
  "development_plan": "开发计划与关键门径里程碑摘要",
  "platform_plan": "细分市场覆盖、基型车规划、首批开发车型摘要",
  "vehicle_target": "首批开发车型整车配置、性能指标、总体布置摘要",
  "system_route": "动力、底盘、车身、电器、智能网联系统技术路线摘要",
  "table_plan": "第21页表格建议内容摘要",
  "key_assumptions": "支撑全文逻辑的一组关键假设"
}}

【摘要要求】
请先基于用户输入主题及生成要求、源文档和可选外部参考资料做概括摘要，再据此生成下述规划。

【信息池】
{product_info}
"""
    outline = call_model_json(prompt)
    required = [
        "topic_summary",
        "market_analysis",
        "policy_analysis",
        "competitor_trend",
        "customer_demand",
        "current_product_gap",
        "project_goal",
        "development_plan",
        "platform_plan",
        "vehicle_target",
        "system_route",
        "table_plan",
        "key_assumptions"
    ]
    validate_keys(outline, required, "outline")
    return outline


def generate_section(section_key, section_title, section_requirement, outline, product_info, previous_sections, style_constraint):
    """逐页生成 p1~p23，直接返回纯文本"""
    previous_text = "\n\n".join([f"{k}：{v}" for k, v in previous_sections.items()])
    outline_text = json.dumps(outline, ensure_ascii=False, indent=2)

    prompt = f"""
你是一个资深整车项目策划与技术路线文档撰写人员，正在撰写《整车技术路线和初步方案》的一个页面正文。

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
2. 不要输出标题，只输出正文内容。正文适当分段，不要分太多段。如果要分段，尽量写成xx:xx的形式。标题和段落之间不要空行。
3. 不要输出代码块
4. 与全文总规划保持一致
5. 与已完成页面逻辑一致，不能冲突
6. 除特别说明页外，尽量写充实，控制在适合PPT页面展示的技术文档风格
7. P16按要求写少一点，一句话结束
8. 使用工程文档语言，短句为主，多用专业术语，如TCO、NVH、CAN总线、动力链匹配、热管理、模块化、通用化等
9. 严禁出现“综上所述”“综上”“不仅如此”“可以说”等表达
10. 涉及准确数据的部分，优先从信息池提取；信息不足时，可合理推断，但必须与全文逻辑一致
"""
    return call_model_text(prompt).strip()


def generate_table_content(outline, product_info, style_constraint):
    """生成第21页表格 t1~t3"""
    outline_text = json.dumps(outline, ensure_ascii=False, indent=2)

    prompt = f"""
你是一个严谨细致的工程文档撰写助手，请根据以下信息填写第21页表格内容。

{style_constraint}

【全文规划】
{outline_text}

【信息池】
{product_info}

要求：
1. 输出JSON
2. 字段必须为：
{{
  "t1":"基础配置",
  "t2":"选配版本",
  "t3":"选配"
}}
3. t1要求生成基础配置，如 X6000S加长高顶驾驶室不带顶侧导流罩
4. t2要求生成选配版本，如 菁英版
5. t3要求生成选配，如 北方包
6. 不要解释，不要输出Markdown，不要输出代码块
"""
    result = call_model_json(prompt)
    required = ["t1", "t2", "t3"]
    validate_keys(result, required, "第21页表格")
    return result


def main():
    print("启动 a2-2 生成脚本...")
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
你是资深整车产品策划与技术路线文档撰写专家，请先对以下源文档做概括摘要。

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

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()

    section_requirements = {
        "p1": "第三页，项目背景及输入——细分市场，要求分析平台或开发车型对应细分市场增量情况（本年度销量、本年度与上年度销量增长率）；分析平台或开发车型对应细分市场不同品牌销量及陕汽占有率，明确该车型驱动形式、对应货箱等占比情况。",
        "p2": "第四页，项目背景及输入——政策法规，分析平台产品或车型推出时间段所涉及的政策法规要求；分析国内外法规在节能、环保、安全、智能等方面新法规及趋势；分析商用车双积分、充换电、燃料电池示范群、四阶段油耗等政策法规。",
        "p3": "第五页，项目背景及输入——竞品动态，梳理平台或开发车型对应竞品新车型主要配置和亮点。",
        "p4": "第六页，项目背景及输入——竞品动态，分析主要竞品新车型、新配置、产品优势等，明确竞品产品开发方向及性能提升点。",
        "p5": "第七页，项目背景及输入——客户需求，分析平台或开发车型对应细分市场客户关注点变化趋势、客户群体变化或个性化需求。",
        "p6": "第八页，项目背景及输入——现有产品竞争力及改进方向，梳理现有平台车型竞争力（优势及差距），明确需改进提升方向。",
        "p7": "第九页，项目背景及输入——小结，从市场需求、政策法规及趋势研究、竞争格局、客户需求、现有平台提升等方面总结平台或车型开发的必要性，明确开发建议。",
        "p8": "第十一页，项目目标——平台定位，写平台产品定位（端次），竞争的竞品。",
        "p9": "第十二页，项目目标——产品目标，提出开发的平台或车型产品的目标（具备的产品特征），例如低油耗、高舒适性、高智能化、新颖外观等。",
        "p10": "第十三页，项目目标——产品亮点，基于产品总体目标量化产品亮点（油耗、舒适性、智能化、模块化等方面需有明确的指标及与竞品对比的水平）、可量化评价。",
        "p11": "第十四页，项目目标——核心技术布局，提出产品达成产品目标所要研究的核心技术、专利布局等。",
        "p12": "第十五页，项目目标——开发计划，梳理并明确关键门径里程碑节点和计划。",
        "p13": "第十七页，平台产品规划——细分市场，写目标市场分析、开发平台或车型所要覆盖的主流细分市场。",
        "p14": "第十八页，平台产品规划——基型车，根据细分市场、动力路线、驱动形式、车辆版本等维度描述新开发平台基型车规划。",
        "p15": "第二十页，首批开发车型，明确新开发平台首批开发车型（车辆类型、细分市场、驱动形式、版本、燃料类型、技术路线等）。",
        "p16": "第二十一页，首批开发车型——整车配置，明确首批开发车型配置。写少一点，一句话结束。",
        "p17": "第二十二页，首批开发车型——性能指标，围绕首批开发车型对应的细分市场、客户关注点，明确首批开发车型的关键性能指标。",
        "p18": "第二十三页，首批开发车型——总体布置，写首批开发车型总体布置方案和模块化、通用化分析说明。",
        "p19": "第二十五页，系统技术路线和初步方案——动力系统，写平台车型动力系统愿景、总体方案、动力总成、冷却、进排气等技术路线和初步方案，包含初步的性能满足分析和核心技术清单。",
        "p20": "第二十六页，系统技术路线和初步方案——底盘系统，写平台车型底盘系统愿景、总体方案，转向、制动、桥、悬架等关键系统技术路线和初步方案，包含初步的性能满足分析和核心技术清单。",
        "p21": "第二十七页，系统技术路线和初步方案——车身系统，写平台车型车身系统愿景、总体方案，白车身、内外饰、造型等技术路线和初步方案，包含初步的性能满足分析和核心技术清单。",
        "p22": "第二十八页，系统技术路线和初步方案——电器系统，写平台车型电器系统愿景、总体方案，电器架构、人机交互等技术路线和初步方案，包含初步的性能满足分析和核心技术清单。",
        "p23": "第二十九页，系统技术路线和初步方案——智能网联，写平台车型智能网联愿景、总体方案，网联平台、自动驾驶等技术路线和初步方案，包含初步的性能满足分析和核心技术清单。"
    }

    section_titles = {
        "p1": "细分市场",
        "p2": "政策法规",
        "p3": "竞品动态",
        "p4": "竞品动态深化分析",
        "p5": "客户需求",
        "p6": "现有产品竞争力及改进方向",
        "p7": "小结",
        "p8": "平台定位",
        "p9": "产品目标",
        "p10": "产品亮点",
        "p11": "核心技术布局",
        "p12": "开发计划",
        "p13": "细分市场规划",
        "p14": "基型车规划",
        "p15": "首批开发车型",
        "p16": "整车配置",
        "p17": "性能指标",
        "p18": "总体布置",
        "p19": "动力系统技术路线",
        "p20": "底盘系统技术路线",
        "p21": "车身系统技术路线",
        "p22": "电器系统技术路线",
        "p23": "智能网联技术路线"
    }

    style_constraint = """
写作风格要求：
1. 严禁使用“综上所述”、“综上”、“不仅如此”、“可以说”等连接词。
2. 模仿资深整车产品策划和工程技术文档口吻，专业、客观、冷静。
3. 重点描述市场结构、法规约束、竞品技术、产品目标、技术路线、性能满足分析，不要空泛叙述。
4. 每一页直接进入主题，不要开场白。
5. 确保p1到p23逻辑一致，例如p19动力描述必须与p15首批车型匹配，p20底盘路线必须支撑目标工况，p23智能网联必须与平台定位一致。
6. 去AI化，删除“通过...可以...”“显著提升”“非常明显”等空泛表达。
7. 尽量数字化，把模糊描述改为更具体的比例、区间、参数或结构判断。
8. 语言风格偏工程技术文档，多用短句，多用专业术语。
9. 涉及准确数据时优先使用源文档内容、外部参考资料和源文档摘要，缺失时允许合理推断，但不能与全文冲突。
"""

    print("\n开始生成全文规划 outline...")
    outline = generate_outline(product_info, style_constraint)
    print("outline 生成完成。")

    print("\n开始逐页生成 p1~p23...")
    sections = {}
    for i in range(1, 24):
        key = f"p{i}"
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

    ppt_path = os.path.join(current_dir, "A2-0180-V2 整车技术路线和初步方案模版.pptx")
    if not os.path.exists(ppt_path):
        raise FileNotFoundError(f"文件不存在: {ppt_path}")

    print(f"\n正在打开PPT文件: {ppt_path}")
    prs = Presentation(ppt_path)
    print(f"PPT总页数: {len(prs.slides)}")

    slide_mapping = {
        "p1": 3,
        "p2": 4,
        "p3": 5,
        "p4": 6,
        "p5": 7,
        "p6": 8,
        "p7": 9,
        "p8": 11,
        "p9": 12,
        "p10": 13,
        "p11": 14,
        "p12": 15,
        "p13": 17,
        "p14": 18,
        "p15": 20,
        "p16": 21,
        "p17": 22,
        "p18": 23,
        "p19": 25,
        "p20": 26,
        "p21": 27,
        "p22": 28,
        "p23": 29
    }

    print("\n开始回填 p1~p23 正文到PPT模板...")
    body_replaced_ok = True
    replaced_count = 0

    for i in range(1, 24):
        if i == 16:
            continue
        key = f"p{i}"
        slide_num = slide_mapping[key]
        success = replace_text_in_slide(prs, slide_num, key, sections[key])
        if success:
            replaced_count += 1
        else:
            body_replaced_ok = False
            print(f"未找到正文占位符 {key}（第{slide_num}页）")

    print("\n开始生成第21页表格内容...")
    table_content = generate_table_content(outline, product_info, style_constraint)
    print("第21页表格内容生成完成。")

    table_slide_num = 21
    print(f"\n开始回填第{table_slide_num}页表格...")
    table_replaced_ok = True
    for key, value in table_content.items():
        value_str = str(value)
        success = replace_text_in_slide(prs, table_slide_num, key, value_str)
        if not success:
            table_replaced_ok = False
            print(f"未找到表格占位符 {key}")

    output_path = os.path.join(current_dir, "A2-0180-V2 整车技术路线和初步方案.pptx")
    prs.save(output_path)

    print("\n" + "=" * 60)
    print("处理完成")
    print("=" * 60)
    print(f"PPT已保存为：{output_path}")
    print(f"正文替换状态：{'成功' if body_replaced_ok else '部分失败'}")
    print(f"表格替换状态：{'成功' if table_replaced_ok else '部分失败'}")
    print(f"正文替换成功数量：{replaced_count}/23")

    print("\n生成内容预览：")
    for i in [1, 2, 3, 23]:
        key = f"p{i}"
        if key in sections:
            preview = sections[key][:120]
            print(f"{key}: {preview}")


if __name__ == "__main__":
    main()
