# -*- coding: utf-8 -*-
import os
import re
import sys
from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn
from openai import OpenAI

# 获取当前文件所在目录的父目录（即doc_gen目录）
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)

# 将父目录添加到Python路径
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)

from tools.model_call import ask_model
from tools.reference_loader import build_reference_context, read_uploaded_references


def read_docx_text(file_path):
    """读取Word文档内容"""
    try:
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
你是产品设计文档助手，请先对以下源文档做概括摘要。

要求：
1. 只输出纯文本摘要
2. 摘要应简短、客观、适合作为上下文前置摘要
3. 只保留与项目背景、设计要求、车型配置、关键变化点相关的信息
4. 不要输出代码块、不要加引号

【用户输入主题及生成要求】
{topic}

【源文档信息】
{source_text}
"""
    return ask_model(prompt)


def set_cell_font(paragraph, font_name='宋体', font_size=10, is_bold=False):
    """设置单元格字体样式"""
    for run in paragraph.runs:
        run.font.name = font_name
        run._element.rPr.rFonts.set(qn('w:eastAsia'), font_name)
        run.font.size = Pt(font_size)
        run.font.bold = is_bold


def clean_plain_text(text: str) -> str:
    """清理模型输出，确保纯文本"""
    if text is None:
        return ""
    t = str(text).strip()
    if t.startswith('"') and t.endswith('"') and len(t) >= 2:
        t = t[1:-1].strip()
    if t.startswith("'") and t.endswith("'") and len(t) >= 2:
        t = t[1:-1].strip()
    return t


def generate_doc_title(topic: str, source_text: str, source_summary: str, knowledge_text_1: str, knowledge_text_2: str) -> str:
    """生成文档标题，格式类似：XXX设计任务联系单（用户输入主题及生成要求优先）"""
    requirement = "根据输入主题及生成要求和源文档信息，生成一个文档标题，格式必须类似‘XXX设计任务联系单’，仅输出标题本身。"
    info_pool = f"""
【用户输入主题及生成要求（优先）】
{topic}

【源文档概括摘要】
{source_summary}

【源文档原文】
{source_text}

{build_reference_context(knowledge_text_1)}

