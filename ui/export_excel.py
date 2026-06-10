"""
导出居民数据到 Excel 文件。
使用 openpyxl 生成 .xlsx，支持自动列宽、身份证打码、电话打码、表头样式。
"""

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill


def _打码身份证(身份证号):
    """身份证号打码：保留前6位和后4位，中间用8个星号替代。"""
    if not 身份证号 or str(身份证号).strip() == "":
        return ""
    文本 = str(身份证号).strip()
    if len(文本) >= 8:
        return 文本[:6] + "********" + 文本[-4:]
    if len(文本) > 3:
        return 文本[:2] + "****" + 文本[-1:]
    return "****"


def _打码电话(电话号):
    """电话号打码：保留前3位和后4位，中间用4个星号替代（如 138****5678）。"""
    if not 电话号 or str(电话号).strip() == "":
        return ""
    文本 = str(电话号).strip()
    if len(文本) >= 8:
        return 文本[:3] + "****" + 文本[-4:]
    if len(文本) > 3:
        return 文本[:2] + "****" + 文本[-1:]
    return "****"


def _是身份证列(列键):
    """判断这一列是不是身份证列（精确匹配，避免子串误判）。"""
    return 列键 == "id_card" or "身份证" in 列键


def _是电话列(列键):
    """判断这一列是不是电话列。"""
    return 列键 in ("phone", "电话", "手机", "tel", "telephone", "mobile")


def _计算最大列宽(列数据, 列头, 上限=50):
    """根据列内容和列头计算合适的列宽。"""
    最大长度 = len(str(列头))
    for 值 in 列数据:
        字符长度 = len(str(值)) if 值 is not None else 0
        if 字符长度 > 最大长度:
            最大长度 = 字符长度
    # 中文占2个字符宽度，这里简单按1.2倍处理，再加2的边距
    return min(最大长度 * 1.2 + 2, 上限)


def export_to_excel(data_rows, save_path, columns=None):
    """
    将居民数据导出为 Excel 文件。

    参数:
        data_rows: list[dict]，每行是一个居民的字典
        save_path: str，保存路径
        columns: list[tuple] 或 None，
                 格式 [(key, header), ...]，如 [("name", "姓名"), ("gender", "性别")]
                 None 则导出所有键

    返回:
        True 表示成功

    异常:
        出错时抛出 RuntimeError，调用方 try/except 捕获后可用 QMessageBox 显示
    """
    if not data_rows:
        raise RuntimeError("没有数据可导出。")

    # 如果没指定列，就用第一条数据的所有键
    if columns is None:
        所有键 = list(data_rows[0].keys())
        columns = [(键, 键) for 键 in 所有键]

    if not columns:
        raise RuntimeError("没有可导出的列。")

    # 拆成两组：键列表 和 表头列表
    列键列表 = [项[0] for 项 in columns]
    表头列表 = [项[1] for 项 in columns]

    try:
        # 创建 Workbook
        工作簿 = Workbook()
        工作表 = 工作簿.active
        工作表.title = "居民数据"

        # ---- 写表头 ----
        表头字体 = Font(bold=True)
        表头背景 = PatternFill(start_color="D9D9D9", end_color="D9D9D9", fill_type="solid")

        for 列索引, 表头文字 in enumerate(表头列表, start=1):
            单元格 = 工作表.cell(row=1, column=列索引, value=表头文字)
            单元格.font = 表头字体
            单元格.fill = 表头背景

        # ---- 写数据 ----
        for 行索引, 居民数据 in enumerate(data_rows, start=2):
            for 列索引, 列键 in enumerate(列键列表, start=1):
                原始值 = 居民数据.get(列键, "")

                # 身份证列自动打码
                if _是身份证列(列键):
                    原始值 = _打码身份证(原始值)

                # 电话列自动打码
                elif _是电话列(列键):
                    原始值 = _打码电话(原始值)

                工作表.cell(row=行索引, column=列索引, value=原始值)

        # ---- 自动调整列宽 ----
        for 列索引, 列键 in enumerate(列键列表, start=1):
            列数据 = [行.get(列键, "") for 行 in data_rows]
            # 打码列按打码后的长度来判断列宽
            if _是身份证列(列键):
                列数据 = [_打码身份证(值) for 值 in 列数据]
            elif _是电话列(列键):
                列数据 = [_打码电话(值) for 值 in 列数据]
            合适宽度 = _计算最大列宽(列数据, 表头列表[列索引 - 1])
            列字母 = 工作表.cell(row=1, column=列索引).column_letter
            工作表.column_dimensions[列字母].width = 合适宽度

        # ---- 保存 ----
        工作簿.save(save_path)
        return True

    except Exception as 出错:
        raise RuntimeError(f"导出失败：{出错}")
