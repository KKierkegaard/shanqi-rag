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

def gen_product_content(product_info):
    """第一阶段：初步生成P1-P22内容，负责扩展内容和字数"""
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    
    requirement = """
    P1项目概述：需包含项目背景、市场定位、技术路线、开发目标等综合概述。字数要求：500-700字。
    
    P2项目必要性：必须做该项目的核心理由，包含市场需求、客户价值、技术提升、战略意义等多维度论证。字数要求：600-800字。
    
    P3客户需求分析：详细分析目标客户全生命周期需求，包含购买、使用、维护、升级等各环节具体要求。字数要求：800-1000字。
    
    P4时间节点规划：详细的时间节点安排，包含启动、设计、验证、量产各阶段时间规划。字数要求：300-400字。
    
    P5产品技术参数：完整的产品技术参数规格，包含尺寸、质量、性能等具体指标。字数要求：700-900字。
    
    P6产品可靠性要求：详细的可靠性、耐久性、维护性指标要求。字数要求：400-500字。
    
    P7安全性能要求：全面的安全性能要求，包含主动安全、被动安全等各维度。字数要求：500-600字。
    
    P8舒适性要求：详细的舒适性和人机工程学要求。字数要求：400-500字。
    
    P9环保要求：材料环保、噪声控制、排放标准等具体要求。字数要求：300-400字。
    
    P10性能要求：操作性、动力性能、经济性等具体要求。字数要求：500-600字。
    
    P11适应性要求：机动性、上装适配性、载货量、补能时间等要求。字数要求：400-500字。
    
    P12设计质量要求：外观设计、表面质量、质感等要求。字数要求：300-400字。
    
    P13成本目标：详细的成本控制目标和价值工程要求。字数要求：400-500字。
    
    P14自动驾驶要求：完整的自动驾驶功能和技术要求。字数要求：700-900字。
    
    P15电气功能要求：详细的车载电气和智能化功能要求。字数要求：600-800字。
    
    P16技术方案：详细的技术实施方案，包含各系统技术路线。字数要求：1000-1200字。
    
    P17技术创新点：详细的技术创新点和先进性论证。字数要求：800-1000字。
    
    P18技术路线说明：详细的技术路线和关键总成选型说明。字数要求：700-900字。
    
    P19支持保障：各部门支持保障措施和要求。字数要求：400-500字。
    
    P20风险评估：全面的技术风险评估和应对措施。字数要求：800-1000字。
    
    P21接口要求：详细的接口要求和技术规范。字数要求：500-600字。
    
    P22知识产权目标：专利、论文等知识产权规划。字数要求：300-400字。
    """
    
    style_constraint = """
    写作风格及质量要求：
    1. 模仿技术总监口吻，语言专业严谨，内容充实详实
    2. 严禁使用"综上所述"、"总而言之"、"不难看出"等连接词
    3. 必须有具体的数字、数据、技术参数支撑，避免空泛描述
    4. 逻辑严谨，前后一致，专业术语准确
    5. 每个部分内容必须达到上述字数要求，确保技术深度和完整性
    6. 技术逻辑审查：修正前后逻辑不符的技术参数（如P5尺寸与P11适应性匹配，P14自动驾驶要求与技术方案一致）
    7. 去AI化：删除"综上所述"、"通过...可以实现..."、"不仅如此"等学生腔连接词
    8. 专业化提升：将模糊的技术描述改为具体的工程语言和量化指标
    9. 一致性检查：确保P1-P22的技术术语、数据标准、时间节点前后一致
    10. 精简冗余：删除重复描述，保持技术文档的简洁性和专业性
    11. 保持格式：必须保持JSON结构返回，键名保持为P1到P22
    12. 保持字数：各章节字数基本保持原有要求，确保技术内容完整
    """

    completion = client.chat.completions.create(
        model="qwen-max", 
        messages=[
            {"role": "user", "content": f"""你是一个资深的商用车技术总监。根据以下信息池，完成项目策划书P1-P22的初步内容。
            
{requirement}

{style_constraint}

请确保每个部分内容详实、技术深度足够、数据支撑充分。以标准JSON格式输出P1-P22。

信息池：{product_info}

输出示例：{{"P1":"具体内容","P2":"具体内容",...,"P22":"具体内容"}}"""}
        ],
        response_format={"type": "json_object"},
        temperature=0.3,
        max_tokens=8000
    )
    return completion.choices[0].message.content

