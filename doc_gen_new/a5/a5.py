# -*- coding: utf-8 -*-
import os
import re
import sys
import time
from openpyxl import load_workbook
from openpyxl.styles import Font, Alignment
from openpyxl.utils import get_column_letter

# 获取当前文件所在目录的父目录（即doc_gen目录）
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)

# 将父目录添加到Python路径
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from tools.model_call import ask_model
from tools.reference_loader import build_reference_context, read_uploaded_references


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


def read_docx_text(file_path):
    """
    读取Word文档中的所有文字内容，按“正文段落 + 表格信息”结构输出
    """
    try:
        from docx import Document
        doc = Document(file_path)

        paragraphs = []
        tables = []

        for paragraph in doc.paragraphs:
            text = paragraph.text.strip()
            if text:
                paragraphs.append(text)

        for table in doc.tables:
            table_lines = []
            for row in table.rows:
                row_text = []
                for cell in row.cells:
                    cell_text = cell.text.strip()
                    if cell_text:
                        row_text.append(cell_text)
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

    except FileNotFoundError:
        print(f"错误：找不到文件 '{file_path}'")
        return None
    except Exception as e:
        print(f"读取文档时出现错误: {str(e)}")
        return None


def generate_title(topic: str, source_summary: str, knowledge_text: str = "") -> str:
    """生成A5标题：XXXX整车性能指标(VTS)体系（用户输入主题及生成要求优先）"""
    info_pool = f"""
【用户输入主题及生成要求】
{topic}

【源文档概括摘要】
{source_summary if source_summary else "无"}

{build_reference_context(knowledge_text)}

要求：用户输入主题及生成要求优先，源文档与可选外部参考资料仅作补充参考。
""".strip()

    prompt = f"""
你是整车性能开发专家。请基于信息池生成一个文档标题。

要求：
1. 标题格式必须类似：XXXX整车性能指标(VTS)体系
2. 优先依据用户输入主题及生成要求，不足时再参考源文档和可选外部参考资料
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
    ws["B2"].alignment = Alignment(horizontal="left", vertical="center")

    wb.save(output_xlsx)
    wb.close()


def generate_batch_metrics(topic: str, source_summary: str, knowledge_text_1: str, knowledge_text_2: str,
                           batch_metrics: dict, batch_name: str) -> dict:
    """
    生成一批指标的目标值
    参考源文档摘要和可选外部参考资料；外部参考资料有明确数据则采用；没有外部参考资料或资料未覆盖时，不使用外部参考资料
    batch_metrics: {单元格位置: 指标描述}
    batch_name: 批次名称（用于日志）
    """
    # 构建信息池（与a1.py风格一致）
    info_pool = f"""
【用户输入主题及生成要求】
{topic}

【源文档概括摘要】
{source_summary if source_summary else "无"}

{build_reference_context(knowledge_text_1)}

要求：
1. 文档内容必须围绕用户输入主题及生成要求展开
2. 涉及数据生成时，优先检索上传/选择的外部参考资料，若外部参考资料中有对应数据则直接采用
3. 若没有外部参考资料或资料未覆盖，则不使用外部参考资料，直接根据用户输入主题及生成要求、源文档和模板要求生成
"""

    # 构建指标列表（不带序号，不带列表标记）
    metrics_list = "\n".join([f"{desc}" for desc in batch_metrics.values()])

    prompt = f"""
你是整车性能开发专家。请根据以下信息池，为每个性能指标生成合理的量化目标值。

{info_pool}

【需要生成目标值的指标列表】
{metrics_list}

【严格输出要求】
1. 只输出纯文本，不要任何解释、不要序号、不要代码块、不要Markdown
2. 输出格式：每行一个完整的指标条目，格式为"指标描述（目标值）"
3. 目标值必须写在英文括号()内，不要使用中文括号
4. 如果有单位，单位必须与指标描述中的单位一致
5. 数值类指标要有明确的数值和单位
6. 对于"满足"类指标（如公告、认证、视野要求等），目标值填"满足"
7. 对于"达标"类指标，目标值填"达标"
8. 严格按照输入顺序输出，不要遗漏任何指标
9. 不要输出指标描述本身，只输出"指标描述（目标值）"的完整格式
10. 不要输出任何多余的空行或分隔符

