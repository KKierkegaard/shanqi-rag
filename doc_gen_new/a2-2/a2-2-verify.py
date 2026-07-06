import os
from openai import OpenAI
import json
import re
from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn
from pptx import Presentation
from pptx.util import Pt as pptx_Pt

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

def gen(product_info):
    """第一阶段：初步生成，负责扩张内容和字数"""
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    
    requirement = """
    p1:分析平台或开发车型对应细分市场增量情况（销量、增长率）、品牌销量及陕汽占有率、驱动形式占比。
    p2:分析国内外节能、环保、安全、智能新法规趋势及商用车双积分、四阶段油耗等政策。
    p3:梳理对应竞品新车型主要配置和亮点。
    p4:分析竞品新车型、新配置及产品优势，明确竞品开发方向。
    p5:分析细分市场客户关注点变化趋势、客户群体变化或个性化需求。
    p6:梳理现有平台车型竞争力（优势及差距），明确改进方向。
    p7:从市场、政策、竞争、客户等方面总结开发必要性及建议。
    p8:写平台产品定位（端次）及竞争竞品。
    p9:提出产品目标（具备的特征，如低油耗、高舒适性等）。
    p10:量化产品亮点（油耗、舒适性指标等）并与竞品对比。
    p11:提出核心技术布局、专利布局等。
    p12:梳理明确关键门径里程碑节点和计划。
    p13:写目标市场分析、覆盖的主流细分市场。
    p14:描述新开发平台基型车规划（动力、驱动、版本等）。
    p15:明确首批开发车型（细分市场、驱动、燃料、技术路线等）。
    p16:明确首批开发车型配置（简练）。
    p17:明确首批开发车型的关键性能指标。
    p18:写总体布置方案和模块化、通用化分析说明。
    p19:动力系统技术路线、初步方案及核心技术清单。
    p20:底盘系统关键系统技术路线、初步方案及核心技术清单。
    p21:车身系统技术路线、初步方案及核心技术清单。
    p22:电器系统架构、人机交互方案及核心技术清单。
    p23:智能网联愿景、自动驾驶方案及核心技术清单。
    具体来说：
    p1在第三页，项目背景及输入——细分市场，要求分析平台或开发车型对应细分市场增量情况（本年度销量、本年度与上年度销量增长率）；
分析平台或开发车型对应细分市场不同品牌销量及陕汽占有率，明确该车型驱动形式、对应货箱等占比情况。

p2第四页，项目背景及输入——政策法规，分析平台产品或车型推出时间段所涉及的政策法规要求；
如：分析国内外法规在节能、环保、安全、智能等方面新法规及趋势；
如：分析商用车双积分、充换电、燃料电池示范群、四阶段油耗等政策法规。

p3第五页，项目背景及输入——竞品动态，梳理平台或开发车型对应竞品新车型主要配置和亮点。
p4第六页，项目背景及输入——竞品动态，分析主要竞品新车型、新配置、产品优势等，明确竞品产品开发方向及性能提升点。

p5第七页，项目背景及输入——客户需求，分析平台或开发车型对应细分市场客户关注点变化趋势、客户群体变化或个性化需求。

p6第八页，项目背景及输入——现有产品竞争力及改进方向，梳理现有平台车型竞争力（优势及差距），明确需改进提升方向。

p7第九页，项目背景及输入——小结，从市场需求、政策法规及趋势研究、竞争格局、客户需求以现有平台提升等方面总结平台或车型开发的必要性，明确开发建议。

p8第十一页，项目目标——平台定位，写平台产品定位（端次），竞争的竞品。

p9第十二页，项目目标——产品目标，提出开发的平台或车型产品的目标（具备的产品特征），例：低油耗、高舒适性、高智能化、新颖外观等。

p10第十三页，项目目标——产品亮点，基于产品总体目标量化产品亮点（油耗、舒适性、智能化、模块化等方面需有明确的指标及与竞品对比的水平）、可量化评价。

p11第十四页，项目目标——核心技术布局，提出产品达成产品目标所要研究的核心技术、专利布局等（建议平台开发、换型类项目策划）。

p12第十五页，项目目标——开发计划，梳理并明确关键门径里程碑节点和计划。

p13第十七页，平台产品规划——细分市场，写目标市场分析、开发平台或车型所要覆盖的主流细分市场。

p14第十八页，平台产品规划——基型车，根据细分市场、动力路线、驱动形式、车辆版本等维度描述新开发平台基型车规划。

p15第二十页，首批开发车型，明确新开发平台首批开发车型（车辆类型、细分市场、驱动形式、版本、燃料类型、技术路线等）。
p16第二十一页，首批开发车型——整车配置，明确首批开发车型配置。（写少点，一句话结束）

p17第二十二页，首批开发车型——性能指标，围绕首批开发车型对应的细分市场、客户关注点，明确首批开发车型的关键性能指标。

p18第二十三页，首批开发车型——总体布置，写首批开发车型总体布置方案和模块化、通用化分析说明。

p19第二十五页，系统技术路线和初步方案——动力系统，写平台车型动力系统愿景、总体方案、动力总成、冷却、进排气等技术路线和初步方案（初步的性能满足分析），核心技术清单。

p20第二十六页，系统技术路线和初步方案——底盘系统，写平台车型底盘系统愿景、总体方案，转向、制动、桥、悬架等关键系统技术路线和初步方案（初步的性能满足分析），核心技术清单。

p21第二十七页，系统技术路线和初步方案——车身系统，写平台车型车身系统愿景、总体方案，白车身、内外饰、造型等技术路线和初步方案（初步的性能满足分析），核心技术清单。

p22第二十八页，系统技术路线和初步方案——电器系统，写平台车型电器系统愿景、总体方案，电器架构、人机交互等技术路线和初步方案（初步的性能满足分析），核心技术清单。

p23第二十九页，系统技术路线和初步方案——智能网联，写平台车型智能网联愿景、总体方案，网联平台、自动驾驶等技术路线和初步方案（初步的性能满足分析），核心技术清单。

注意：除了特别说明的，剩下的都写多一点。所有生成的内容不需要带标题，直接输出正文。
    """
    
    style_constraint = """
    写作风格及要求：
    1. 角色：你是一位资深的重卡产品规划专家。
    2. 口吻：专业、严谨、客观，禁止使用感性修饰词。
    3. 字数：除P16外，每个章节(p1-p23)内容必须充实，字数要求在400-600字之间，尽量多点。
    4. 数字化：必须包含具体的行业数据、百分比、技术参数。
    5. 格式：以JSON格式输出，参数名为p1到p23。不要输出标题，只输出正文。
    """

    completion = client.chat.completions.create(
        model="qwen-max",
        messages=[
            {"role": "user", "content": f"根据以下产品信息：{product_info}。完成文档。要求：{requirement} {style_constraint}"}
        ],
        response_format={"type": "json_object"}
    )
    return completion.choices[0].message.content

