# -*- coding: utf-8 -*-
import os
import re
import sys
import json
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
    """读取Word文档正文与表格内容"""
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
你是资深项目管理文档助手，请先对以下源文档做概括摘要。

要求：
1. 只输出纯文本摘要
2. 摘要应简短、客观、适合作为上下文前置摘要
3. 只保留与项目来源、项目背景、配置、关键要求相关的信息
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

    t = t.replace("*", "")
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


def generate_project_name(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    """根据输入主题及生成要求和源文档生成项目名称（用户输入主题及生成要求优先）"""
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成“项目名称”。

要求：
1. 优先使用用户输入主题及生成要求，源文档仅作补充参考
2. 项目名称简洁专业，适合用于《生产准备门工作总结》标题位
3. 只输出纯文本项目名称，不要引号，不要代码块，不要解释

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()

    name = call_model_text(prompt)
    if not name:
        name = topic
    return name


def set_paragraph_font_yahei_bold_size4(paragraph):
    """设置段落字体为微软雅黑、四号(14pt)、加粗"""
    for run in paragraph.runs:
        run.font.name = "微软雅黑"
        if run._element.rPr is not None:
            run._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
        run.font.size = Pt(14)
        run.font.bold = True


def set_paragraph_font_yahei_10_left(paragraph):
    for run in paragraph.runs:
        run.font.name = "微软雅黑"
        if run._element.rPr is not None:
            run._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
        run.font.size = Pt(10)
        run.font.bold = False
    paragraph.alignment = 0


def set_paragraph_font_yahei_10_left_bold(paragraph):
    for run in paragraph.runs:
        run.font.name = "微软雅黑"
        if run._element.rPr is not None:
            run._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
        run.font.size = Pt(10)
        run.font.bold = False
    paragraph.alignment = 0


def replace_text_in_doc(doc, old_text, new_text, font_setter):
    for p in doc.paragraphs:
        if old_text in p.text:
            p.text = p.text.replace(old_text, new_text, 1)
            font_setter(p)
            return True
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if old_text in p.text:
                        p.text = p.text.replace(old_text, new_text, 1)
                        font_setter(p)
                        return True
    return False


def generate_p_fields(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成P1~P4内容。

要求：
1. 只输出JSON
2. 字段必须为P1、P2、P3、P4
3. P1填写注册编号
4. P2填写研发梯度，包括：产品战略研究、应用技术研究、平台产品开发、应用工程开发、预研；示例：平台产品开发
5. P3填写项目SIPD项目经理姓名；示例：吕凤强
6. P4填写项目开发类别，包括：整车（全新车型、换型、改型、改进、拓展）；零部件（全新总成、重大变化、一般变化）；控制策略；示例：整车（全新车型）
7. 内容要简洁
8. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
9. 不要解释，不要输出Markdown

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    result = json.loads(call_model_text(prompt))
    for k in ["P1", "P2", "P3", "P4"]:
        if k not in result:
            raise ValueError(f"缺少字段: {k}")
    return result


def generate_p5_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成P5内容，要求覆盖四个部分：产品配置、技术变化、指标达成、预期收益。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁，适合直接回填到模板
3. 所有数字只输出数字，不要单位说明
4. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
5. 字体由程序统一设置为微软雅黑五号左对齐不加粗

内容结构必须包含以下四部分，按下面的顺序输出：
一、产品配置
1.主要配置：写主要配置，按发布配置格式，和车型发布配置描述一致，主要变化点可加黑加粗；
2.主要配置：写可选装配置，和发布选装配置一致，如有配置包要准确描述。
二、技术变化
1.总体布置：概述整车总体布置方案的技术特点，明确动力、车身、底盘、电器等系统主要技术总成、布置形式及先进合理性。
2.技术变化：按动力系统、车身系统、底盘系统、电器系统、其它五个方面简述。
3.整车总布置图：如果模板需要提示，可写“待补充整车总布置图”。
三、指标达成
依据开发目标中的关键指标，简述关键指标达成情况，要求统一基准，不能含糊笼统。
四、预期收益
从单车预期收益和预期销售收益两个方面描述，应采信财务数据；若没有明确财务数据，可按用户输入主题及生成要求、源文档和模板要求生成，但保持简洁。

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_p6_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成P6内容，写门径通过标准。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁，按条目编号输出
3. 所有数字只输出数字，不要单位说明
4. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
5. 字体由程序统一设置为微软雅黑五号左对齐不加粗

请按以下格式生成，参考示例但要结合实际项目：
1. 完成产品验证报告总结
2.完成标准法规审查，完成整车明细冻结发布，具备提交生产准备状态，整车DH成熟度等级达到V40；
3.完成产品公告、认证参数编制
4.完成整车配置、专用件清单、产品与技术亮点、驾驶室通用技术条件发布
5.完成CAE仿真分析、工艺分析问题整改关闭
6.完成批产工艺方案提交
7.完成长周期件提交生产技术准备
8.完成样车电器功能测试，完成V4.0软件数据包发布及固化
9.完成整车冻结明细成本分析
10.完成市场验证方案确定

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_p7_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成P7内容，描述项目截至E5门累计暴露问题数量、未关闭问题数量，以及未关闭问题与应对措施。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁，按段落或条目输出
3. 所有数字只输出数字，不要单位说明
4. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
5. 字体由程序统一设置为微软雅黑五号左对齐不加粗

请按以下结构生成：
- 首句：共暴露问题X项，未关闭X项，未关闭问题及应对措施和整改计划如下。
- 接着输出 PA、PB、PC、PD 四个字段对应的内容（各占一段，简短）

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pa_pb_pc_pd(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成P7下方并列的PA、PB、PC、PD四个内容。

要求：
1. 只输出JSON
2. 字段必须为PA、PB、PC、PD
3. PA：当前未关闭问题，要求与系统描述问题一致
4. PB：对PA对应问题的风险分析、临时措施及关闭计划
5. PC：当前未关闭问题，要求与系统描述问题一致
6. PD：对PC对应问题的风险分析、临时措施及关闭计划
7. 内容尽量简洁，所有数字只输出数字，不要单位说明
8. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    result = json.loads(call_model_text(prompt))
    for k in ["PA", "PB", "PC", "PD"]:
        if k not in result:
            raise ValueError(f"缺少字段: {k}")
    return result


def generate_pe_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PE内容，统一总结该项目/产品CAE、试制、试验、标定、测试等验证内容及开发问题关闭情况。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁，按“虚拟验证、 电器测试、试制验证、试验验证、标定验证”分段
3. 每段都要有问题数量、关闭情况和结论性说明
4. 所有数字只输出数字，不要单位说明
5. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
6. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pf_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PF内容，描述样车试验项目、试验结论，可引用试验报告相关内容。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁，按“试验项目、试验结论”两部分输出
3. 所有数字只输出数字，不要单位说明
4. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
5. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pg_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PG内容，描述标准法规审查结论、整车明细DH号和基线、是否冻结、技术状态是否升A、整车DH是否升级至V40等情况。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁，按结论+状态的方式输出
3. 所有数字只输出数字，不要单位说明
4. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
5. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_ph_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PH内容，描述产品公告及参数编制及提交情况。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁，按提交情况+上报/发布情况输出
3. 所有数字只输出数字，不要单位说明
4. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
5. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pi_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PI内容，描述整车配置、专用件清单、产品与技术亮点、驾驶室通用技术条件编制及发布情况。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁，按发布完成情况输出
3. 所有数字只输出数字，不要单位说明
4. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
5. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pj_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PJ内容，描述CAE仿真分析、工艺分析问题整改关闭进展，未关闭问题原因及具体应对措施。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁，按“已关闭问题数量+未关闭问题+措施”输出
3. 所有数字只输出数字，不要单位说明
4. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
5. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pk_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PK内容，填写批产工艺方案的相关生产信息。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁，可按1、2分项输出
3. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
4. 字体由程序统一设置为微软雅黑五号左对齐不加粗

请覆盖以下内容：
1.工艺类型及生产地点
2.重点工艺要求（零部件装配/关键尺寸、拧紧力矩、外观质量、涂胶、加注）

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pl_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PL内容，填写长周期件生产准备安排的具体内容，包括产能、零部件种类、完成时间。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁
3. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
4. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pm_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PM内容，填写电器功能测试结论及测试问题，V4.0软件数据包测试及归档的软硬件版本号。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁
3. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
4. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pn_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PN内容，填写明细成本冻结的整车DH号、DH版本号，及成本冻结情况确认。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁
3. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
4. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_po_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PO内容，填写验证车型、验证内容等相关信息。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁
3. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
4. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pp_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PP内容，描述项目门径状态。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁，按门径状态选项表达
3. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
4. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pe_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PE内容，对该项目/产品CAE、试制、试验、标定、测试等验证内容及开发问题关闭情况进行统一总结说明。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 采用分项写法，可用“虚拟验证：”“电器测试：”“试制验证：”“试验验证：”“标定验证：”开头
3. 内容尽量简洁，数字只输出数字，不要单位说明
4. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
5. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pf_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PF内容，描述样车试验项目、试验结论，可引用试验报告相关内容。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 尽量简洁，可分“试验项目：”“试验结论：”两部分
3. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
4. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pg_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PG内容，描述标准法规审查结论，整车明细DH号和基线，是否冻结，技术状态是否升A，整车DH是否升级至V40等情况。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁
3. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
4. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_ph_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PH内容，描述产品公告及参数编制及提交情况。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁
3. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
4. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pi_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PI内容，描述整车配置、专用件清单、产品与技术亮点、驾驶室通用技术条件编制及发布情况。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁
3. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
4. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pj_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PJ内容，描述CAE仿真分析、工艺分析问题整改关闭进展，未关闭问题原因及具体应对措施。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁
3. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
4. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pk_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PK内容，填写批产工艺方案的相关生产信息。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁，可按1、2分项输出
3. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
4. 字体由程序统一设置为微软雅黑五号左对齐不加粗

请覆盖以下内容：
1.工艺类型及生产地点
2.重点工艺要求（零部件装配/关键尺寸、拧紧力矩、外观质量、涂胶、加注）

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pl_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PL内容，填写长周期件生产准备安排的具体内容，包括产能、零部件种类、完成时间。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁
3. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
4. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pm_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PM内容，填写电器功能测试结论及测试问题，V4.0软件数据包测试及归档的软硬件版本号。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁
3. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
4. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pn_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PN内容，填写明细成本冻结的整车DH号、DH版本号，及成本冻结情况确认。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁
3. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
4. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_po_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PO内容，填写验证车型、验证内容等相关信息。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁
3. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
4. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)


def generate_pp_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    prompt = f"""
你是商用车项目文档助手。请根据信息池生成PP内容，描述项目门径状态。

要求：
1. 只输出纯文本，不要JSON，不要代码块，不要解释
2. 内容尽量简洁，按门径状态选项表达
3. 外部参考资料有明确取值时优先采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成
4. 字体由程序统一设置为微软雅黑五号左对齐不加粗

信息池：
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    return call_model_text(prompt)

    for p in doc.paragraphs:
        if old_text in p.text:
            p.text = p.text.replace(old_text, new_text, 1)
            font_setter(p)
            return True
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if old_text in p.text:
                        p.text = p.text.replace(old_text, new_text, 1)
                        font_setter(p)
                        return True
    return False


def replace_first_t(doc, new_text):
    """替换文档中第一个T占位符并设置格式"""
    for p in doc.paragraphs:
        if "T" in p.text:
            p.text = p.text.replace("T", new_text, 1)
            set_paragraph_font_yahei_bold_size4(p)
            return True

    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if "T" in p.text:
                        p.text = p.text.replace("T", new_text, 1)
                        set_paragraph_font_yahei_bold_size4(p)
                        return True

    return False


def main():
    template_file = os.path.join(current_dir, "E5-生产准备门工作总结模版.docx")
    source_file = os.path.join(current_dir, "e5源文档.docx")
    output_file = os.path.join(current_dir, "E5-生产准备门工作总结.docx")

    topic = input("请输入项目主题及生成要求: ").strip()
    if not topic:
        raise ValueError("主题及生成要求不能为空")

    source_text = read_docx_text(source_file)
    source_summary = read_docx_summary(source_file, topic)
    reference_text, reference_instruction = read_uploaded_references()
    knowledge_text_1 = reference_text
    knowledge_text_2 = ""

    project_name = generate_project_name(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    print(f"生成项目名称: {project_name}")

    p_fields = generate_p_fields(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    p5_text = generate_p5_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    p6_text = generate_p6_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    pa_pb_pc_pd = generate_pa_pb_pc_pd(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    pe_text = generate_pe_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    pf_text = generate_pf_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    pg_text = generate_pg_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    ph_text = generate_ph_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    pi_text = generate_pi_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    pj_text = generate_pj_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    pk_text = generate_pk_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    pl_text = generate_pl_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    pm_text = generate_pm_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    pn_text = generate_pn_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    po_text = generate_po_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    pp_text = generate_pp_content(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)

    doc = Document(template_file)
    if replace_first_t(doc, project_name):
        print("✅ 已替换第一个T占位符")
    else:
        print("⚠️ 未找到T占位符")

    # P1~P4
    for key in ["P1", "P2", "P3", "P4"]:
        if not replace_text_in_doc(doc, key, p_fields[key], set_paragraph_font_yahei_10_left):
            print(f"⚠️ 未找到{key}占位符")

    # P5
    if not replace_text_in_doc(doc, "P5", p5_text, set_paragraph_font_yahei_10_left):
        print("⚠️ 未找到P5占位符")

    # P6
    if not replace_text_in_doc(doc, "P6", p6_text, set_paragraph_font_yahei_10_left):
        print("⚠️ 未找到P6占位符")

    # PE~PP
    if not replace_text_in_doc(doc, "PE", pe_text, set_paragraph_font_yahei_10_left):
        print("⚠️ 未找到PE占位符")
    if not replace_text_in_doc(doc, "PF", pf_text, set_paragraph_font_yahei_10_left):
        print("⚠️ 未找到PF占位符")
    if not replace_text_in_doc(doc, "PG", pg_text, set_paragraph_font_yahei_10_left):
        print("⚠️ 未找到PG占位符")
    if not replace_text_in_doc(doc, "PH", ph_text, set_paragraph_font_yahei_10_left):
        print("⚠️ 未找到PH占位符")
    if not replace_text_in_doc(doc, "PI", pi_text, set_paragraph_font_yahei_10_left):
        print("⚠️ 未找到PI占位符")
    if not replace_text_in_doc(doc, "PJ", pj_text, set_paragraph_font_yahei_10_left):
        print("⚠️ 未找到PJ占位符")
    if not replace_text_in_doc(doc, "PK", pk_text, set_paragraph_font_yahei_10_left):
        print("⚠️ 未找到PK占位符")
    if not replace_text_in_doc(doc, "PL", pl_text, set_paragraph_font_yahei_10_left):
        print("⚠️ 未找到PL占位符")
    if not replace_text_in_doc(doc, "PM", pm_text, set_paragraph_font_yahei_10_left):
        print("⚠️ 未找到PM占位符")
    if not replace_text_in_doc(doc, "PN", pn_text, set_paragraph_font_yahei_10_left):
        print("⚠️ 未找到PN占位符")
    if not replace_text_in_doc(doc, "PO", po_text, set_paragraph_font_yahei_10_left):
        print("⚠️ 未找到PO占位符")
    if not replace_text_in_doc(doc, "PP", pp_text, set_paragraph_font_yahei_10_left):
        print("⚠️ 未找到PP占位符")

    # P7首句和PA~PD并列替换
    if not replace_text_in_doc(doc, "P7", pa_pb_pc_pd.get("P7", ""), set_paragraph_font_yahei_10_left):
        print("⚠️ 未找到P7占位符")

    for key in ["PA", "PB", "PC", "PD"]:
        if not replace_text_in_doc(doc, key, pa_pb_pc_pd[key], set_paragraph_font_yahei_10_left):
            print(f"⚠️ 未找到{key}占位符")

    doc.save(output_file)
    print(f"✅ 文档已保存: {output_file}")


if __name__ == "__main__":
    main()