【示例输出】
质量-可靠性-平均故障间隔里程 km（量产阶段）(≥10000)
质量-可靠性-首年度平均单车故障个数（量产阶段）(≤3)
安全-视野-前方视野(满足)
环保-排放-排放标准(国六b)

请严格按照上述格式输出，不要输出任何额外内容。
"""

    print(f"  正在生成 {batch_name}（{len(batch_metrics)}个指标）...")
    response = call_model_text(prompt)
    
    # 解析返回结果
    result = {}
    lines = response.strip().split("\n")
    cell_order = list(batch_metrics.keys())
    
    for i, line in enumerate(lines):
        if i >= len(cell_order):
            break
        line = line.strip()
        if not line:
            continue
        
        # 提取括号内的目标值（支持英文括号，兼容中文括号）
        match = re.search(r'\((.+?)\)$', line)
        if match:
            target_value = match.group(1)
        else:
            # 兼容中文括号
            match_cn = re.search(r'（(.+?)）$', line)
            if match_cn:
                target_value = match_cn.group(1)
            else:
                target_value = line
        
        cell = cell_order[i]
        result[cell] = target_value
        print(f"    解析 {cell}: {target_value}")
    
    # 缺失的用默认值填充
    for cell, desc in batch_metrics.items():
        if cell not in result:
            if "满足" in desc or "认证" in desc:
                result[cell] = "满足"
            elif "达标" in desc:
                result[cell] = "达标"
            elif "寿命" in desc or "里程" in desc:
                result[cell] = "≥100000"
            elif "时间" in desc:
                result[cell] = "≤60"
            elif "噪声" in desc or "噪音" in desc:
                result[cell] = "≤80"
            elif "力N" in desc:
                result[cell] = "≤50"
            elif "角度" in desc:
                result[cell] = "0°～30°"
            else:
                result[cell] = "—"
            print(f"    默认填充 {cell}: {result[cell]}")
    
    return result


def fill_metrics_to_excel(output_xlsx: str, metric_values: dict):
    """将生成的指标目标值填充到Excel模板的对应单元格"""
    wb = load_workbook(output_xlsx)
    ws = wb.active
    
    for cell_pos, value in metric_values.items():
        ws[cell_pos] = value
        ws[cell_pos].font = Font(name="宋体", size=11)
        ws[cell_pos].alignment = Alignment(horizontal="left", vertical="center")
        print(f"  已填充 {cell_pos}: {value}")
    
    wb.save(output_xlsx)
    wb.close()


def main():
    template_file = os.path.join(current_dir, "A5 E1-0870-V2 整车性能目标（VTS）冻结模版.xlsx")
    source_file = os.path.join(current_dir, "a5源文档.docx")
    output_file = os.path.join(current_dir, "A5 E1-0870-V2 整车性能目标（VTS）冻结.xlsx")

    topic = input("请输入文档主题及生成要求: ").strip()
    if not topic:
        raise ValueError("主题及生成要求不能为空")

    # 读取本次上传/选择的外部参考资料（可为空）
    reference_text, reference_instruction = read_uploaded_references()
    knowledge_text_1 = reference_text
    knowledge_text_2 = ""

    # 读取源文档并做摘要（与a1.py逻辑一致）
    source_summary = ""
    if os.path.exists(source_file):
        print("\n正在读取源文档并生成摘要...")
        source_text = read_docx_text(source_file)
        source_summary_prompt = f"""
你是整车性能开发专家，请先对以下源文档做概括摘要。

要求：
1. 只输出纯文本摘要
2. 摘要应简短、客观、适合作为上下文前置摘要
3. 只保留与整车性能指标相关的信息
4. 不要输出代码块、不要加引号

【用户输入主题及生成要求】
{topic}