def refine_content(raw_json):
    """第二阶段：润色去AI化，鉴定数据逻辑"""
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    
    refine_prompt = f"""
    你现在是首席产品审核官。请对以下内容进行“精炼”和“逻辑校对”：
    1. 数据校对：确保p1到p23数据逻辑自洽（如p19的动力描述与p15的车型匹配）。
    2. 去AI化：删除“综上所述”、“综上”、“不仅如此”、“可以说”等冗余连接词。
    3. 风格转化：确保每一句话都像工程技术文档，多用短句，多用专业术语（如：TCO、NVH、CAN总线等）。
    4. 保持长度：内容长度依然保持在每个章节400-600字左右，尽量多点（P16除外）。
    5. 格式：严格保持JSON结构返回，键名为p1到p23。

    待处理内容：
    {raw_json}
    """

    completion = client.chat.completions.create(
        model="qwen-max",
        messages=[
            {"role": "system", "content": "你是一个追求极致客观、语言简练的重卡工程院总师。"},
            {"role": "user", "content": refine_prompt}
        ],
        response_format={"type": "json_object"}
    )
    return completion.choices[0].message.content

def gen_table_t1_t3(product_info):
    """生成第21页表格的t1-t3内容"""
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    completion = client.chat.completions.create(
        model="qwen-plus",
        messages=[
            {"role": "user", "content": f"根据以下信息提取表格数据：{product_info}。输出JSON格式，包含t1(基础配置)、t2(选配版本)、t3(选配)。"}
        ],
        response_format={"type": "json_object"}
    )
    return completion.choices[0].message.content