要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。
""".strip()
    prompt = (
        "你是产品设计文档助手。"
        f"要求：{requirement}"
        f"{info_pool}"
        "输出要求：只输出纯文本，不要加引号，不要输出代码块，不要解释。"
    )
    title = clean_plain_text(ask_model(prompt))

    if not title or "设计任务联系单" not in title:
        title = f"{topic}设计任务联系单"
    return title


def replace_first_t_placeholder(doc: Document, new_title: str):
    """替换文档中第一个'Ti'占位符（支持跨run拆分）"""
    for p in doc.paragraphs:
        full_text = ''.join(run.text for run in p.runs)
        idx = full_text.find("Ti")
        if idx != -1:
            remaining = 0
            replaced = False
            for run in p.runs:
                run_len = len(run.text)
                start = remaining
                end = remaining + run_len

                if start <= idx < end:
                    local_idx = idx - start
                    if local_idx + 2 <= run_len:
                        run.text = run.text[:local_idx] + new_title + run.text[local_idx + 2:]
                        replaced = True
                        break
                    else:
                        run.text = run.text[:local_idx] + new_title
                        replaced = True
                elif replaced:
                    i_pos = run.text.find('i')
                    if i_pos != -1:
                        run.text = run.text[:i_pos] + run.text[i_pos + 1:]
                    break

                remaining = end

            if replaced:
                return True

    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    full_text = ''.join(run.text for run in p.runs)
                    idx = full_text.find("Ti")
                    if idx != -1:
                        p.text = full_text.replace("Ti", new_title, 1)
                        return True

    return False


def main():
    template_file = os.path.join(current_dir, "A4-0460-CPR3.1.10-V2 设计任务联系单模版.docx")
    source_file = os.path.join(current_dir, "a4源文档.docx")
    output_file = os.path.join(current_dir, "A4-0460-CPR3.1.10-V2 设计任务联系单.docx")

    topic = input("请输入文档主题及生成要求: ").strip()
    if not topic:
        raise ValueError("主题及生成要求不能为空。")

    source_text = read_docx_text(source_file)
    source_summary = read_docx_summary(source_file, topic)
    reference_text, reference_instruction = read_uploaded_references()
    reference_context = build_reference_context(reference_text)
    knowledge_text_1 = reference_text
    knowledge_text_2 = ""

    product_info = f"用户输入主题及生成要求：{topic}.文档内容写作要围绕用户输入主题及生成要求。如果用户输入主题及生成要求与背景或示例不一致，以用户输入主题及生成要求为主。\n\n【源文档概括摘要】\n{source_summary}\n\n【源文档原文】\n{source_text}\n\n{reference_context}\n\n要求：用户输入中可能同时包含文档主题和具体生成要求，生成文档时必须同时参考并遵守；文档内容必须围绕用户输入主题及生成要求展开；没有外部参考资料或资料未覆盖时，不使用外部参考资料，直接根据用户输入主题及生成要求、源文档摘要、源文档原文和模板要求生成。"

    requirement = "根据源文档信息，撰写一段项目开发的背景和输入描述，字数300-500字，专业客观，直接描述项目开发的背景、输入条件、技术背景和市场背景。一段话前空两格，段落之间不要空行。"
    style_constraint = """
    写作风格要求：
    1. 严禁使用"综上所述"、"总之"等连接词
    2. 直接进入主题，不要开场白
    3. 专业、客观、简洁明了
    """
    prompt = f"你是产品设计专家。{style_constraint}要求：{requirement}信息池：{product_info}"
    background_content = ask_model(prompt)
    print(f"生成的任务背景: {background_content}...")

    requirement = '''根据源文档信息，1、写明主要开发项目内容、设计要求；
    2、提供参考基础明细/计试/订单、VPM地址、骨架行号等；
    3、写明反馈时间要求等;
    一段话前空两格，这个长度："    "，段落之间不要空行。具体要求和示例如下，参考这个格式，也需要标号，每一点都要换行空格写：
    1.总体描述车型开发的一级指标。（说明：与立项保持一致）
    2.描述新车型整体配置状态及主要变化点：如：该车型为**平台 **驱动形式 **版**车型，该平台全新匹配**发动机，开发**配置，体现**技术方案，需各系统匹配设计开发，主要变化点如下：L5000驾驶室相比L3000驾驶室主要变化点：1)外饰件：保险杠、上车踏板、翼子板新开发，后视镜沿用M3000S；2)内饰件：仪表台、A柱内饰板、门内护板及高架箱沿用M3000S，换挡护罩新开发；3)驾驶室定位：统一为460+50mm……
    3.整车设计坐标原点定义：如：X0平面：前轴中心线平面（即前轴中心线）；Y0平面：车辆纵向中心平面；Z0平面：车辆纵梁下翼面。VPM数模搭建及管线路整改的设计要求：VPM模型必须完整准确（包括标准件、管线等细节），行号符合标准要求；
    4.参考基础明细：DH98***,B.5（带版本号），VPM数模地址：DH98***（说明：该地址应与计划储备DH号保持一致），车架行号：1600；骨架行号：0001；下防护：2900；前端附件：3150；管梁：1601；盆梁：1602；
    5.请各分组于**月**日之前完成VPM数模搭建（说明：VPM数模搭建完成日期一般应在联系单下发5日内完成），**月**日之前在E3-1310-整车零部件2D图样交付物中反馈标配及选配DC变化，及专用件清单（A及以上），各分组注意反馈车架孔位。
    6.驾驶室部分变化项请车身反馈驾驶室DH加减，不允许在驾驶室DH基础上反馈明细加减；电器、制动等系统同一分组号明细数量控制在10个以内；
    '''
    style_constraint = """
    写作风格要求：
    1. 严禁使用"综上所述"、"总之"等连接词
    2. 直接进入主题，不要开场白
    3. 专业、客观、简洁明了
    """
    prompt = f"""你是产品设计专家。{style_constraint}要求：{requirement}信息池：{product_info}"""
    design_requirements = ask_model(prompt)
    print(f"生成的设计需求: {design_requirements}...")

    requirement = """根据源文档信息，撰写一段车型配置及总布置，参考：
