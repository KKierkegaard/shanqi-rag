# -*- coding: utf-8 -*-
import os
import re
import sys
import json
from datetime import datetime
from docx import Document
from pptx import Presentation
from pptx.util import Pt as pptx_Pt
from pptx.dml.color import RGBColor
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
你是项目管理文档专家，请先对以下源文档做概括摘要。

要求：
1. 只输出纯文本摘要
2. 摘要应简短、客观、适合作为上下文前置摘要
3. 只保留与项目背景、项目进展、商业化条件、评价结论相关的信息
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


def call_model_json(prompt, max_retry=3):
    """调用模型并解析JSON，失败自动重试"""
    last_error = None
    resp = ""

    for attempt in range(max_retry):
        try:
            resp = ask_model(prompt)
            cleaned = clean_plain_text(resp)
            cleaned = cleaned.strip()
            if cleaned.startswith("```"):
                cleaned = re.sub(r"^```[a-zA-Z0-9_]*\s*", "", cleaned)
                cleaned = re.sub(r"\s*```$", "", cleaned)
            return json.loads(cleaned)
        except Exception as e:
            last_error = e
            print(f"第 {attempt + 1} 次解析JSON失败: {e}")
            print("模型原始返回内容如下：")
            print(resp)

    raise ValueError(f"模型返回内容无法解析为JSON，最后一次错误: {last_error}")


def validate_keys(data, required_keys, name="JSON结果"):
    missing = [k for k in required_keys if k not in data]
    if missing:
        raise ValueError(f"{name}缺少字段: {missing}")


def set_text_frame_content(text_frame, new_text, font_name="微软雅黑", font_size=18, bold=True, align_center=False):
    if new_text is None:
        new_text = ""
    elif not isinstance(new_text, str):
        new_text = str(new_text)

    text_frame.clear()
    p = text_frame.paragraphs[0]
    if align_center:
        p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = new_text
    run.font.name = font_name
    run.font.size = pptx_Pt(font_size)
    run.font.bold = bold
    run.font.color.rgb = RGBColor(0, 0, 0)


def replace_in_slide(prs, slide_num, placeholder, new_text, font_name="微软雅黑", font_size=18, bold=True, align_center=False):
    if slide_num < 1 or slide_num > len(prs.slides):
        print(f"页码 {slide_num} 无效，总页数为 {len(prs.slides)}")
        return False

    slide = prs.slides[slide_num - 1]
    for shape in slide.shapes:
        if getattr(shape, "has_text_frame", False):
            text = shape.text or ""
            if placeholder in text:
                set_text_frame_content(shape.text_frame, new_text, font_name, font_size, bold, align_center)
                return True
        if getattr(shape, "has_table", False):
            table = shape.table
            for row in table.rows:
                for cell in row.cells:
                    cell_text = cell.text or ""
                    if placeholder in cell_text:
                        set_text_frame_content(cell.text_frame, new_text, font_name, font_size, bold, align_center)
                        return True
    return False