def read_docx_text(file_path):
    """读取Word文档文字内容"""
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

def replace_text_in_slide(presentation, slide_num, old_text, new_text):
    """替换PPT指定页码的文本"""
    replaced = False
    if slide_num < 1 or slide_num > len(presentation.slides): return False
    slide = presentation.slides[slide_num - 1]
    
    for shape in slide.shapes:
        if shape.has_text_frame and old_text in shape.text and not replaced:
            shape.text = shape.text.replace(old_text, str(new_text))
            for paragraph in shape.text_frame.paragraphs:
                for run in paragraph.runs:
                    run.font.name = '微软雅黑'
                    run.font.size = pptx_Pt(18)
                paragraph.line_spacing = 1.2
            replaced = True
            break
        elif shape.has_table:
            for row in shape.table.rows:
                for cell in row.cells:
                    if old_text in cell.text and not replaced:
                        cell.text = cell.text.replace(old_text, str(new_text))
                        for paragraph in cell.text_frame.paragraphs:
                            for run in paragraph.runs:
                                run.font.name = '微软雅黑'
                                run.font.size = pptx_Pt(14)
                        replaced = True
                        break
    return replaced

# --- 主程序流 ---
if __name__ == "__main__":
    print("=" * 60)
    print("开始处理 PPT 自动生成流程")
    print("=" * 60)

    # 1. 读取源文档
    product_info = read_docx_text("a2源文档.docx")
    if not product_info:
        print("❌ 源文档读取失败，程序退出")
        exit()

    # 2. 生成正文 (阶段一)
    print("\n--- 正在执行阶段一：初步内容扩张 (qwen-max) ---")
    raw_content_json = gen(product_info)
    
    # 3. 润色正文 (阶段二)
    print("\n--- 正在执行阶段二：专家级润色与去AI化 (qwen-max) ---")
    refined_json = refine_content(raw_content_json)
    content_dict = json.loads(clean_json_string(refined_json))
    
    # 4. 加载PPT并填充
    ppt_path = "./A2-0180-V2 整车技术路线和初步方案.pptx"
    prs = Presentation(ppt_path)
    
    slide_mapping = {
        "p1": 3, "p2": 4, "p3": 5, "p4": 6, "p5": 7, "p6": 8, "p7": 9,
        "p8": 11, "p9": 12, "p10": 13, "p11": 14, "p12": 15, "p13": 17,
        "p14": 18, "p15": 20, "p16": 21, "p17": 22, "p18": 23, "p19": 25,
        "p20": 26, "p21": 27, "p22": 28, "p23": 29
    }

    print("\n--- 正在执行阶段三：PPT内容填充 ---")
    for key, slide_num in slide_mapping.items():
        if key in content_dict:
            success = replace_text_in_slide(prs, slide_num, key, content_dict[key])
            if success: print(f"✅ {key} (第{slide_num}页) 替换成功")

    # 5. 表格填充
    print("\n--- 正在执行阶段四：表格数据同步 ---")
    table_raw = gen_table_t1_t3(product_info)
    table_dict = json.loads(clean_json_string(table_raw))
    for i in range(1, 4):
        key = f"t{i}"
        if key in table_dict:
            replace_text_in_slide(prs, 21, key, table_dict[key])

    # 6. 保存
    output_path = "output.pptx"
    prs.save(output_path)
    print("\n" + "=" * 60)
    print(f"任务全部完成！最终文件保存为：{output_path}")