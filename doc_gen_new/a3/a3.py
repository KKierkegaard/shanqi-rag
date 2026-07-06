import os
import openpyxl
from openpyxl.styles import Font, Alignment
from openai import OpenAI
import sys
# 获取当前文件所在目录的父目录（即doc_gen目录）
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)

# 将父目录添加到Python路径
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from tools.model_call import ask_model
from tools.reference_loader import build_reference_context, read_uploaded_references


def read_docx_text(file_path):
    """读取Word文档中的正文与表格内容"""
    try:
        from docx import Document
        doc = Document(file_path)
        paragraphs = []
        tables = []
        for para in doc.paragraphs:
            if para.text.strip():
                paragraphs.append(para.text.strip())
        for table in doc.tables:
            table_lines = []
            for row in table.rows:
                row_text = []
                for cell in row.cells:
                    if cell.text.strip():
                        row_text.append(cell.text.strip())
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
        return result
    except Exception as e:
        print(f"读取失败: {e}")
        return ""


def read_docx_summary(file_path, topic):
    """先对源文档做概括摘要"""
    source_text = read_docx_text(file_path)
    prompt = f"""
你是资深产品规划与工程文档撰写专家，请先对以下源文档做概括摘要。

要求：
1. 只输出纯文本摘要
2. 摘要应简短、客观、适合作为上下文前置摘要
3. 只保留与产品质量目标、客户需求、配置、性能相关的信息
4. 不要输出代码块、不要加引号

【用户输入主题及生成要求】
{topic}

【源文档信息】
{source_text}
"""
    return ask_model(prompt)


def main():
    # 文件路径
    excel_file = "A3-0250-V2 初版质量目标模版.xlsx"
    source_file = "a3源文档.docx"

    # 读取源文档
    topic = input("请输入文档主题及生成要求: ").strip()
    if not topic:
        raise ValueError("主题及生成要求不能为空")

    source_summary = read_docx_summary(source_file, topic)
    source_content = read_docx_text(source_file)
    reference_text, reference_instruction = read_uploaded_references()
    reference_context = build_reference_context(reference_text)
    print(f"读取源文档摘要完成，长度: {len(source_summary)} 字符")

    # 加载Excel
    wb = openpyxl.load_workbook(excel_file)

    # 找到目标工作表（假设是第一个）
    sheet = wb.active
    print(f"当前工作表: {sheet.title}")

    # 生成P1内容
    p1_prompt = """你是一名质量战略专家。根据源文档，撰写产品质量的宏观期望：
    1. 基于市场定位、产品定位、竞争策略和公司战略
    2. 阐明产品在质量方面的宏观期望
    3. 体现国际一流水平、市场领导地位
    4. 100-150字，简洁有力
    示例：具备国际一流重卡水平，成为国内市场的领导者，成为国内主流产品。"""

    print("\n生成P1内容...")
    full_prompt = f"{p1_prompt}\n\n【用户输入主题及生成要求（优先）】\n{topic}\n\n要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守。\n\n【源文档概括摘要】\n{source_summary}\n\n【源文档原文】\n{source_content[:1500]}\n\n{reference_context}"
    p1_content = ask_model(full_prompt)
    if not p1_content:
        p1_content = "具备国际一流重卡水平，成为国内市场的领导者，打造行业标杆产品。"

    print(f"P1: {p1_content[:50]}...")

    # 生成P2内容
    p2_prompt = """你是一名客户需求专家。用客户语言撰写产品质量的具体需求：
    1. 使用客户容易理解的语言，简洁易懂
    2. 逐项表述，使用1. 2. 3. 这样的编号
    3. 包括5-6个具体需求点
    4. 涵盖性能、可靠性、质量、外观、维修等方面
    5. 每个点简短有力
    格式示例：
    具体体现在：
    1.核心性能竞争优势明显；
    2.产品高可靠性，低故障率；
    3.过程能力稳定，一致性质量能力高；
    4.外观质量优异；
    5.好维修，维修成本低。
    不要加粗，段落之间不要空行.
    """

    print("\n生成P2内容...")
    full_prompt = f"{p2_prompt}\n\n【用户输入主题及生成要求（优先）】\n{topic}\n\n要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守。\n\n【源文档概括摘要】\n{source_summary}\n\n【源文档原文】\n{source_content[:1500]}\n\n{reference_context}"
    p2_content = ask_model(full_prompt)
    if not p2_content:
        p2_content = """具体体现在：\n1.核心性能竞争优势明显；\n2.产品高可靠性，低故障率；\n3.过程能力稳定，一致性质量能力高；\n4.外观质量优异；\n5.好维修，维修成本低。"""

    print(f"P2预览: {p2_content[:50]}...")

    # 替换单元格内容
    sheet['A4'].value = p1_content
    sheet['A4'].font = Font(name='宋体', size=20)
    sheet['A4'].alignment = Alignment(wrap_text=True, vertical='top')

    sheet['A6'].value = p2_content
    sheet['A6'].font = Font(name='宋体', size=20)
    sheet['A6'].alignment = Alignment(wrap_text=True, vertical='top')

    # 调整列宽
    sheet.column_dimensions['A'].width = 60

    # 保存文件
    output_file = "A3-0250-V2 初版质量目标.xlsx"
    wb.save(output_file)
    print(f"\n✅ Excel文件已保存: {output_file}")

if __name__ == "__main__":
    main()