【源文档信息】
{source_text}
"""
        source_summary = call_model_text(source_summary_prompt)
        print(f"源文档摘要生成完成，长度：{len(source_summary)}字符")
    else:
        print(f"警告：源文档不存在 {source_file}，将基于主题及生成要求和可选外部参考资料生成数据")

    # 1. 生成标题
    print("\n正在生成文档标题...")
    title = generate_title(topic, source_summary, knowledge_text_1 + "\n" + knowledge_text_2)
    print(f"生成标题: {title}")

    # 2. 填充标题到B2
    fill_title_to_b2(template_file, output_file, title)
    print(f"标题已填充到B2")

    # ==================== 定义各批次指标 ====================
    
    # 批次1: H6-H83（原有指标，78个）
    batch1_metrics = {
        "H6": "质量-可靠性-平均故障间隔里程 km（量产阶段）",
        "H7": "质量-可靠性-首年度平均单车故障个数（量产阶段）",
        "H8": "质量-可靠性-1类故障平均间隔里程（MTBF）km（量产阶段）",
        "H9": "质量-可靠性-2类故障平均间隔里程（MTBF）km（量产阶段）",
        "H10": "质量-可靠性-间隔维护保养里程 km",
        "H11": "质量-可靠性-发动机间隔换油里程 km",
        "H12": "质量-可靠性-变速箱间隔换油里程 km",
        "H13": "质量-可靠性-驱动桥间隔换油里程 km",
        "H14": "质量-可靠性-关键零部件可靠性（二类故障首次里程） km",
        "H15": "质量-可靠性-发动机二类故障首次里程 km",
        "H16": "质量-可靠性-变速箱二类故障首次里程 km",
        "H17": "质量-可靠性-驱动桥二类故障首次里程 km",
        "H18": "质量-耐久性-整车设计寿命 km",
        "H19": "质量-耐久性-发动机B10寿命 km",
        "H20": "质量-耐久性-变速箱B10寿命 km",
        "H21": "质量-耐久性-驱动桥B10寿命 km",
        "H22": "质量-维修性-四类故障（轻微故障）维修时间（使用随车工具）min",
        "H23": "质量-维修性-三类故障（一般故障）维修时间（使用随车工具）min",
        "H24": "质量-维修性-二类故障（严重故障）维修时间（在服务站）min",
        "H25": "质量-法规强制项-公告",
        "H26": "质量-法规强制项-产品公告",
        "H27": "质量-法规强制项-环保认证",
        "H28": "质量-法规强制项-3C认证",
        "H29": "质量-法规强制项-节能认证",
        "H30": "安全-制动能力和辅助制动-行车制动（V=60km/h发动机脱开）距离 m（0型试验）",
        "H31": "安全-制动能力和辅助制动-行车制动（V=60km/h发动机脱开）距离 m（Ⅰ型试验）",
        "H32": "安全-制动能力和辅助制动-平均减速度MFDD（V0=30Km/h，车速下降5km/h）m/s^2",
        "H33": "安全-制动能力和辅助制动-48小时气压降 bar",
        "H34": "安全-视野-前方视野",
        "H35": "安全-视野-左/右A柱盲区夹角°",
        "H36": "安全-视野-主后视镜视野",
        "H37": "安全-视野-左/右侧可视区域宽度（眼点后4m）m",
        "H38": "安全-视野-左/右侧可视区域宽度（眼点后30m）m",
        "H39": "安全-视野-广角后视镜视野",
        "H40": "安全-视野-左/右侧可视区域宽度（眼点后1.5m）m",
        "H41": "安全-视野-左/右侧可视区域宽度（眼点后10m）m",
        "H42": "安全-视野-补盲镜视野",
        "H43": "安全-视野-右侧可视区域前/后长度m",
        "H44": "安全-视野-右侧可视区域前/后宽度（眼点前1m/眼点后1.75m）m",
        "H45": "安全-视野-前下视镜视野",
        "H46": "安全-视野-左/右侧可视区域前长度，m",
        "H47": "安全-视野-左/右侧可视区域近车点位置",
        "H48": "安全-视野-点1（X=205，Y=3960)/点2（X=1285，Y=3250) /点3（X=2065，Y=1332)",
        "H49": "安全-视野-通过雨刮刮刷面积可见前下视镜面积",
        "H50": "安全-操纵稳定性-稳态回转性能-整车侧倾度Kφ(侧向加速度0.3g) °",
        "H51": "安全-操纵稳定性-稳态回转性能-转向不足度U(°)/(m/s2)",
        "H52": "安全-操纵稳定性-稳态回转性能-中性转向点的侧向加速度 m/s^2",
        "H53": "安全-操纵稳定性-转向回正性能-横摆角速度残留值△r(3s时) °/s",
        "H54": "安全-操纵稳定性-转向回正性能-横摆角速度总方差Er",
        "H55": "安全-操纵稳定性-转向轻便性-方向盘最大作用力矩 Nm",
        "H56": "安全-操纵稳定性-转向轻便性-方向盘平均摩擦力矩 Nm",
        "H57": "安全-操纵稳定性-原地转向-方向盘最大作用力矩 Nm",
        "H58": "安全-操纵稳定性-原地转向-方向盘平均摩擦力矩 Nm",
        "H59": "安全-碰撞安全性-整车正碰",
        "H60": "安全-碰撞安全性-A柱打击",
        "H61": "安全-碰撞安全性-顶压/测压",
        "H62": "安全-驾驶警告-维修保养提示/智能诊断/安全警告",
        "H63": "安全-行人安全-车辆对安全事故的避免能力",
        "H64": "安全-碰撞兼容性-前下部防护/侧防护",
        "H65": "驾乘环境-车内噪音-怠速车内噪声（暖风关）dB(A)",
        "H66": "驾乘环境-车内噪音-驾驶室隔音量 dB(A)",
        "H67": "驾乘环境-车内噪音-白车身的模态Hz",
        "H68": "驾乘环境-车内噪音-匀速行驶车内噪声（暖风关）dB(A)",
        "H69": "驾乘环境-车内噪音-缓加速驾驶员耳旁噪声 dB(A)",
        "H70": "驾乘环境-舱内环境-驾驶室总成热舒适性:隔热保温时间（环境40℃，车内温度由28℃上升到35℃） min",
        "H71": "驾乘环境-舱内环境-驾驶室总成密封性能:气体泄漏量（内外压差为62.5Pa）CFM",
        "H72": "驾乘环境-舱内环境-空调性能：采暖量(W)(水流量15L/min，气液温差65℃)",
        "H73": "驾乘环境-舱内环境-空调性能：制冷量(W)(环境温度35℃，蒸发器室温度27℃，压缩机转1800r/min)",
        "H74": "驾乘环境-舱内环境-车内空气质量",
        "H75": "驾乘环境-驾驶人机-主驾位空间",
        "H76": "驾乘环境-驾驶人机-主驾位空间-离合踏板中心距离驾驶员中心mm",
        "H77": "驾乘环境-驾驶人机-主驾位空间-制动踏板中心距离驾驶员中心mm",
        "H78": "驾乘环境-驾驶人机-主驾位空间-加速踏板中心距离驾驶员中心mm",
        "H79": "驾乘环境-驾驶人机-主驾位空间-离合踏板至左侧障碍物最小间隙mm",
        "H80": "驾乘环境-驾驶人机-主驾位空间-离合踏板至下护板最小间隙mm",
        "H81": "驾乘环境-驾驶人机-主驾位空间-制动踏板至下护板最小间隙mm",
        "H82": "驾乘环境-驾驶人机-主驾位空间-制动踏板至加速踏板最小间隙mm",
        "H83": "驾乘环境-驾驶人机-主驾位空间-制动踏板至右侧障碍物最小间隙mm",
    }

    # 批次2: H84-H120（主座椅调节、舒适性、方向盘、进出方便性、工作便利性、休息舒适性部分）
    batch2_metrics = {
        "H84": "驾乘环境-驾驶人机-主座椅调节操作方便性",
        "H85": "驾乘环境-驾驶人机-主座椅调节操作方便性-高度调节操作力N",
        "H86": "驾乘环境-驾驶人机-主座椅调节操作方便性-水平调节解锁力N",
        "H87": "驾乘环境-驾驶人机-主座椅调节操作方便性-靠背角度调节操作力N",
        "H88": "驾乘环境-驾驶人机-主座椅舒适性",
        "H89": "驾乘环境-驾驶人机-主座椅舒适性-座椅高度调节量mm",
        "H90": "驾乘环境-驾驶人机-主座椅舒适性-座椅前后调节量mm",
        "H91": "驾乘环境-驾驶人机-主座椅舒适性-座椅靠背调节角度°",
        "H92": "驾乘环境-驾驶人机-主座椅舒适性-座椅坐深调节量mm",
        "H93": "驾乘环境-驾驶人机-主座椅舒适性-坐垫密度kg/m³",
        "H94": "驾乘环境-驾驶人机-主座椅舒适性-靠背密度kg/m³",
        "H95": "驾乘环境-驾驶人机-主座椅舒适性-座垫压陷硬度N",
        "H96": "驾乘环境-驾驶人机-主座椅舒适性-靠背压陷硬度N",
        "H97": "驾乘环境-驾驶人机-主座椅舒适性-泡沫回弹率",
        "H98": "驾乘环境-驾驶人机-主座椅舒适性-压缩50%永久变形率",
        "H99": "驾乘环境-驾驶人机-方向盘的伸缩量mm",
        "H100": "驾乘环境-驾驶人机-方向盘调节角度°",
        "H101": "驾乘环境-驾驶人机-方向盘附属功能开关操作力N",
        "H102": "驾乘环境-驾驶人机-换挡手柄操纵的方便性",
        "H103": "驾乘环境-驾驶人机-翘板开关布置合理性",
        "H104": "驾乘环境-驾驶人机-翘板开关操作舒适性：开关操作力N",
        "H105": "驾乘环境-驾驶人机-多媒体功能",
        "H106": "驾乘环境-进出方便性-车门把手离地高度 mm",
        "H107": "驾乘环境-进出方便性-车门开启角度 °",
        "H108": "驾乘环境-进出方便性-上车踏步高度mm",
        "H109": "驾乘环境-进出方便性-上车踏步级差mm",
        "H110": "驾乘环境-进出方便性-车门的开启（关闭）力N",
        "H111": "驾乘环境-进出方便性-上下车时，上车扶手抓取的方便性",
        "H112": "驾乘环境-工作便利性-烟灰缸和点烟器的使用方便性",
        "H113": "驾乘环境-工作便利性-水杯架的试用方便性",
        "H114": "驾乘环境-工作便利性-侧围眼镜盒使用方便性",
        "H115": "驾乘环境-工作便利性-下卧铺翻起",
        "H116": "驾乘环境-工作便利性-天窗开启的操作方便性:开关操作力N",
        "H117": "驾乘环境-休息舒适性-副驾座的空间",
        "H118": "驾乘环境-休息舒适性-副座椅调节操作方便性",
        "H119": "驾乘环境-休息舒适性-副座椅调节操作方便性-靠背角度调节操作力N",
        "H120": "驾乘环境-休息舒适性-副座椅调节操作方便性-靠背倾角调节范围",
    }

    # 批次3: H121-H158（休息舒适性剩余、行驶舒适性部分）
    batch3_metrics = {
        "H121": "驾乘环境-休息舒适性-副座椅舒适性",
        "H122": "驾乘环境-休息舒适性-副座椅舒适性-坐垫密度kg/m³",
        "H123": "驾乘环境-休息舒适性-副座椅舒适性-靠背密度kg/m³",
        "H124": "驾乘环境-休息舒适性-副座椅舒适性-座垫压陷硬度N",
        "H125": "驾乘环境-休息舒适性-副座椅舒适性-靠背压陷硬度N",
        "H126": "驾乘环境-休息舒适性-副座椅舒适性-泡沫回弹率%",
        "H127": "驾乘环境-休息舒适性-副座椅舒适性-压缩50%永久变形率%",
        "H128": "驾乘环境-休息舒适性-下卧铺空间",
        "H129": "驾乘环境-休息舒适性-下卧铺空间-卧铺宽度mm",
        "H130": "驾乘环境-休息舒适性-下卧铺空间-下卧铺到上卧铺间距mm",
        "H131": "驾乘环境-休息舒适性-下卧铺舒适性",
        "H132": "驾乘环境-休息舒适性-下卧铺舒适性-密度kg/m³",
        "H133": "驾乘环境-休息舒适性-下卧铺舒适性-压陷硬度N",
        "H134": "驾乘环境-休息舒适性-下卧铺舒适性-泡沫回弹率%",
        "H135": "驾乘环境-休息舒适性-下卧铺舒适性-压缩50%永久变形率%",
        "H136": "驾乘环境-休息舒适性-下卧铺下抽屉使用方便性",
        "H137": "驾乘环境-休息舒适性-下卧铺下抽屉使用方便性-抽屉解锁力N",
        "H138": "驾乘环境-休息舒适性-卧铺爬梯使用方便性",
        "H139": "驾乘环境-休息舒适性-上卧铺的空间",
        "H140": "驾乘环境-休息舒适性-上卧铺的空间-上卧铺宽度mm",
        "H141": "驾乘环境-休息舒适性-上卧铺的空间-上卧铺到顶部距离mm",
        "H142": "驾乘环境-休息舒适性-上卧铺的空间-上卧铺翻起角度°",
        "H143": "驾乘环境-行驶舒适性-匀速行驶随机输入平顺性-总加权加速度均方根值（满载） m/s^2",
        "H144": "驾乘环境-行驶舒适性-匀速行驶随机输入平顺性-发动机悬置隔振量 dB",
        "H145": "驾乘环境-行驶舒适性-匀速行驶随机输入平顺性-传动轴静不平衡量 g",
        "H146": "驾乘环境-行驶舒适性-匀速行驶随机输入平顺性-轮胎动平衡量 g.cm",
        "H147": "驾乘环境-行驶舒适性-匀速行驶随机输入平顺性-悬架系统偏频 Hz",
        "H148": "驾乘环境-行驶舒适性-匀速行驶随机输入平顺性-悬架系统振动通过率",
        "H149": "驾乘环境-行驶舒适性-匀速行驶随机输入平顺性-驾驶室悬置振动通过率",
        "H150": "驾乘环境-行驶舒适性-匀速行驶随机输入平顺性-座椅的Z向有效幅值传递率",
        "H151": "驾乘环境-行驶舒适性-匀速行驶随机输入平顺性-座椅的Z向模态 Hz",
        "H152": "驾乘环境-行驶舒适性-匀速行驶随机输入平顺性-后视镜模态 Hz",
        "H153": "驾乘环境-行驶舒适性-匀速行驶随机输入平顺性-转向系统模态 Hz",
        "H154": "驾乘环境-行驶舒适性-匀速行驶随机输入平顺性-车架一阶扭转模态 Hz",
        "H155": "驾乘环境-行驶舒适性-后视镜处的振动",
        "H156": "驾乘环境-行驶舒适性-后视镜处的振动-空载怠速后视镜振动g",
        "H157": "驾乘环境-行驶舒适性-后视镜处的振动-空载缓加速后视镜振动g",
        "H158": "驾乘环境-行驶舒适性-后视镜处的振动-80km/h匀速后视镜振动g",
    }

    # 批次4: H159-H200（行驶舒适性剩余、环保、驾驶性能动力性/经济性部分）
    batch4_metrics = {
        "H159": "驾乘环境-行驶舒适性-换挡杆处的振动g",
        "H160": "驾乘环境-行驶舒适性-换挡杆处的振动g-空载怠速换挡杆振动g",
        "H161": "驾乘环境-行驶舒适性-换挡杆处的振动g-空载缓加速换挡杆振动g",
        "H162": "驾乘环境-行驶舒适性-换挡杆处的振动g-80km/h匀速换挡杆振动g",
        "H163": "驾乘环境-行驶舒适性-方向盘处的振动g",
        "H164": "驾乘环境-行驶舒适性-方向盘处的振动g-空载怠速方向盘振动g",
        "H165": "驾乘环境-行驶舒适性-方向盘处的振动g-空载缓加速方向盘振动g",
        "H166": "驾乘环境-行驶舒适性-方向盘处的振动g-80km/h匀速方向盘振动g",
        "H167": "驾乘环境-行驶舒适性-座椅导轨处的振动",
        "H168": "驾乘环境-行驶舒适性-座椅导轨处的振动-空载怠速座椅导轨振动g",
        "H169": "驾乘环境-行驶舒适性-座椅导轨处的振动-空载怠速车架上的振动g",
        "H170": "驾乘环境-行驶舒适性-座椅导轨处的振动-空载怠速发动机悬置隔振量 dB",
        "H171": "驾乘环境-行驶舒适性-座椅导轨处的振动-空载缓加速座椅导轨振动g",
        "H172": "驾乘环境-行驶舒适性-座椅导轨处的振动-80km/h匀速座椅导轨振动g",
        "H173": "驾乘环境-行驶舒适性-座椅导轨处的振动-熄火时座椅导轨的振动",
        "H174": "环保-车外噪音-加速行驶车外噪声 dB(A)",
        "H175": "环保-车外噪音-发动机定置1m噪音 dB(A)",
        "H176": "环保-车外噪音-风扇噪声 dB(A)",
        "H177": "环保-车外噪音-进气口噪声 dB(A)",
        "H178": "环保-车外噪音-消音器的插入损失 dB",
        "H179": "环保-车外噪音-排气管口噪声 dB(A)",
        "H180": "环保-车外噪音-变速器噪声（1m前进挡） dB(A)",
        "H181": "环保-车外噪音-驱动桥噪声 dB(A)",
        "H182": "环保-车外噪音-轮胎噪声 dB(A) 导向轮/驱动轮",
        "H183": "环保-车外噪音-动力附件隔音量 dB(A)",
        "H184": "环保-排放-排放标准",
        "H185": "环保-材料环保-禁用物质含量",
        "H186": "环保-材料环保-回收利用率",
        "H187": "驾驶性能-动力性-常用车速（满载）km/h",
        "H188": "驾驶性能-动力性-最大爬坡度（满载）",
        "H189": "驾驶性能-动力性-3-5%坡道最高车速（满载）km/h",
        "H190": "驾驶性能-动力性-最高档加速时间（满载） s",
        "H191": "驾驶性能-动力性-起步连续换档加速时间（满载） s",
        "H192": "驾驶性能-经济性-百公里尿素消耗 L",
        "H193": "驾驶性能-经济性-匀速行驶百公里燃油消耗 L",
        "H194": "驾驶性能-经济性-匀速行驶百公里电耗kWh",
        "H195": "驾驶性能-经济性-发动机最低燃油消耗率 g/kW·h",
        "H196": "驾驶性能-经济性-电机效率",
        "H197": "驾驶性能-经济性-变速器传动效率",
        "H198": "驾驶性能-经济性-驱动桥传动效率",
        "H199": "驾驶性能-经济性-轮胎滚动阻力系数",
        "H200": "驾驶性能-经济性-散热器最大允许水阻 kPa",
    }

    # 批次5: H201-H239（驾驶性能剩余、运输效率）
    batch5_metrics = {
        "H201": "驾驶性能-经济性-中冷器最大允许气阻 kPa",
        "H202": "驾驶性能-经济性-中冷后进气温升降≤30℃",
        "H203": "驾驶性能-经济性-排气系统阻力 kPa",
        "H204": "驾驶性能-经济性-进气系统阻力 kPa",
        "H205": "驾驶性能-经济性-迎风面积 m^2",
        "H206": "驾驶性能-经济性-风阻系数",
        "H207": "驾驶性能-操作性-离合器踏板力及行程 N/mm",
        "H208": "驾驶性能-操作性-加速踏板力及行程 N/mm（踏板面中心点）",
        "H209": "驾驶性能-操作性-制动踏板力及行程 N/mm",
        "H210": "驾驶性能-操作性-选换挡力及行程 N/mm",
        "H211": "运输效率-物流",
        "H212": "运输效率-装卸方便性-鞍座离地高度（空载） mm",
        "H213": "运输效率-装货量-车货总重常用状态 kg",
        "H214": "运输效率-装货量-底盘自重（30L燃油，无人乘坐，国V）",
        "H215": "运输效率-货物保护",
        "H216": "运输效率-机动性-最小转弯通道圆直径 m",
        "H217": "运输效率-机动性-最大转角 °",
        "H218": "运输效率-机动性-轴距 mm",
        "H219": "运输效率-机动性-整车前悬 mm",
        "H220": "运输效率-机动性-最小转弯直径 m",
        "H221": "运输效率-机动性-接近角 °",
        "H222": "运输效率-机动性-保险杠离地间隙 mm",
        "H223": "运输效率-机动性-前下部防护离地间隙 mm",
        "H224": "运输效率-机动性-散热器离地间隙 m",
        "H225": "运输效率-机动性-离去角°-车架后悬 mm",
        "H226": "运输效率-机动性-离去角°-后桥横向稳定杆离地间隙 mm",
        "H227": "运输效率-机动性-最小离地间隙（满载） mm",
        "H228": "运输效率-机动性-前轴工字梁离地间隙 mm",
        "H229": "运输效率-机动性-转向横拉杆离地间隙 mm",
        "H230": "运输效率-机动性-后桥桥包离地间隙 mm",
        "H231": "运输效率-机动性-后桥横向稳定杆离地间隙 mm",
        "H232": "运输效率-机动性-后处理离地间隙 mm",
        "H233": "运输效率-机动性-油箱箱体离地间隙 mm",
        "H234": "运输效率-机动性-储气筒离地间隙mm",
        "H235": "运输效率-机动性-尿素箱离地间隙 mm",
        "H236": "运输效率-机动性-纵向通过半径 mm",
        "H237": "运输效率-机动性-横向通过半径 mm",
        "H238": "运输效率-上装相配性-前回转半径 mm",
        "H239": "运输效率-上装相配性-后回转半径 mm",
    }

    # 批次6: H262-H273（智能网联）
    batch6_metrics = {
        "H262": "智能网联-感知与视野-传感器识别精度",
        "H263": "智能网联-行驶规划-定位精度",
        "H264": "智能网联-车辆控制执行-最大横向加速度",
        "H265": "智能网联-车辆控制执行-最大减速度（非紧急制动）",
        "H266": "智能网联-通讯与网络-队列行驶跟车安全距离（70km/h）",
        "H267": "智能网联-通讯与网络-队列行驶系统运行频率",
        "H268": "智能网联-通讯与网络-平台算力",
        "H269": "智能网联-通讯与网络-通讯速率",
        "H270": "智能网联-通讯与网络-升级成功率",
        "H271": "智能网联-功能安全与预期功能安全-功能安全",
        "H272": "智能网联-功能安全与预期功能安全-预期功能安全",
        "H273": "智能网联-网联信息安全-整车信息安全",
    }

    # ==================== 分批调用模型 ====================
    
    all_metric_values = {}
    
    batches = [
        (batch1_metrics, "批次1 (H6-H83)"),
        (batch2_metrics, "批次2 (H84-H120)"),
        (batch3_metrics, "批次3 (H121-H158)"),
        (batch4_metrics, "批次4 (H159-H200)"),
        (batch5_metrics, "批次5 (H201-H239)"),
        (batch6_metrics, "批次6 (H262-H273)"),
    ]
    
    print("\n正在分批次生成性能指标目标值...")
    
    for batch_metrics, batch_name in batches:
        print(f"\n{batch_name}")
        batch_results = generate_batch_metrics(
            topic, source_summary, knowledge_text_1, knowledge_text_2,
            batch_metrics, batch_name
        )
        all_metric_values.update(batch_results)
        print(f"  {batch_name} 完成，生成 {len(batch_results)} 个指标")
        time.sleep(1)  # 避免请求过于频繁
    
    print(f"\n共生成 {len(all_metric_values)} 个指标目标值")

    # 填充指标到对应单元格
    print("\n正在填充指标到Excel...")
    fill_metrics_to_excel(output_file, all_metric_values)
    
    print(f"\n✅ 文件已生成: {output_file}")


if __name__ == "__main__":
    main()