def generate_project_title(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    """生成第一页标题：XXX项目商业化成功评价报告"""
    prompt = f"""
你是项目管理文档专家。请根据信息池生成报告标题。

要求：
1. 标题格式类似：XXX项目商业化成功评价报告
2. 优先依据用户输入主题及生成要求，源文档仅补充参考
3. 只输出标题本身，不要引号，不要代码块，不要解释

信息池：
【用户输入主题及生成要求（优先）】{topic}
【源文档概括摘要】{source_summary}
【源文档原文】{source_text}
{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()

    title = call_model_text(prompt)
    if not title or "项目商业化成功评价报告" not in title:
        title = f"{topic}项目商业化成功评价报告"
    return title


def generate_project_progress(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    """生成第三页P1：项目进展以及现状"""
    prompt = f"""
你是项目管理文档专家。请生成“项目进展以及现状”内容。

要求：
1. 参考句式：XX项目某年某月某日通过E5生产准备门（V40），具备试销条件......
2. 可结合输入与源文档，输入主题及生成要求优先
3. 只输出纯文本，不要引号，不要代码块，不要解释，字数少一点

信息池：
【用户输入主题及生成要求（优先）】{topic}
【源文档概括摘要】{source_summary}
【源文档原文】{source_text}
{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()

    text = call_model_text(prompt)
    if not text:
        text = f"{topic}项目某年某月某日通过E5生产准备门（V40），具备试销条件。"
    return text


def generate_condition_p2(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    """生成第四页P2：商业化评价条件满足性-数据"""
    prompt = f"""
你是项目管理文档专家。请生成“商业化评价条件满足性”数据句。

要求：
1. 格式类似：截止X年X月X日，目前车辆累计产销X辆，运营总里程Xkm，实际运营X辆。
2. 若信息池有明确数据优先使用；无明确数据可合理估算
3. 只输出纯文本，不要引号，不要代码块，不要解释

信息池：
【用户输入主题及生成要求（优先）】{topic}
【源文档概括摘要】{source_summary}
【源文档原文】{source_text}
{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()

    text = call_model_text(prompt)
    if not text:
        text = "截止当前统计日，目前车辆累计产销0辆，运营总里程0km，实际运营0辆。"
    return text


def generate_condition_p3(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    """生成第四页P3：商业化评价条件满足性-结论"""
    prompt = f"""
你是项目管理文档专家。请生成“商业化评价条件满足性”结论句。

要求：
1. 参考句式：该改型产品已经满足产品成熟度以及历程条件，满足销量规模条件。
2. 结合信息池给出明确结论（满足）;写满足。
3. 只输出一句纯文本，不要引号，不要代码块，不要解释

信息池：
【用户输入主题及生成要求（优先）】{topic}
【源文档概括摘要】{source_summary}
【源文档原文】{source_text}
{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()

    text = call_model_text(prompt)
    if not text:
        text = "该改型产品已经满足产品成熟度以及历程条件，销量规模条件暂不满足。"
    return text


def generate_page4_data(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    """生成第四页PA~PG内容"""
    prompt = f"""
你是项目管理文档专家。请生成第四页内容，字段必须为PA到PG。

要求：
1. 只输出JSON
2. 字段必须为：
{{
  "PA":"销量",
  "PB":"投入运营数",
  "PC":"运营总里程",
  "PD":"销量规模的项目现状",
  "PE":"前一个的条件满足性",
  "PF":"单车最大运营里程的项目现状",
  "PG":"前一个数据的条件满足性"
}}
3. PA输出实际产销的数字
4. PB输出投入运营数，累计里程大于3000公里视为客户已经运营
5. PC输出所有车辆总里程合计
6. PD输出销量规模的项目现状，条件是首年度累计销量首次超过预测年销量一半，或者首年内累计销量达到100辆及以上
7. PE输出PD的条件满足性，满足/不满足，尽量简洁
8. PF输出单车最大运营里程的项目现状，判定条件是整车改进项目单车运营里程超过30000公里
9. PG输出PF的数据条件满足性，满足/不满足，尽量简洁
10. 所有数字只输出数字，不要单位说明，不要解释，不要除了数字以外的内容。内容要越简洁越好

信息池：
【用户输入主题及生成要求（优先）】{topic}
【源文档概括摘要】{source_summary}
【源文档原文】{source_text}
{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()

    result = call_model_json(prompt)
    required = ["PA", "PB", "PC", "PD", "PE", "PF", "PG"]
    validate_keys(result, required, "第四页数据")
    return result


def generate_page6_data(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2):
    """生成第六页PH~PP内容"""
    prompt = f"""
你是项目管理文档专家。请生成第六页内容，字段必须为PH到PP。

要求：
1. 只输出JSON
2. 字段必须为：
{{
  "PH":"新产品运行数量",
  "PI":"新产品车型或者动力配置",
  "PJ":"运行车辆平均里程",
  "PK":"月平均百公里能耗",
  "PL":"能耗水平评价",
  "PM":"运行数量参考",
  "PN":"车型动力参考",
  "PO":"运行车辆平均里程参考",
  "PP":"月平均百公里平均能耗"
}}
3. PH输出新产品运行数量
4. PI输出新产品车型或者动力配置
5. PJ输出运行车辆平均里程，单位为km
6. PK输出月平均百公里能耗，单位为L/100km
7. PL输出能耗水平评价，越简洁越好
8. PM输出运行数量参考
9. PN输出车型动力参考
10. PO输出运行车辆平均里程参考
11. PP输出月平均百公里平均能耗
12. 所有数字只输出数字，不要单位说明，不要解释，内容要越简洁越好

信息池：
【用户输入主题及生成要求（优先）】{topic}
【源文档概括摘要】{source_summary}
【源文档原文】{source_text}
{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()

    result = call_model_json(prompt)
    required = ["PH", "PI", "PJ", "PK", "PL", "PM", "PN", "PO", "PP"]
    validate_keys(result, required, "第六页数据")
    return result


def main():
    template_file = os.path.join(current_dir, "E9-2190-V2 XXXXX项目商业化成功评价模版.pptx")
    source_file = os.path.join(current_dir, "e9-2源文档.docx")
    output_file = os.path.join(current_dir, "E9-2190-V2 XXXXX项目商业化成功评价.pptx")

    topic = input("请输入文档主题及生成要求: ").strip()
    if not topic:
        raise ValueError("主题及生成要求不能为空")

    source_text = read_docx_text(source_file)
    source_summary = read_docx_summary(source_file, topic)
    reference_text, reference_instruction = read_uploaded_references()
    knowledge_text_1 = reference_text
    knowledge_text_2 = ""

    title_text = generate_project_title(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    p1_text = generate_project_progress(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    p2_text = generate_condition_p2(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    p3_text = generate_condition_p3(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    page4_data = generate_page4_data(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    page6_data = generate_page6_data(topic, source_text, source_summary, knowledge_text_1, knowledge_text_2)
    date_text = f"{datetime.now().year}年{datetime.now().month}月"

    project_name_for_file = title_text.replace("项目商业化成功评价报告", "").replace("项目商业化成功评价", "").strip()
    if not project_name_for_file:
        project_name_for_file = topic
    output_file = os.path.join(current_dir, f"E9-2190-V2 {project_name_for_file}商业化成功评价.pptx")

    prs = Presentation(template_file)

    ok_t = replace_in_slide(prs, 1, "T", title_text, font_name="微软雅黑", font_size=44, bold=True)
    ok_d = replace_in_slide(prs, 1, "D", date_text, font_name="微软雅黑", font_size=24, bold=True, align_center=True)

    ok_p1 = replace_in_slide(prs, 3, "P1", p1_text, font_name="微软雅黑", font_size=18, bold=True, align_center=False)
    ok_p2 = replace_in_slide(prs, 4, "P2", p2_text, font_name="微软雅黑", font_size=18, bold=True, align_center=False)
    ok_p3 = replace_in_slide(prs, 4, "P3", p3_text, font_name="微软雅黑", font_size=18, bold=True, align_center=False)

    ok_pa = replace_in_slide(prs, 4, "PA", page4_data["PA"], font_name="微软雅黑", font_size=14, bold=False, align_center=True)
    ok_pb = replace_in_slide(prs, 4, "PB", page4_data["PB"], font_name="微软雅黑", font_size=14, bold=False, align_center=True)
    ok_pc = replace_in_slide(prs, 4, "PC", page4_data["PC"], font_name="微软雅黑", font_size=14, bold=False, align_center=True)
    ok_pd = replace_in_slide(prs, 4, "PD", page4_data["PD"], font_name="微软雅黑", font_size=14, bold=False, align_center=True)
    ok_pe = replace_in_slide(prs, 4, "PE", page4_data["PE"], font_name="微软雅黑", font_size=14, bold=False, align_center=True)
    ok_pf = replace_in_slide(prs, 4, "PF", page4_data["PF"], font_name="微软雅黑", font_size=14, bold=False, align_center=True)
    ok_pg = replace_in_slide(prs, 4, "PG", page4_data["PG"], font_name="微软雅黑", font_size=14, bold=False, align_center=True)

    ok_ph = replace_in_slide(prs, 6, "PH", page6_data["PH"], font_name="微软雅黑", font_size=14, bold=False, align_center=False)
    ok_pi = replace_in_slide(prs, 6, "PI", page6_data["PI"], font_name="微软雅黑", font_size=14, bold=False, align_center=False)
    ok_pj = replace_in_slide(prs, 6, "PJ", page6_data["PJ"], font_name="微软雅黑", font_size=14, bold=False, align_center=False)
    ok_pk = replace_in_slide(prs, 6, "PK", page6_data["PK"], font_name="微软雅黑", font_size=14, bold=False, align_center=False)
    ok_pl = replace_in_slide(prs, 6, "PL", page6_data["PL"], font_name="微软雅黑", font_size=14, bold=False, align_center=False)
    ok_pm = replace_in_slide(prs, 6, "PM", page6_data["PM"], font_name="微软雅黑", font_size=14, bold=False, align_center=False)
    ok_pn = replace_in_slide(prs, 6, "PN", page6_data["PN"], font_name="微软雅黑", font_size=14, bold=False, align_center=False)
    ok_po = replace_in_slide(prs, 6, "PO", page6_data["PO"], font_name="微软雅黑", font_size=14, bold=False, align_center=False)
    ok_pp = replace_in_slide(prs, 6, "PP", page6_data["PP"], font_name="微软雅黑", font_size=14, bold=False, align_center=False)

    print(f"T替换状态: {'成功' if ok_t else '未找到'}")
    print(f"D替换状态: {'成功' if ok_d else '未找到'}")
    print(f"PA替换状态: {'成功' if ok_pa else '未找到'}")
    print(f"PB替换状态: {'成功' if ok_pb else '未找到'}")
    print(f"PC替换状态: {'成功' if ok_pc else '未找到'}")
    print(f"PD替换状态: {'成功' if ok_pd else '未找到'}")
    print(f"PE替换状态: {'成功' if ok_pe else '未找到'}")
    print(f"PF替换状态: {'成功' if ok_pf else '未找到'}")
    print(f"PG替换状态: {'成功' if ok_pg else '未找到'}")
    print(f"PH替换状态: {'成功' if ok_ph else '未找到'}")
    print(f"PI替换状态: {'成功' if ok_pi else '未找到'}")
    print(f"PJ替换状态: {'成功' if ok_pj else '未找到'}")
    print(f"PK替换状态: {'成功' if ok_pk else '未找到'}")
    print(f"PL替换状态: {'成功' if ok_pl else '未找到'}")
    print(f"PM替换状态: {'成功' if ok_pm else '未找到'}")
    print(f"PN替换状态: {'成功' if ok_pn else '未找到'}")
    print(f"PO替换状态: {'成功' if ok_po else '未找到'}")
    print(f"PP替换状态: {'成功' if ok_pp else '未找到'}")

    prs.save(output_file)
    print(f"✅ 文档已保存: {output_file}")


if __name__ == "__main__":
    main()