车型配置：SX11899K501/L5000短款高顶双卧驾驶室不带顶导流罩/WP6H245E61/8JS95E-铁壳-无取力器/4.8T鼓式制动前轴/8.7TMAN单级减速桥-3.7//870×220（单6）/400L铝合金油箱/275/80R22.5真空胎/国产转向机/国产四通道ABS/105Ah免维护蓄电池/前后少片簧（3/3+3）/电动摇窗机/电动翻转/电控自动恒温空调/中控锁（带遥控钥匙）/多功能方向盘（带定速巡航）/天行健智行版/10寸智能网联屏/5寸彩色液晶仪表/空气主座椅（带扶手）
一段话前空两格："    "，段落之间不要空行。不要任何加粗。涉及准确数据的部分，优先从信息池中提取，不要编造数据。如果信息池中没有明确数据，可以基于用户输入主题及生成要求、源文档和模板要求进行保守推断。"""
    
    style_constraint = """
    写作风格要求：
    1. 严禁使用"综上所述"、"总之"等连接词
    2. 直接进入主题，不要开场白
    3. 专业、客观、简洁明了
    """
    prompt = f"""你是产品设计专家。{style_constraint}要求：{requirement}信息池：{product_info}"""
    car_background = ask_model(prompt)
    print(f"生成的车辆配置: {car_background}...")

    requirement = """根据源文档信息，撰写基本配置段落。说明：对主要配置、相对基础明细变化项、性能指标等进行明确具体配置描述。示例如下，参考这个格式和内容写：