def refine_product_content(raw_json):
    """第二阶段：润色去AI化，鉴定技术逻辑"""
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    
    refine_prompt = f"""
    你现在是首席技术审核官。请对以下项目策划书内容进行"技术审查"和"专业润色"：
    
    1. 技术逻辑审查：修正前后逻辑不符的技术参数（如P5尺寸与P11适应性匹配，P14自动驾驶要求与技术方案一致）
    2. 去AI化：删除"综上所述"、"通过...可以实现..."、"不仅如此"等学生腔连接词
    3. 专业化提升：将模糊的技术描述改为具体的工程语言和量化指标
    4. 一致性检查：确保P1-P22的技术术语、数据标准、时间节点前后一致
    5. 精简冗余：删除重复描述，保持技术文档的简洁性和专业性
    6. 保持格式：必须保持JSON结构返回，键名保持为P1到P22
    7. 保持字数：各章节字数基本保持原有要求，确保技术内容完整

    待审核内容：
    {raw_json}
    """

    completion = client.chat.completions.create(
        model="qwen-max", 
        messages=[
            {"role": "system", "content": "你是一个技术严谨、要求苛刻的工程审核专家，对技术文档的准确性和专业性要求极高。"},
            {"role": "user", "content": refine_prompt}
        ],
        response_format={"type": "json_object"},
        temperature=0.1,
        max_tokens=8000
    )
    return completion.choices[0].message.content

def table_gen_risks(p20_content):
    """提取风险表格数据占位符"""
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL)
    
    prompt = f"""
    你是一个严谨的技术文档撰写助手，请根据以下风险评估内容，提取具体的风险点和应对措施。
    
    要求：
    1. 提取至少3个风险点，每个风险点包含：风险条目、潜在影响、对应措施
    2. 以JSON格式输出，键值对格式：'T1': '风险条目1', 'T2': '潜在影响1', 'T3': '对应措施1', 
       'T4': '风险条目2', 'T5': '潜在影响2', 'T6': '对应措施2',
       'T7': '风险条目3', 'T8': '潜在影响3', 'T9': '对应措施3'
    3. 风险点必须是具体的、可执行的，不要空泛描述
    
    风险评估内容：{p20_content}
    """
    
    completion = client.chat.completions.create(
        model="qwen-plus",
        messages=[{"role": "user", "content": prompt}],
        response_format={"type": "json_object"},
        temperature=0.2,
        max_tokens=2000
    )
    return completion.choices[0].message.content

def read_docx_text(file_path):
    """读取Word文档中的所有文字内容"""
    try:
        doc = Document(file_path)
        all_text = []
        
        for paragraph in doc.paragraphs:
            text = paragraph.text.strip()
            if text:
                all_text.append(text)
        
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for paragraph in cell.paragraphs:
                        text = paragraph.text.strip()
                        if text:
                            all_text.append(text)
        
        return ' '.join(all_text)
        
    except Exception as e:
        print(f"读取文档时出现错误: {str(e)}")
        return None

def replace_text_keep_format(doc, old_text, new_text):
    """将文档中匹配的内容替换为新内容，新内容格式设置为宋体小四"""
    replaced = False
    
    for paragraph in doc.paragraphs:
        if old_text in paragraph.text and not replaced:
            print(f"找到要替换的内容: '{old_text}'")
            paragraph.text = paragraph.text.replace(old_text, new_text)
            replaced = True
            
            for run in paragraph.runs:
                run.font.name = '宋体'
                run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                run.font.size = Pt(12)
            paragraph.paragraph_format.line_spacing = 1.5
            paragraph.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            break
    
    return replaced

