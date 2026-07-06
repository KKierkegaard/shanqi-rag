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
    text = text.replace("#", "")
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


def set_paragraph_style(paragraph, font_name="宋体", font_size=12, line_spacing=1.5):
    """设置段落文字格式"""
    for run in paragraph.runs:
        run.font.name = font_name
        if run._element.rPr is not None:
            run._element.rPr.rFonts.set(qn("w:eastAsia"), font_name)
        run.font.size = Pt(font_size)

    paragraph.paragraph_format.line_spacing = line_spacing
    paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY


def replace_text_keep_format(doc, old_text, new_text):
    """将文档中第一个匹配的指定内容替换为新内容，新内容格式设置为宋体小四"""
    replaced = False

    for paragraph in doc.paragraphs:
        if old_text in paragraph.text and not replaced:
            print(f"找到要替换的内容: '{old_text}'")
            print(f"所在段落原文: {paragraph.text}")

            paragraph.text = paragraph.text.replace(old_text, new_text)
            replaced = True

            set_paragraph_style(paragraph, font_name="宋体", font_size=12, line_spacing=1.5)
            break

    return replaced


def replace_text_in_table(doc, old_text, new_text):
    """将文档中第一个匹配的指定内容替换为新内容，仅在表格中查找，替换后设置为宋体五号"""
    replaced = False

    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    if old_text in paragraph.text and not replaced:
                        print(f"在表格中找到要替换的内容: '{old_text}'")

                        paragraph.text = paragraph.text.replace(old_text, new_text)
                        replaced = True

                        set_paragraph_style(paragraph, font_name="宋体", font_size=10.5, line_spacing=1.2)
                        break
                if replaced:
                    break
            if replaced:
                break
        if replaced:
            break

    return replaced


def generate_outline(product_info, style_constraint):
    """先生成全文规划，作为后续逐段生成的统一依据"""
    prompt = f"""
你是一个资深整车项目策划书撰写专家，请基于以下信息生成“项目策划书写作规划”。

{style_constraint}

要求：
1. 只输出JSON
2. 不要直接输出P1到P22正文
3. 只输出以下字段：
{{
  "topic_summary": "一句话概括项目主题和开发方向",
  "project_background": "项目背景、客户需求、商业模式、竞争环境摘要",
  "project_necessity": "项目必要性、市场需求、客户价值、战略支撑摘要",
  "customer_lifecycle_need": "全生命周期客户需求摘要",
  "schedule_plan": "项目周期摘要",
  "vehicle_boundary": "整车尺寸、质量、布置边界摘要",
  "reliability_target": "可靠性、可维护性、耐久性、法规强制项摘要",
  "safety_target": "电器安全、碰撞安全、制动、稳定性、视野等摘要",
  "comfort_target": "舒适性、人机、空气环境、噪音等摘要",
  "environment_target": "环保、排放、车外噪音摘要",
  "power_economy_target": "动力性、经济性、操作性摘要",
  "adaptation_target": "机动性、上装适配性、载货量、补能等摘要",
  "quality_cost_target": "产品质感、客户价值、成本目标摘要",
  "intelligent_target": "自动驾驶、网联、电器功能摘要",
  "technical_scheme": "各系统执行方案摘要",
  "innovation_analysis": "技术先进性与创新点摘要",
  "tech_route": "技术路线及大总成、电器架构变化摘要",
  "support_need": "销售、采购等单位支持需求摘要",
  "risk_plan": "技术开发风险与预防措施摘要",
  "interface_requirement": "上装/挂车接口要求摘要",
  "patent_paper_target": "论文、专利等成果目标摘要",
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
        "project_background",
        "project_necessity",
        "customer_lifecycle_need",
        "schedule_plan",
        "vehicle_boundary",
        "reliability_target",
        "safety_target",
        "comfort_target",
        "environment_target",
        "power_economy_target",
        "adaptation_target",
        "quality_cost_target",
        "intelligent_target",
        "technical_scheme",
        "innovation_analysis",
        "tech_route",
        "support_need",
        "risk_plan",
        "interface_requirement",
        "patent_paper_target",
        "key_assumptions"
    ]
    validate_keys(outline, required, "outline")
    return outline


def generate_section(section_key, section_title, section_requirement, outline, product_info, previous_sections, style_constraint):
    """逐段生成 P1~P22，直接返回纯文本"""
    previous_text = "\n\n".join([f"{k}：{v}" for k, v in previous_sections.items()])
    outline_text = json.dumps(outline, ensure_ascii=False, indent=2)

    prompt = f"""
