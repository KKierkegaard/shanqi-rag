
import os
import json
import re
from openai import OpenAI
from docx import Document
from pptx import Presentation
from pptx.util import Pt as pptx_Pt
from docx.shared import Pt
from docx.oxml.ns import qn

# 配置 API
API_KEY = "sk-c07b22cd5ef04ce18ce3f64a56d3dace"
BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"

def clean_json_string(json_str):
    """清理JSON字符串，移除可能的额外字符"""
    json_str = json_str.strip()
    if json_str.startswith('```json'):
        json_str = re.sub(r'^```json\s*|\s*```$', '', json_str, flags=re.DOTALL)
    elif json_str.startswith('```'):
        json_str = re.sub(r'^```\s*|\s*```$', '', json_str, flags=re.DOTALL)
    return json_str.strip()

def gen_initial(product_info):
    """第一阶段：初步生成，负责扩张内容和字数"""
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    
    requirement = """
    P1为调研人员、调研地方、调研目的;
    P2为细分市场政策环境，包含地方准入、区域导向;
    P3为市场容量及趋势，包含总体销量、能源结构、马力段变化;
    P4为竞争格局，包含主销企业份额及核心产品配置;
    P5为运营场景，细化运营图、货物、工况、运价及基础设施;
    P6为客户调研，详述经销商/车队/司机的访谈成果、痛点及特殊需求;
    P7为客户关注点总结，要求输出需求排序及核心结论;
    P8为竞品打法分析，明确产品平台对位及具体区域销售策略;
    P9为竞争力评估，对标配置、价格、金融政策及服务。
    P10为产品建议方向（字数精简）;
    P11为具体开发建议（字数精简）。
    所有内容直接输出正文，不要带P1、P2等标题。
    具体来说：
    P1为调研人员、调研地方、调研目的;
P2为细分市场概述——政策法规环境，如地方政策法规的变化、区域市场导向;
P3为细分市场概述——市场容量及趋势，说清楚市场的总体销量、近期变化及细分市场（能源形势、结构、马力等）情况;
P4为细分市场概述——竞争格局，说清楚该市场主销企业及产品信息（车型、动力等）;
P5为市场及客户需求——运营场景，说清楚市场运营图、市场画像，如货物、载重、路线、工况、运价、管控方面、基础设施等等;
P6为市场及客户需求——经销商/车队/用户调研情况，说清楚用户画像以及主观痛点，比如经销商、车队、司机访谈、问卷、跟车等研究成果展示（客户类型、运营模式、挣钱方式、核心诉求、关注点、产品价值认知、特殊需求等）;
P7为市场及客户需求——客户关注点，要求输出结论，如该市场的关注点排序、产品核心需求、特殊需求收集;
P8为竞品对标分析——产品对位及打法，如以产品平台对位为基准，明确该区域的具体打法;
P9为竞品对标分析——竞品对标及竞争力评估，如对标该市场的竞品车型配置、性能、价格、金融、服务等信息，进行竞争力评估;
P10为产品建议，如初步明确项目方向、开发目标及核心指标，相关问题及需求需录入SIPD"需求管理""市场问题管理"板块，形成计划。字数少一点;
P11为产品建议，如建议开发XXX，字数少一点。所有生成的内容不需要带标题（如细分市场概述——政策法规环境），直接输出正文.
    """
    
    style_constraint = """
    写作风格要求：
    1. 模仿重卡行业资深产品经理，口吻专业、硬核。内容必须充实。
    2. P1至P9每个章节内容要求在300-500字之间。
    3. 严禁使用“不仅如此”、“综上所述”等废话，必须有具体数据支持（如：渗透率、升功率、月均里程等）。
    """

    completion = client.chat.completions.create(
        model="qwen-max", 
        messages=[
            {"role": "user", "content": f"你是一个重卡调研专家。根据信息：{product_info}。完成PPT文档草稿。要求：{requirement} {style_constraint}。以标准JSON格式输出P1-P11。"}
        ],
        response_format={"type": "json_object"}
    )
    return completion.choices[0].message.content

