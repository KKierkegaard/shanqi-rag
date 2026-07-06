import os
import json
import re
from openai import OpenAI
from docx import Document
from docx.shared import Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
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

def gen(product_info):
    """第一阶段：初步生成，负责扩张内容和字数"""
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    
    requirement = (
        "P1背景与现状分析：需包含行业宏观政策、近4年详细销量趋势、主流竞品份额变动、当前技术路线演进及市场容量预测。"
        "P2目标市场定位：详述货物类型、路况（坡度、海拔等）、单程里程、年运行里程、一空一满比例及期望车速区间。"
        "P3客户核心关注点：区分大车队、个体散户，按权重排列TCO关注项（油耗、维保、残值、时效）。"
        "P4产品规划：包含新车型配置组合、产品阶梯式定位及对现有产品线的补充逻辑。"
        "P5开发目标及关键指标：定义时间节点，细化油耗、自重等硬性指标，包含特殊配置要求。"
        "P6产品竞争力分析：针对竞品对比，塑造不少于5个核心卖点。"
        "P7销量规划：未来五年详细销量预测及市场占有率爬坡论证。"
        "P8终端售价分析：基于成本、竞品溢价给出定价策略。"
        "P9上市时间SOP：详细的时间节点分析及风险对冲建议。"
        "例如{'P1':'具体内容','P2':'具体内容',...,'P9':'具体内容'}"
    )
    # 调整提示词 去AI化
    style_constraint = """
    写作风格及长度要求：
    1. 模仿重卡产品经理，口吻专业客观。内容必须充实。
    2. 每个章节字数要求在400-600字之间。
    3. 严禁使用“综上所述”、“总之”、“不仅如此”等连接词。
    4. 重点描述数据和逻辑，而非宏观叙述。
    5. 每一部分直接进入主题，不要开场白
    """

    completion = client.chat.completions.create(
        model="qwen-max", 
        messages=[
            {"role": "user", "content": f"你是一个重卡专家。根据信息池：{product_info}。初步完成文档。要求：{requirement} {style_constraint}。以标准JSON格式输出P1-P9。"}
        ],
        response_format={"type": "json_object"}
    )
    return completion.choices[0].message.content

def refine_content(raw_json):
    """第二阶段：润色去AI化，鉴定数据逻辑"""
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    
    #内容校对，保证前后数据统一；进一步去AI化；数字化表达
    refine_prompt = f"""
    你现在是首席产品审核官。请对以下重卡产品建议书内容进行“脱水”和“二次校对”：
    1. 鉴定是否胡说：修正逻辑不符的数据，确保P1到P9的前后逻辑一致（如售价与配置匹配，销量与趋势匹配）。
    2. 去AI化：删除“综上所述”、“不仅如此”、“通过...可以...”等学生腔连接词。
    3. 数字化：将模糊描述（如“显著提升”）改为具体的数字化表达。
    4. 保持格式：必须保持JSON结构返回，键名保持为P1到P9。内容长度依然保持在400-600字左右。

    待润色内容：
    {raw_json}
    """

    completion = client.chat.completions.create(
        model="qwen-max", 
        messages=[
            {"role": "system", "content": "你是一个言语刻薄、追求极致客观的数据专家。"},
            {"role": "user", "content": refine_prompt}
        ],
        response_format={"type": "json_object"}
    )
    return completion.choices[0].message.content

def table_gen(p5, p7):
    """提取表格数据占位符"""
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    prompt = f"""
    根据以下信息提取数据。
    1. 关键指标表：关注项、项目、指标。输出 A1, B1, C1 到 A3, B3, C3。
    2. 销量表：2027-2031总量(D1-D5)和陕汽销量(E1-E5)。
    输出必须是标准JSON格式，不要任何解释文字。不用包含表头。
    例如：{{"A1":"油耗","B1":"综合油耗","C1":"35L/100km",...,"D1":"50000","E1":"15000",...}}
    参考信息：{p5} {p7}
    """
    
    completion = client.chat.completions.create(
        model="qwen-plus",
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"}
    )
    return completion.choices[0].message.content

def replace_text_in_table(doc, old_text, new_text):
    replaced = False
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    if old_text == paragraph.text.strip() and not replaced:
                        paragraph.text = str(new_text)
                        replaced = True
                        for run in paragraph.runs:
                            run.font.name = '宋体'
                            run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                            run.font.size = Pt(10.5)
                        break
    return replaced

def replace_text_keep_format(doc, old_text, new_text):
    replaced = False
    for paragraph in doc.paragraphs:
        if old_text in paragraph.text:
            paragraph.text = paragraph.text.replace(old_text, str(new_text))
            replaced = True
            for run in paragraph.runs:
                run.font.name = '宋体'
                run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                run.font.size = Pt(12)
            paragraph.paragraph_format.line_spacing = 1.5
            paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    return replaced

def read_docx_text(file_path):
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
    source_info = read_docx_text("a1源文档.docx")
    if not source_info: exit()

    # 2. 生成正文
    print("--- 正在执行阶段一：初步内容生成 ---")
    raw_content_json = gen(source_info)
    print("第一遍初始内容已经生成。") 
    
    # 3. 润色正文
    print("--- 正在执行阶段二：专家级润色与鉴定 ---")
    refined_json = refine_content(raw_content_json)
    content_dict = json.loads(clean_json_string(refined_json))
    print("润色内容已经生成。")

    # 4. 加载模板并填充
    template_path = "./A1-0060-V2 产品开发建议书.docx"
    doc = Document(template_path)

    print("--- 正在执行阶段三：正文数据填充 ---")
    for i in range(1, 10):
        key = f"P{i}"
        if key in content_dict:
            success = replace_text_keep_format(doc, key, content_dict[key])
            if success:
                print(f"{key}填充完成")
            else:
                print(f"警告：未找到占位符 {key}")

    # 5. 生成并填充表格
    print("--- 正在执行阶段四：表格数据同步 ---")
    table_raw = table_gen(content_dict.get("P5", ""), content_dict.get("P7", ""))
    table_dict = json.loads(clean_json_string(table_raw))

    for key, value in table_dict.items():
        replace_text_in_table(doc, key, value)

    # 6. 扫尾
    output_path = os.path.join(os.getcwd(), "output.docx")
    doc.save(output_path)
    print("\n文档初稿已生成，正在更新目录...")
    
    print(f"任务全部完成！最终文件路径：{output_path}")