你是一个资深整车项目策划书撰写人员，正在撰写《项目策划书》的一个章节。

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
6. 语言风格专业、严谨、工程化，像技术总监写的策划书
7. 尽量多写，突出客户需求、技术边界、指标参数、风险控制、方案逻辑
8. 严禁出现“综上所述”“总而言之”“不难看出”“通过...可以实现...”等表达
9. 涉及准确数据时优先基于用户输入主题及生成要求、源文档摘要、源文档原文和外部参考资料推导；若无明确数据，可做工程化合理推断，但必须与全文逻辑一致
10. 尽量不要写小标题后换行开启下一段，可以写“标题：正文内容”这种格式
"""
    return call_model_text(prompt).strip()


def generate_risk_table(p20_text, outline, style_constraint):
    """根据P20生成风险表格 T1~T6"""
    outline_text = json.dumps(outline, ensure_ascii=False, indent=2)

    prompt = f"""
你是一个严谨的技术文档撰写助手，请根据以下内容提取2个风险点，并填写风险表格。

{style_constraint}

【全文规划】
{outline_text}

【P20风险描述】
{p20_text}

要求：
1. 输出JSON
2. 字段必须为：
{{
  "T1":"风险条目1",
  "T2":"潜在影响1",
  "T3":"对应措施1",
  "T4":"风险条目2",
  "T5":"潜在影响2",
  "T6":"对应措施2"
}}
3. 风险表述要专业、工程化
4. 潜在影响要具体，不能空泛
5. 对应措施要可执行，体现预防思路
6. 不要解释，不要输出Markdown
"""
    result = call_model_json(prompt)
    required = ["T1", "T2", "T3", "T4", "T5", "T6"]
    validate_keys(result, required, "风险表格")
    return result


def generate_title(topic, outline, style_constraint):
    """生成项目策划书标题"""
    outline_text = json.dumps(outline, ensure_ascii=False, indent=2)

    prompt = f"""
你是一个资深整车项目策划书撰写人员，请为以下项目策划书生成标题。

{style_constraint}

【用户输入主题及生成要求】
{topic}

【全文规划】
{outline_text}

要求：
1. 标题格式为：XXX项目策划书
2. XXX部分需要从用户输入主题及生成要求中提炼文档主题，体现项目的核心内容
3. 标题简洁、专业，一般不超过20个字
4. 只输出标题，不要输出其他内容
5. 不要加引号或代码块
"""
    return call_model_text(prompt).strip()


def replace_title_in_doc(doc, old_text, new_text):
    """将文档中第一个匹配的指定内容替换为标题"""
    replaced = False

    for paragraph in doc.paragraphs:
        if old_text in paragraph.text and not replaced:
            print(f"找到标题占位符: '{old_text}'")
            print(f"所在段落原文: {paragraph.text}")

            paragraph.text = paragraph.text.replace(old_text, new_text)
            replaced = True

            for run in paragraph.runs:
                run.font.name = "方正小标宋简体"
                if run._element.rPr is not None:
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "方正小标宋简体")
                run.font.size = Pt(26)
                run.font.bold = True
                run.font.color.rgb = None

            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            break

    return replaced


def main():
    print("启动 a2-3 生成脚本...")
    # 1. 读取本次上传的外部参考资料（未上传则为空）
    source_file = os.path.join(current_dir, "a2源文档.docx")
    reference_text, reference_instruction = read_uploaded_references()
    reference_context = build_reference_context(reference_text)
    knowledge_text_1 = reference_text
    knowledge_text_2 = ""

    topic = input("请输入文档主题及生成要求: ").strip()
    if not topic:
        raise ValueError("主题及生成要求不能为空。")

    source_text = read_docx_text(source_file)
    source_summary_prompt = f"""