def refine_content(raw_json):
    """第二阶段：专家级润色，去AI化，校验逻辑"""
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    
    refine_prompt = f"""
    你现在是重卡总设计师，请对以下调研内容进行“脱水”和“专业化”处理：
    1. 鉴定逻辑：确保P1-P11的数据前后闭环（例如工况描述必须支持P9的竞争力评估）。
    2. 去AI化：剔除典型的AI感叹词和万能连接词。
    3. 数字化：将“显著改善”、“比较多”等模糊词改为具体的比例或数值。
    4. 保持格式：必须保持JSON结构，键名为P1到P11。
    
    待润色内容：
    {raw_json}
    """

    completion = client.chat.completions.create(
        model="qwen-max", 
        messages=[
            {"role": "system", "content": "你是一个极度追求客观、用数据说话的重卡产品审核官。"},
            {"role": "user", "content": refine_prompt}
        ],
        response_format={"type": "json_object"}
    )
    return completion.choices[0].message.content

def gen_table_t1_t4(product_info):
    """生成第12页表格内容"""
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    completion = client.chat.completions.create(
        model="qwen-plus",
        messages=[
            {"role": "user", "content": f"根据以下信息提取表格数据。t1:建议类别; t2:相关系统; t3:客户描述; t4:对标分析。输出JSON格式t1-t4。信息：{product_info}"}
        ],
        response_format={"type": "json_object"}
    )
    return completion.choices[0].message.content

def replace_text_in_slide(presentation, slide_num, old_text, new_text):
    """在PPT中查找替换，并设置微软雅黑、16号、1.5倍行距"""
    replaced = False
    if slide_num < 1 or slide_num > len(presentation.slides):
        return False
    
    slide = presentation.slides[slide_num - 1]
    for shape in slide.shapes:
        if shape.has_text_frame:
            if old_text in shape.text and not replaced:
                shape.text = shape.text.replace(old_text, new_text)
                replaced = True
                for paragraph in shape.text_frame.paragraphs:
                    for run in paragraph.runs:
                        run.font.name = '微软雅黑'
                        run.font.size = pptx_Pt(16)
                    paragraph.line_spacing = 1.5
                break
        elif shape.has_table:
            for row in shape.table.rows:
                for cell in row.cells:
                    if old_text in cell.text and not replaced:
                        cell.text = cell.text.replace(old_text, new_text)
                        replaced = True
                        for paragraph in cell.text_frame.paragraphs:
                            for run in paragraph.runs:
                                run.font.name = '微软雅黑'
                                run.font.size = pptx_Pt(14) # 表格字体略小
                            paragraph.line_spacing = 1.2
                        break
    return replaced

def read_docx_text(file_path):
    """读取源文档合并为文本内容"""
    try:
        doc = Document(file_path)
        all_text = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    all_text.extend([p.text.strip() for p in cell.paragraphs if p.text.strip()])
        return ' '.join(all_text)
    except Exception as e:
        print(f"读取失败: {e}")
        return None

# --- 主程序流 ---
if __name__ == "__main__":
    # 1. 读取源文档
    product_info = read_docx_text("a2源文档.docx")
    if not product_info: exit()

    # 2. 生成正文（两阶段）
    print("--- 正在执行阶段一：初步内容生成 ---")
    raw_content_json = gen_initial(product_info)
    print("第一遍初始内容已经生成。") 
    
    print("--- 正在执行阶段二：专家级润色与去AI化 ---")
    refined_json = refine_content(raw_content_json)
    content = json.loads(clean_json_string(refined_json))
    print("润色内容已经生成。")

    # 3. 操作 PPT
    ppt_path = "./A2-0090-V2 市场调研报告.pptx"
    if not os.path.exists(ppt_path):
        print(f"文件不存在: {ppt_path}")
        exit()

    prs = Presentation(ppt_path)
    
    # 4. 替换 P1-P11 内容
    print("--- 正在填充 PPT 页面 P1-P11 ---")
    for i in range(1, 12):
        key = f"P{i}"
        if key in content:
            success = replace_text_in_slide(prs, i+2, key, content[key])
            if success:
                print(f"{key} 填充完成")

    # 5. 生成并替换表格内容
    print("\n--- 正在处理第12页表格数据 ---")
    table_raw = gen_table_t1_t4(product_info)
    table_content = json.loads(clean_json_string(table_raw))
    
    for i in range(1, 5):
        key = f"t{i}"
        if key in table_content:
            replace_text_in_slide(prs, 12, key, str(table_content[key]))

    # 6. 保存
    output_path = "output.pptx"
    prs.save(output_path)
    print(f"\n任务全部完成！最终文件：{output_path}")