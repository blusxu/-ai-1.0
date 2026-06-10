r"""
生成社区台账脱敏假 Word 文档。
运行后会输出到 D:\社区智能体\data\samples\假台账.docx
"""

from docx import Document
from docx.shared import Pt, Cm, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement
import os

OUTPUT_DIR = r"D:\社区智能体\data\samples"
OUTPUT_PATH = os.path.join(OUTPUT_DIR, "假台账.docx")


def set_cell_border(cell, **kwargs):
    """给单元格设置边框。"""
    tc = cell._tc
    tcPr = tc.get_or_add_tcPr()
    tcBorders = OxmlElement("w:tcBorders")
    for edge in ("start", "top", "end", "bottom", "insideH", "insideV"):
        edge_data = kwargs.get(edge)
        if edge_data:
            element = OxmlElement(f"w:{edge}")
            for attr in ["sz", "val", "color", "space"]:
                if attr in edge_data:
                    element.set(qn(f"w:{attr}"), str(edge_data[attr]))
            tcBorders.append(element)
    tcPr.append(tcBorders)


def build_document():
    doc = Document()

    # ----- 全局默认字体 -----
    style = doc.styles["Normal"]
    font = style.font
    font.name = "仿宋"
    font.size = Pt(14)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), "仿宋")

    # ----- 标题 -----
    title = doc.add_heading("2026年5月社区走访记录", level=1)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in title.runs:
        run.font.name = "黑体"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        run.font.size = Pt(22)

    # ----- 走访基本信息段落 -----
    info_lines = [
        "走访时间：2026年5月10日至2026年5月25日",
        "走访人：社区网格员 刘明、陈小红",
        "走访范围：幸福小区、阳光花园",
        "走访目的：了解辖区重点人群近况，更新居民信息台账",
        "",
    ]
    for line in info_lines:
        p = doc.add_paragraph(line)
        if line:
            p.paragraph_format.first_line_indent = Cm(0.74)  # 两字符缩进

    # ===== 走访记录正文（约15个段落） =====

    paragraphs = [
        # 段落1
        (
            "5月10日上午，社区网格员刘明与陈小红首先来到幸福小区开展入户走访。"
            "幸福小区是辖区内的老旧小区，老年居民较多，是本次走访的重点区域。"
            "当天天气晴好，小区内不少老人在楼下晒太阳聊天。"
        ),
        # 段落2
        (
            "第一站来到幸福小区3栋201室的张三老人家。张三，男，1950年出生，今年76岁，"
            "是一名老党员，党龄超过40年。老人目前独居，老伴前年去世，子女在外地工作，"
            "平时较少回来。张三老人身体尚可，生活基本能自理，平时喜欢在小区里下棋聊天。"
            "网格员详细询问了老人的饮食起居情况，老人表示最近胃口还行，"
            "就是腿脚不太方便，上下楼有些吃力。联系电话：13800001111。"
        ),
        # 段落3
        (
            "张三老人反映，最近楼道灯坏了几天没人修，晚上出门不安全。"
            "网格员当场记录下来，承诺尽快联系物业维修。"
            "老人还提到，希望能参加社区组织的老年活动，丰富晚年生活。"
            "陈小红向他介绍了社区每周三下午的老年棋牌活动和周五的合唱班，"
            "老人表示很感兴趣。"
        ),
        # 段落4
        (
            "随后走访组来到幸福小区5栋102室，看望高龄老人李秀英。"
            "李秀英，女，1948年出生，今年78岁，是辖区内重点关注的高龄独居老人。"
            "老人患有高血压慢性病，需要长期服药控制血压。"
            "网格员仔细查看了老人家里的药箱，确认降压药储备充足，"
            "并提醒老人按时服药、注意饮食清淡。"
        ),
        # 段落5
        (
            "李秀英老人精神状态良好，家里收拾得干净整洁。"
            "老人说最近血压控制得还可以，每天早晚都会在小区里散步半小时。"
            "网格员帮老人测量了血压，记录在健康档案中：高压138，低压85，"
            "属于正常偏高范围，建议继续保持服药和适当运动。"
            "临走时老人拉着网格员的手连连道谢。"
        ),
        # 段落6
        (
            "5月12日，走访组前往阳光花园小区。阳光花园是2005年建成的商品房小区，"
            "居民以中年家庭为主。2栋501室住着王建国一家。"
            "王建国，男，1975年出生，今年51岁，是一名退役军人，"
            "曾在部队服役12年，荣立三等功一次。联系电话：13900002222。"
        ),
        # 段落7
        (
            "王建国目前在一家物业公司担任保安队长，工作认真负责。"
            "网格员向他宣传了退役军人优待证的最新政策，"
            "告知他可以凭优待证享受公交免费、医院优先挂号等优惠。"
            "王建国对此表示感谢，并主动提出愿意加入社区退役军人志愿服务队，"
            "利用业余时间参与社区治安巡逻。"
        ),
        # 段落8
        (
            "王建国的妻子在家照顾两个孩子，家庭关系和睦。"
            "走访中王建国反映，小区门口乱停车现象比较严重，"
            "影响了居民出行，特别是早晚高峰期拥堵严重。"
            "网格员将这一情况记录在案，准备向街道城管部门反映。"
        ),
        # 段落9
        (
            "5月15日，走访组来到幸福小区1栋304室，探望低保户赵美兰阿姨。"
            "赵美兰，1955年出生，今年71岁，大家习惯称呼她为赵阿姨。"
            "赵阿姨是肢体三级残疾，行动不便，需要借助拐杖行走，"
            "日常生活由住在同小区的妹妹偶尔过来照料。"
        ),
        # 段落10
        (
            "赵阿姨享受城市居民最低生活保障（低保），每月领取低保金和残疾人护理补贴。"
            "网格员仔细询问了补贴发放是否及时，赵阿姨表示每月都能按时到账。"
            "陈小红帮助赵阿姨检查了家里的煤气管道和电器线路，"
            "发现厨房的排烟管道有些松动，建议尽快维修。"
            "赵阿姨说会联系妹妹帮忙处理。"
        ),
        # 段落11
        (
            "赵阿姨情绪有些低落，说自己年纪大了，腿脚越来越不好，"
            "出门买药都不方便。网格员向她介绍了社区提供的"
            "居家养老服务，可以申请志愿者定期上门帮忙买菜、打扫卫生。"
            "赵阿姨听后很高兴，当场填了居家养老服务申请表。"
        ),
        # 段落12
        (
            "在走访过程中，网格员还遇到了几位普通居民。"
            "幸福小区2栋的周先生反映小区垃圾桶清理不及时，夏天蚊虫较多；"
            "4栋的钱阿姨建议在小区空地上增设一些健身器材；"
            "6栋的孙大爷则表扬社区最近组织的义诊活动很有意义，希望多举办。"
            "这些意见和建议网格员都一一记录。"
        ),
        # 段落13
        (
            "5月20日，走访组来到阳光花园3栋，看望留守儿童小吴。"
            "小吴今年10岁，父母在外地打工，平时由爷爷奶奶照顾。"
            "网格员给小吴带去了社区准备的文具礼包，并了解了他的学习情况。"
            "小吴的奶奶说孩子学习成绩中等，就是放学后没人辅导作业。"
        ),
        # 段落14
        (
            "陈小红当场联系了社区的大学生志愿者队伍，"
            "为小吴对接了一名师范专业的大学生志愿者，"
            "约定每周六下午来家里辅导功课两小时。"
            "小吴的奶奶对社区的关怀表示感谢，说这下放心多了。"
        ),
        # 段落15
        (
            "本次走访历时半个月，共走访居民32户，其中重点人群12户。"
            "收集居民意见建议8条，现场解决问题5件，"
            "转交相关部门处理3件。走访中未发现重大安全隐患，"
            "辖区居民总体生活状况平稳。下一步将继续做好重点人群的跟踪服务，"
            "确保社区各项工作落到实处。"
        ),
    ]

    for text in paragraphs:
        p = doc.add_paragraph(text)
        p.paragraph_format.first_line_indent = Cm(0.74)
        p.paragraph_format.line_spacing = 2.0  # 双倍行距，模拟真实台账

    # 空行
    doc.add_paragraph("")

    # ===== 重点关注人员表格 =====

    table_title = doc.add_paragraph("附：重点关注人员台账")
    table_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in table_title.runs:
        run.font.bold = True
        run.font.size = Pt(16)
        run.font.name = "黑体"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")

    # 表格数据
    headers = ["序号", "姓名", "性别", "年龄", "住址", "关注类型", "备注"]
    rows_data = [
        ["1", "张三", "男", "76", "幸福小区3栋201", "独居老人", "党员，腿脚不便，电话13800001111"],
        ["2", "李秀英", "女", "78", "幸福小区5栋102", "高龄老人", "高血压慢性病，需定期访视"],
        ["3", "王建国", "男", "51", "阳光花园2栋501", "退役军人", "愿意参加志愿服务，电话13900002222"],
        ["4", "赵美兰", "女", "71", "幸福小区1栋304", "低保户、残疾", "肢体三级残疾，行动不便"],
        ["5", "吴晓明", "男", "10", "阳光花园3栋102", "留守儿童", "父母外出务工，已对接志愿者辅导"],
        ["6", "周德福", "男", "68", "幸福小区2栋305", "空巢老人", "反映垃圾桶清理问题"],
    ]

    table = doc.add_table(rows=1 + len(rows_data), cols=len(headers))
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER

    # 设置列宽（近似比例）
    col_widths = [Cm(1.2), Cm(2.2), Cm(1.2), Cm(1.2), Cm(3.5), Cm(2.8), Cm(5.5)]

    # 填充表头
    for j, header in enumerate(headers):
        cell = table.rows[0].cells[j]
        cell.text = header
        # 表头单元格：居中、加粗、黑体
        for paragraph in cell.paragraphs:
            paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
            for run in paragraph.runs:
                run.font.bold = True
                run.font.size = Pt(11)
                run.font.name = "黑体"
                run._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
        # 表头背景色（浅灰）
        shading = OxmlElement("w:shd")
        shading.set(qn("w:fill"), "D9D9D9")
        shading.set(qn("w:val"), "clear")
        cell._tc.get_or_add_tcPr().append(shading)

    # 填充数据行
    for i, row_data in enumerate(rows_data):
        for j, value in enumerate(row_data):
            cell = table.rows[i + 1].cells[j]
            cell.text = value
            for paragraph in cell.paragraphs:
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER if j < 4 else WD_ALIGN_PARAGRAPH.LEFT
                for run in paragraph.runs:
                    run.font.size = Pt(10.5)
                    run.font.name = "仿宋"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "仿宋")

    # 设置所有列宽
    for row in table.rows:
        for j, width in enumerate(col_widths):
            row.cells[j].width = width

    # ----- 落款 -----
    doc.add_paragraph("")
    signature_lines = [
        "记录人：陈小红",
        "日期：2026年5月26日",
    ]
    for line in signature_lines:
        p = doc.add_paragraph(line)
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for run in p.runs:
            run.font.size = Pt(14)
            run.font.name = "仿宋"
            run._element.rPr.rFonts.set(qn("w:eastAsia"), "仿宋")

    # 保存
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    doc.save(OUTPUT_PATH)
    print(f"台账文档已生成：{OUTPUT_PATH}")


if __name__ == "__main__":
    build_document()