1、驾驶室：（驾驶室类型、导流罩配置、驾驶室悬置类型、驾驶室定位、后视镜、座椅、翻转、遮阳罩、空调、天行健、装饰标牌、发动机燃料类型、马力、变速器操纵类型等与驾驶室相关配置；必要的法规体现项）
（1）驾驶室：L5000短款高顶双卧驾驶室（9）不带顶导流罩，金属顶盖
（2）驾驶室悬置：四点液压悬置；定位：460+50mm；
（3）前面罩：前面罩格栅重新造型，增加镀铬亮条，
（4）保险杠：非金属整体式宽体保险杠，保险杠骨架注意匹配M6000大灯、注意校核前端附件安装位置匹配；
（5）上车踏板：非集成式上车踏板，上车踏板固定支架注意校核前端附件、前下防护、转向，右侧上车踏板注意与空滤器总成套装，上车踏板注意校核与进气扁管布置间隙≥10mm；
（6）翼子板：翼子板增加轮眉注意校核与轮胎包络布置间隙，右前驾驶室翼子板注意与上车踏板固定支架套装；
（7）后视镜：电动电加热杆式后视镜，沿用M3000S后视镜，取消内后视镜；
（8）仪表台、A柱内饰板、门内护板、高架箱：沿用M3000S仪表台、A柱内饰板、门内护板及高架箱，注意校核换挡操纵人机及中间通道通过性；
（9）换挡护罩、驾驶室地板：换挡护罩增加水杯垫，注意校核换挡操纵系统布置，驾驶室地板注意匹配换挡操纵系统开孔边界；
（10）卧铺：EPP卧铺，下卧铺宽度保持不变，上卧铺宽度大于500mm；
（11）座椅：空气主座椅，带扶手，体现质感提升，
（12）翻转：电动翻转；
（13）喷淋壶、气喇叭：喷淋壶左置、气喇叭右置；
（14）遮阳罩：M3000遮阳罩；
（15）空调：电控自动恒温空调，沿用M3000S；
（16）天行健、显示屏：智行版BD车载终端，10寸智能网联屏，沿用X5000；
（17）中控锁：中控门锁，1把遥控钥匙和1把机械钥匙，四锁合一；
（18）灯具：LED大灯，沿用M6000，LED日间行车灯；
（19）装饰标牌：驾驶室侧围套色方案注意匹配L5000驾驶室，体现“绿通版”车贴，体现“国六”标牌；驾驶室顶部体现“陕汽德龙”字样；
（20）防腐蚀及减震：无阻尼板；
（21）其它：注意取消A柱左右两侧高音扬声器，取消点烟器，换挡护罩后增加USB接口，卧铺后围预留翘板开关、增加USB接口、取消驾驶室后窗窗帘、优化止回流板，取消防虫网, 取消千斤顶支架；
2、发动机：（发动机型号、燃料类型、排放标准、后处理类型、风扇类型、飞轮壳配置、电控系统及版本、是否带VCU、通讯速率等）（发动机定位、发动机悬置类型）
（1）发动机型号：WP6H245E61，国六排放，箱式后处理，电控硅油风扇，燃油快插，2号铸铝飞轮壳，注意电器通讯速率升级为500k、右组合开关采用LIN通讯形式；
（2）发动机定位：38.6/2°30/598，铸铝楔形悬置，车架厚度为6mm，注意校核发动机悬置安装；
（3）法规体现项：OBD远程排放管理车载终端；
3、变速器：（变速器型号、壳体类型、缓速器配置、取力器配置、离合器操纵形式、变速器长度等）（变速器操纵方式）
（1）变速器型号：8JS95E-C-铁壳-无取力器，二号壳，双杆单H，底推式无吊耳，150端面齿，变速器长度755.3；
（2）变速器操纵方式：软轴操纵，注意换挡操纵机构后移，双杆左置；
4、进气系统：（进气系统形式、空滤器类型、安装位置）
（1）进气系统形式：前置进气，安装位置：车架右纵梁前轴中心线前500+100mm
5、排气及尿素系统：（排放标准、排气系统布置形式、消声器结构、安装位置）（尿素箱容积、安装位置）
（1）排气系统布置形式：箱式后处理，安装位置：右纵梁前轴中心线后1100+350mm；
（2）尿素箱形式：采用20L尿素箱，安装位置：右纵梁前轴中心线后2525+190mm，四锁合一；
（3）法规体现项：排气口不得朝向车身右侧和正下方且便于检测；
（4）降本、降重体现项：排气管材质由不锈钢更改为碳钢；
6、冷却系统：（风扇尺寸、风扇类型、冷却系统散热器规格、冷却能力要求、保险杠类型、是否带水箱保护珊）
（1）加宽冷却模块，注意宽体保险杠、前面罩重新造型后散热面积变化，校核冷却能力；
7、转向系统（转向机配置、转向油罐布置、方向盘配置）：
（1）国产转向机，多功能方向盘；
（2）搭建前轴转向的轮胎包络数模，轮胎包络按275/80R22.5内轮最大转角44°搭建，参考前悬架满载轮心高167mm、上极限轮心高73mm；（如需校核轮胎包络数模，需提供轮胎规格、转角、轮心高或轴荷等参数。）
8、车架：（1、车架规格（纵梁高度、车架宽度、纵梁厚度）、轴距、车架后悬等。新出车架时应提供参考车架及变化点用于横梁布置校核、孔位校核。2、牵引装置、前端附件、管梁、盆梁等明细状态）
（1）车架新出，870×220（单6），轴距5000后悬2400，横梁布置位置同基础明细；
（2）前端附件首横梁焊接支架匹配宽体保险杠安装骨架；
（3）轻量化前下防护优化横梁两端折弯角度与宽体保险杠布置间隙≥30mm，同时优化Z向安装高度以匹配宽体保险杠两端连接支架；
（4）降本、降重体现项：取消牵引装置、取消上装连接板、车架总成螺栓更换铆钉、取消盆梁；
9、前轴：；（前轴配置、吨位、转向角、制动方式、ABS配置、免维护配置、前轮轮辋材质（钢/铝））
（1）前轴： MAN 4.8T前轴，体现44°转向角
（2）其他技术要求：鼓式制动器，10条螺栓，四通道ABS，磨损报警，自动间隙调整臂；
10、驱动桥：（驱动桥配置、吨位、速比、随动/提升轴配置、制动方式、ABS配置、免维护配置、差速锁配置等、后轮轮辋材质（钢/铝））
（1）驱动桥：采用8.7T MAN单级减速驱动桥；
（2）其他技术要求：驱动桥速比3.7，10条螺栓，150端面齿输入法兰，鼓式制动器，非免维护，四通道ABS，磨损报警；
11、车轮：（车轮规格、轮辋配置、备胎架配置及安装位置）
（1）车轮规格：275/80R22.5国产无内胎，10条螺栓，轻量化钢制轮辋；
（2）备胎架：轻量化中置备胎架；
12、悬架：（前、后悬架类型。板簧悬架应明确板簧片数、板簧长度；悬架附件状态（直推/V推）。有结构或性能开发要求时应提供空满载轴荷。）
（1）前悬架：采用3片簧；
（2）后悬架：采用3+3片簧；
（3）轴荷：空载：3640/3980，满载5320/12680；
（4）体现小缸径减震器；
（5）降本、降重体现项：采用3/3+3片簧；
13、燃油|（燃料箱类型、布置位置及油箱燃料箱容积配置（燃气车应明确框架结构、材质、护罩材质、侧置气瓶应明确是否加粗）、安装位置、柴油车明确水寒宝安装位置等）、CNG车型应明确加气方式
（1）匹配400L铝合金扁油箱，安装位置：左纵梁前轴中心线后2400+550mm,水寒宝：左纵梁前轴中心线后685+100mm；
（2）体现燃油快插；
（3）后置2×1350L LNG气瓶，铝合金气瓶框架；
（4）后8×260L CNG气瓶，玻璃钢气瓶护罩，快插/插销式加气口，加气仓/加气面板。
14、制动系统：（储气筒配置及安装位置、盘圈安装位置、APU配置及安装位置、油水分离器配置及安装位置、ABS类型、缓速器配置）
（1）布置优化：储气筒C2布置，左纵梁前轴中心线后1150+200mm，不带盘圈，国产滤油型APU，位置：左纵梁前轴中心线后：1675+200mm,不带油水分离器；
（2）法规体现项：储气筒和制动气室安装气压制动装置压力测试连接器（测试接头）；储气筒额定工作气压≥1000kpa；
（3）降本、降重体现项：取消五通、取消钢丝护簧、取消匹配阀、取消前轴及后桥过壁接头、APU优化（国产滤油型）；
15、离传系统：（离合器配置、轴距）
（1）国产离合器，注意体现底推式离合器分泵；
（2）传动轴注意校核变速器长度，150端面齿输入法兰,传动轴采用89轴管；
16、附件：（挡泥板配置、鞍座配置、操作平台材质、后/侧防护配置、尾灯支架配置）
（1）法规版后防护，安装位置注意匹配轻量化尾灯支架；
（2）降本、降重体现项：轻量化尾灯支架；
17、电器系统：（ABS配置、驾驶室电器配置、灯具配置、天行健配置、防火墙配置、蓄电池配置及安装位置、法规项等）
（1）四通道ABS /多功能方向盘（定速巡航）/天行健智行版/10寸智能网联屏/5寸彩色液晶仪表/电动电加热后视镜（沿用M3000S）/电控自动恒温空调（沿用M3000S）/电动摇窗机/电动翻转/中控锁（带遥控钥匙）/LED大灯（沿用M6000）/LED日间行车灯/小防火墙；
（2）C架构，通信速率升级为500k，右组合开关采用LIN通讯形式；
（3）匹配105Ah免维护蓄电池，体现轻量化蓄电池箱体，安装位置：右纵梁前轴中心线后1925+450mm；
（4）取消点烟器，换挡护罩处增加USB接口（两个）；
（5）卧铺后围预留翘板开关按键、USB接口；
（6）注意喷淋壶左置、气喇叭右置，注意校核线束布置；
（7）注意短款高顶驾驶室体现金属顶盖、M3000遮阳罩；
（8）体现轻量化尾灯支架注意校核尾灯高度；
（9）法规要求项：前照灯光束高度调整装置；ECU增加车辆识别代号读取功能；体现车辆右转弯时自动播报语音提示；体现全车磨损报警装置；
（10）降本、降重体现项：电器线路设计优化、体现卤素尾灯、取消高低档线束、取消蓄电池支架垫板、取消车门两侧门灯、取消A柱左右两侧高音扬声器、底盘线束支架结构通用化、尾灯线束支架配置优化、蓄电池箱体优化；
18、智能所：（天行健配置、网联屏配置、远程排放管理终端配置）
（1）天行健、显示屏：智行版BD车载终端，10寸智能网联屏，沿用X5000。
19、新能源所：
（1）混动构型，动力电池、BMS、电池冷却、电机控制、电机冷却等系统配置及安装位置、高压电器配置。
20、电控所：
（1）提供控制策略说明书、发动机高效工作曲线、变速器各档位速比等）。
（2）反馈新开发、标定的数据包状态（例如VCU等），识别数据开发、标定、验收情况
一段话前空两格："    "，段落之间不要空行。不要加粗任何文字。可以写简略一点。
涉及准确数据的部分，优先从信息池中提取，不要编造数据。如果信息池中没有明确数据，可以基于用户输入主题及生成要求、源文档和模板要求进行保守推断。
"""

    style_constraint = """
    写作风格要求：
    1. 严禁使用‘综上所述’、‘总之’等连接词
    2. 直接进入主题，不要开场白
    3. 专业、客观、简洁明了
    """

    prompt=f"你是产品设计专家。{style_constraint}要求：{requirement}信息池：{product_info}"
    basic_background= ask_model(prompt)
    print(f"生成的基本配置: {basic_background}...")

    # 6. 打开模板并处理
    doc = Document(template_file)

    # 6.1 生成并替换标题中的第一个T占位符
    '''
    doc_title = generate_doc_title(topic, source_text)
    if replace_first_t_placeholder(doc, doc_title):
        print(f"✅ 标题占位符已替换: {doc_title}")
    else:
        print("⚠️ 未找到标题占位符'T'，跳过标题替换")
    '''

# --- 第一部分：处理 任务背景 ---
    processed = False
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    if "任务背景/来源：" in paragraph.text and not processed:
                        new_run = paragraph.add_run("\n" + "    "+background_content)
                        set_cell_font(paragraph, font_name='宋体', font_size=10, is_bold=False)
                        print("✅ 任务背景内容已追加")
                        processed = True
                        break
                if processed: break
            if processed: break

    processed = False
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    if "二、设计要求" in paragraph.text and not processed:
                        new_run = paragraph.add_run("\n" +  "    "+design_requirements)
                        set_cell_font(paragraph, font_name='宋体', font_size=10, is_bold=False)
                        print("✅ 设计要求内容已追加")
                        processed = True
                        break
                if processed: break
            if processed: break

    processed = False
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    if "三、车型配置" in paragraph.text and not processed:
                        new_run = paragraph.add_run("\n" + "    "+ car_background)
                        set_cell_font(paragraph, font_name='宋体', font_size=10, is_bold=False)
                        print("✅ 车型配置内容已追加")
                        processed = True
                        break
                if processed: break
            if processed: break

    processed = False
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                for paragraph in cell.paragraphs:
                    if "四、基本配置" in paragraph.text and not processed:
                        new_run = paragraph.add_run("\n" + "    "+ basic_background)
                        set_cell_font(paragraph, font_name='宋体', font_size=10, is_bold=False)
                        print("✅ 基本配置内容已追加")
                        processed = True
                        break
                if processed: break
            if processed: break

    doc.save(output_file)
    print(f"✅ 文档已保存: {output_file}")

if __name__ == "__main__":
    main()