def replace_text_in_table(doc, old_text, new_text):
    """将文档中表格里的指定内容替换为新内容，设置为宋体五号"""
    replaced = False
    
    # 首先在段落中查找（有些表格内容可能以段落形式存在）
    for paragraph in doc.paragraphs:
        if old_text == paragraph.text.strip() and not replaced:
            paragraph.text = str(new_text)
            replaced = True
            for run in paragraph.runs:
                run.font.name = '宋体'
                run._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
                run.font.size = Pt(10.5)
            break
    
    # 然后在表格中查找
    if not replaced:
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
                    if replaced:
                        break
                if replaced:
                    break
            if replaced:
                break
    
    return replaced


def main():
    # 1. 读取源文档
    print("--- 正在读取源文档 ---")
    product_info = read_docx_text("a2源文档.docx")
    if not product_info:
        print("错误：无法读取源文档")
        return
    
    print(f"源文档读取完成，长度: {len(product_info)} 字符")
    
    # 2. 第一阶段：生成正文
    print("\n--- 正在执行阶段一：初步内容生成 ---")
    raw_content_json = gen_product_content(product_info)
    print(f"第一遍初始内容生成完成，长度: {len(raw_content_json)} 字符")
    
    # 3. 第二阶段：润色正文
    print("\n--- 正在执行阶段二：专家级技术审查与润色 ---")
    refined_json = refine_product_content(raw_content_json)
    print(f"润色内容生成完成，长度: {len(refined_json)} 字符")
    
    try:
        content_dict = json.loads(clean_json_string(refined_json))
        print(f"JSON解析成功，包含 {len(content_dict)} 个键")
        
        # 检查各章节长度
        for key, value in content_dict.items():
            print(f"  {key}: {len(str(value))} 字符")
    except json.JSONDecodeError as e:
        print(f"JSON解析失败: {e}")
        print("尝试使用原始内容...")
        try:
            content_dict = json.loads(clean_json_string(raw_content_json))
        except:
            print("无法解析任何JSON内容，退出。")
            return
    
    # 4. 加载模板文档
    print("\n--- 正在加载模板文档 ---")
    try:
        template_path = r"./A2-0220-CPR3.1.3-V3 项目策划书.docx"
        doc = Document(template_path)
        print(f"模板加载成功: {template_path}")
    except Exception as e:
        print(f"打开文档失败: {e}")
        return
    
    # 5. 替换P1-P22内容
    print("\n--- 正在执行阶段三：正文数据填充 ---")
    for i in range(1, 23):
        key = f"P{i}"
        if key in content_dict:
            success = replace_text_keep_format(doc, key, content_dict[key])
            if success:
                print(f"  ✓ {key} 填充完成")
            else:
                print(f"  ✗ 未找到占位符 {key}")
        else:
            print(f"  ⚠ 生成的JSON中缺少 {key}")
    
    # 6. 生成并替换风险表格内容
    print("\n--- 正在执行阶段四：表格数据同步 ---")
    if "P20" in content_dict:
        table_content = table_gen_risks(content_dict["P20"])
        print(f"表格数据生成完成，长度: {len(table_content)} 字符")
        
        try:
            cleaned_table_content = clean_json_string(table_content)
            table_data = json.loads(cleaned_table_content)
            print(f"表格数据解析成功，包含 {len(table_data)} 个键")
            
            for key, value in table_data.items():
                success = replace_text_in_table(doc, key, str(value))
                if success:
                    print(f"  ✓ 表格项 {key} 填充完成")
                else:
                    print(f"  ✗ 未找到表格占位符 {key}")
        except json.JSONDecodeError as e:
            print(f"表格JSON解析失败: {e}")
            print("表格原始内容:")
            print(table_content)
    else:
        print("⚠ P20内容缺失，跳过表格生成")
    
    # 7. 保存文档
    print("\n--- 正在执行阶段五：文档保存 ---")
    output_path = "output.docx"
    doc.save(output_path)
    print(f"文档已保存至: {output_path}")
    
    
    print(f"\n✅ 任务全部完成！最终文件路径：{output_path}")

if __name__ == "__main__":
    main()