你是资深整车项目策划书撰写专家，请先对以下源文档做概括摘要。

要求：
1. 只输出纯文本摘要
2. 摘要应简短、客观、适合作为上下文前置摘要
3. 只保留与项目背景、需求、边界、指标、风险相关的信息
4. 不要输出代码块、不要加引号

【用户输入主题及生成要求】
{topic}

【源文档信息】
{source_text}
"""
    source_summary = call_model_text(source_summary_prompt)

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
        "P1": "基于XXX市场和XXX工况，开发XXX车型，该车型/项目的优势是什么；包括客户需求、商业模式、竞争环境。",
        "P2": "主要说明必须做该项目的理由。包括竞品对标、市场需求、客户价值提升、降本增效、核心技术开发、战略规划等，对细分市场产品的支持。",
        "P3": "该细分市场或客户群体在产品全生命周期或客户经营全过程中的真实需求。包括燃料类型需求、售价、购买关注点、维护保养要求、动力性能需求、操控性及视野需求、载重量需求、运输货物需求、舒适性/隔音性需求、安全性需求、油耗/气耗/电耗需求、整车外观需求、使用工况及运输路线/距离/环境、防水/耐盐雾、寒区或热区需求、驱动形式或轴距需要、外廓尺寸要求、布置空间需求、关键总成及配置要求等。",
        "P4": "项目周期，严格按照以下格式：XXX年XXX月XXX日开始——XXX年XXX月XXX日完成。",
        "P5": "包括整车或产品结构尺寸（如长、宽、高、轴距、前悬/后悬）要求、整车整备质量、整车最大设计总质量等要求，必要时可附底盘布置图说明。",
        "P6": "包括可靠性、可维护性、耐久性、法规强制项。",
        "P7": "包括电器安全性、碰撞安全性、碰撞兼容性、行人安全、驾驶警告、操纵稳定性、视野、制动与辅助制动。",
        "P8": "包括行驶舒适性、休息舒适性、工作便利性、进出方便性、驾驶人机、驾驶信息、车内空气环境、车内噪音。",
        "P9": "包括材料环保、车外噪音、排放水平。",
        "P10": "包括操作性、动力系统性能、经济性。",
        "P11": "包括机动性、上装适配性、载货量、补能时间。",
        "P12": "包括产品信息、质感。",
        "P13": "包括客户价值、成本。",
        "P14": "包括自动驾驶感知与视野、自动驾驶行驶规划、车辆控制执行、通讯与网络、功能安全与预期功能安全、网联信息安全。",
        "P15": "整车需要实现的安全、便利、高效、电器功能，如倒车影像、电子后视镜、行人碰撞预警、车辆防盗、车道偏离警告系统、前车碰撞预警系统、自动雨刮、一键启动、远程控制系统、车载冰箱、220V电源插座、车载上网系统、智能办公系统、折叠小桌板、车队管理等功能。",
        "P16": "该项目执行过程中具体方案，细化到各系统。",
        "P17": "对该项目涉及到的具体哪些技术的先进性和创新点进行说明，明确其先进的技术理由。",
        "P18": "对该项目技术路线及技术方案进行说明，尤其大总成及电器架构等变化要进行重点说明。",
        "P19": "公司销售、采购等各单位可提供的相关支持。",
        "P20": "技术开发存在风险并制定预防措施，包括技术成熟度、开发周期及验证风险。",
        "P21": "该项目对上装/挂车的接口要求，自卸车、载货车和专用车等对上装或货箱的接口要求，包括副车架连接安装要求、底盘附件超出车架上翼面要求、电器接口接口；牵引车对挂车的接口要求，包括鞍座高度离地要求、挂车的制动或电器接口要求。",
        "P22": "专利、论文等目标要求。"
    }

    section_titles = {
        "P1": "项目背景与优势",
        "P2": "项目必要性",
        "P3": "客户全生命周期需求",
        "P4": "项目周期",
        "P5": "整车边界与尺寸质量要求",
        "P6": "可靠性与法规要求",
        "P7": "安全性要求",
        "P8": "舒适性要求",
        "P9": "环保与排放要求",
        "P10": "动力与经济性要求",
        "P11": "适配性要求",
        "P12": "产品信息与质感",
        "P13": "客户价值与成本",
        "P14": "自动驾驶与网联安全",
        "P15": "功能配置要求",
        "P16": "系统执行方案",
        "P17": "先进性与创新点",
        "P18": "技术路线与技术方案",
        "P19": "协同支持需求",
        "P20": "项目风险与预防措施",
        "P21": "上装/挂车接口要求",
        "P22": "论文与专利目标"
    }

    style_constraint = """
