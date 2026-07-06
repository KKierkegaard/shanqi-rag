# -*- coding: utf-8 -*-
import os
import re
import sys
from openpyxl import load_workbook
from openpyxl.styles import Font

# 获取当前文件所在目录的父目录（即doc_gen目录）
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)

# 将父目录添加到Python路径
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from tools.model_call import ask_model


def clean_plain_text(text: str) -> str:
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


def read_source_text(xlsx_path: str) -> str:
    """读取源xlsx文本，用于补充信息池"""
    wb = load_workbook(xlsx_path, data_only=True)
    parts = []
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            row_text = [str(v).strip() for v in row if v is not None and str(v).strip()]
            if row_text:
                parts.append(" | ".join(row_text))
    wb.close()
    return "\n".join(parts)


def generate_title(topic: str, source_text: str, knowledge_text: str = "") -> str:
    """生成A5标题：XXXX整车性能指标(VTS)体系（主题优先）"""
    info_pool = f"""
【主题】
{topic}

【通用知识库】
{knowledge_text}

【源文档信息】
{source_text}

要求：主题优先，源文档与知识库仅作补充参考。
""".strip()

    prompt = f"""
你是整车性能开发专家。请基于信息池生成一个文档标题。

要求：
1. 标题格式必须类似：XXXX整车性能指标(VTS)体系
2. 优先依据用户主题，不足时再参考源文档和知识库
3. 标题简洁专业，不超过28字
4. 只输出纯文本标题，不要引号，不要代码块，不要解释

信息池：
{info_pool}
""".strip()

    title = call_model_text(prompt)
    if not title or "整车性能指标(VTS)体系" not in title:
        title = f"{topic}整车性能指标(VTS)体系"

    return title


def fill_title_to_b2(template_xlsx: str, output_xlsx: str, title: str):
    """将B2中的T替换为标题，并设置宋体20加粗"""
    wb = load_workbook(template_xlsx)
    ws = wb.active

    old_val = ws["B2"].value
    old_text = "" if old_val is None else str(old_val)

    if "T" in old_text:
        ws["B2"] = old_text.replace("T", title, 1)
    else:
        ws["B2"] = title

    ws["B2"].font = Font(name="宋体", size=20, bold=True)

    wb.save(output_xlsx)
    wb.close()


def main():
    template_file = os.path.join(current_dir, "A5 E1-0870-V2 整车性能目标（VTS）冻结模版.xlsx")
    source_file = os.path.join(current_dir, "a5源文档.docx")
    output_file = os.path.join(current_dir, "A5 E1-0870-V2 整车性能目标（VTS）冻结.xlsx")
    knowledge_file_1 = os.path.join(parent_dir, "LNG及新能源重卡知识库.md")
    knowledge_file_2 = os.path.join(parent_dir, "燃油重卡知识库.md")

    topic = input("请输入文档主题: ").strip()
    if not topic:
        raise ValueError("主题不能为空")

    knowledge_text_1 = ""
    knowledge_text_2 = ""
    if os.path.exists(knowledge_file_1):
        with open(knowledge_file_1, "r", encoding="utf-8") as f:
            knowledge_text_1 = f.read().strip()
    if os.path.exists(knowledge_file_2):
        with open(knowledge_file_2, "r", encoding="utf-8") as f:
            knowledge_text_2 = f.read().strip()

    source_text = ""
    if os.path.exists(source_file):
        # 复用xlsx读取逻辑并不适配docx，这里只做存在性兼容，不改变主流程
        source_text = f"源文档：{os.path.basename(source_file)}"

    combined_knowledge = "\n\n".join([x for x in [knowledge_text_1, knowledge_text_2] if x])
    title = generate_title(topic, source_text, combined_knowledge)
    print(f"生成标题: {title}")

    fill_title_to_b2(template_file, output_file, title)
    print(f"已生成文件: {output_file}")


if __name__ == "__main__":
    main()