写作风格及质量要求：
1. 模仿技术总监口吻，语言专业严谨，内容充实详实。
2. 严禁使用“综上所述”、“总而言之”、“不难看出”等连接词。
3. 必须尽量使用具体的数字、数据、技术参数支撑，避免空泛描述。
4. 逻辑严谨，前后一致，专业术语准确。
5. 技术逻辑审查：修正前后逻辑不符的技术参数，如P5尺寸与P11适应性匹配，P14自动驾驶要求与技术方案一致。
6. 去AI化：删除“通过...可以实现...”“不仅如此”等学生腔表达。
7. 专业化提升：将模糊的技术描述改为具体的工程语言和量化指标。
8. 一致性检查：确保P1-P22的技术术语、数据标准、时间节点前后一致。
9. 精简冗余：删除重复描述，保持技术文档的简洁性和专业性。
10. 涉及准确数据的部分，优先从用户输入主题及生成要求、源文档摘要、源文档原文和外部参考资料中提炼；若信息不足，可基于用户输入主题及生成要求、源文档和模板要求进行保守推断，但必须与全文逻辑一致。
"""

    print("\n开始生成全文规划 outline...")
    outline = generate_outline(product_info, style_constraint)
    print("outline 生成完成。")

    print("\n开始生成项目标题...")
    project_title = generate_title(topic, outline, style_constraint)
    print(f"项目标题生成完成：{project_title}")

    print("\n开始逐段生成 P1~P22...")
    sections = {}
    for i in range(1, 23):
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

    template_path = os.path.join(current_dir, "A2-0220-CPR3.1.3-V3 项目策划书模版.docx")
    try:
        doc = Document(template_path)
    except Exception as e:
        print(f"打开文档失败: {e}")
        return

    print("\n开始替换文档标题...")
    title_replaced = replace_title_in_doc(doc, "T", project_title)
    if not title_replaced:
        print("未找到标题占位符 T")

    print("\n开始回填正文到模板...")
    body_replaced_ok = True
    for i in range(1, 22):
        key = f"P{i}"
        success = replace_text_keep_format(doc, f"Para{i}", sections[key])
        if not success:
            body_replaced_ok = False
            print(f"未找到正文占位符 {key}")

    print("\n开始生成风险表格内容...")
    risk_table = generate_risk_table(sections["P20"], outline, style_constraint)
    print("风险表格生成完成。")

    print("\n开始回填风险表格到模板...")
    table_replaced_ok = True
    for key, value in risk_table.items():
        value_str = str(value)
        success = replace_text_in_table(doc, key, value_str)
        if not success:
            table_replaced_ok = False
            print(f"未找到表格占位符 {key}")

    output_path = os.path.join(current_dir, "A2-0220-CPR3.1.3-V3 项目策划书.docx")
    doc.save(output_path)

    print("\n" + "=" * 60)
    print(f"文档已保存为：{output_path}")
    print(f"正文替换状态：{'成功' if body_replaced_ok else '部分失败'}")
    print(f"表格替换状态：{'成功' if table_replaced_ok else '部分失败'}")
    print("=" * 60)


if __name__ == "__main__":
    main()
