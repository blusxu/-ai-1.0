"""
Excel (.xlsx) 读取器

用 openpyxl 读取 .xlsx 文件，提取表头和数据行。
支持读取全部工作表或指定单个工作表。
"""

import os


def _is_xls_file(file_path):
    """检查文件是否为 .xls 格式（旧版 Excel）"""
    return file_path.lower().endswith(".xls") and not file_path.lower().endswith(".xlsx")


def _is_xlsx_file(file_path):
    """检查文件是否为 .xlsx 格式"""
    return file_path.lower().endswith(".xlsx")


def get_sheet_names(file_path):
    """
    快速获取文件中所有工作表的名称（只读元数据，不读数据）。

    参数:
        file_path: .xlsx 文件的路径

    返回:
        工作表名称列表，例如 ["Sheet1", "Sheet2", ...]
        出错时返回包含 error 字段的字典
    """
    # 检查文件是否存在
    if not os.path.exists(file_path):
        return {"error": f"文件不存在：{file_path}"}

    # 检查是否为 .xls（旧版格式）
    if _is_xls_file(file_path):
        return {
            "error": (
                "此文件为旧版 .xls 格式，不支持直接读取。"
                "请在 Excel 中'另存为' .xlsx 格式后再导入。"
            )
        }

    # 检查是否为 .xlsx
    if not _is_xlsx_file(file_path):
        return {"error": "文件格式不支持，请提供 .xlsx 文件"}

    try:
        from openpyxl import load_workbook
        from openpyxl.utils.exceptions import InvalidFileException
    except ImportError:
        return {"error": "缺少 openpyxl 库，请运行：pip install openpyxl"}

    try:
        wb = load_workbook(file_path, read_only=True)
        names = wb.sheetnames
        wb.close()
        return names

    except InvalidFileException:
        return {"error": f"文件无法打开，可能已损坏：{file_path}"}
    except Exception as e:
        return {"error": f"文件无法打开，可能已损坏：{file_path}\n详细信息：{str(e)}"}


def read_excel(file_path, sheet_name=None):
    """
    读取 .xlsx 文件，提取表头和数据行。

    参数:
        file_path:   .xlsx 文件的路径
        sheet_name:  要读取的工作表名。为 None 时读取所有工作表。

    返回:
        字典，结构如下：
        {
            "file_name": "xxx.xlsx",
            "sheets": [
                {
                    "name": "Sheet1",
                    "headers": ["列1", "列2", ...],
                    "rows": [["值1", "值2", ...], ...],
                    "row_count": 15
                },
                ...
            ],
            "total_sheets": 2,
            "total_rows": 30
        }

        出错时返回包含 error 字段的字典，例如 {"error": "文件不存在：xxx"}
    """
    # ===== 1. 前置检查 =====

    if not os.path.exists(file_path):
        return {"error": f"文件不存在：{file_path}"}

    # 区分旧版 .xls 和完全不支持的格式
    if _is_xls_file(file_path):
        return {
            "error": (
                "此文件为旧版 .xls 格式，不支持直接读取。"
                "请在 Excel 中'另存为' .xlsx 格式后再导入。"
            )
        }

    if not _is_xlsx_file(file_path):
        return {"error": "文件格式不支持，请提供 .xlsx 文件"}

    # ===== 2. 导入 openpyxl（懒加载，避免库未安装时模块导入失败）=====

    try:
        from openpyxl import load_workbook
        from openpyxl.utils.exceptions import InvalidFileException
    except ImportError:
        return {"error": "缺少 openpyxl 库，请运行：pip install openpyxl"}

    # ===== 3. 打开文件 =====

    try:
        wb = load_workbook(file_path, read_only=True, data_only=True)
    except InvalidFileException:
        return {"error": f"文件无法打开，可能已损坏：{file_path}"}
    except Exception as e:
        return {"error": f"文件无法打开，可能已损坏：{file_path}\n详细信息：{str(e)}"}

    try:
        # ===== 4. 确定要读取的工作表 =====

        available_names = wb.sheetnames

        if sheet_name is not None:
            if sheet_name not in available_names:
                wb.close()
                return {
                    "error": (
                        f"找不到工作表「{sheet_name}」。"
                        f"可用的工作表：{', '.join(available_names)}"
                    )
                }
            sheets_to_read = [sheet_name]
        else:
            sheets_to_read = available_names

        # ===== 5. 逐表读取 =====

        file_name = os.path.basename(file_path)
        sheets_result = []
        total_rows = 0

        for name in sheets_to_read:
            ws = wb[name]

            # 收集所有行（每行是一个单元格值列表）
            all_rows = []
            for row in ws.iter_rows(values_only=True):
                # 跳过完全为空的行（所有单元格都是 None 或空字符串）
                cleaned = [
                    str(cell) if cell is not None else ""
                    for cell in row
                ]
                # 判断整行是否为空
                if any(cell != "" for cell in cleaned):
                    all_rows.append(cleaned)

            # 分离表头和数据行
            if len(all_rows) == 0:
                # 工作表为空（无数据行），返回空结构，不报错
                headers = []
                rows = []
            elif len(all_rows) == 1:
                # 只有表头没有数据行
                headers = all_rows[0]
                rows = []
            else:
                headers = all_rows[0]
                rows = all_rows[1:]

            sheets_result.append({
                "name": name,
                "headers": headers,
                "rows": rows,
                "row_count": len(rows),
            })
            total_rows += len(rows)

        wb.close()

        return {
            "file_name": file_name,
            "sheets": sheets_result,
            "total_sheets": len(sheets_result),
            "total_rows": total_rows,
        }

    except Exception as e:
        # 发生意外错误时确保关闭工作簿
        try:
            wb.close()
        except Exception:
            pass
        return {"error": f"读取文件时出错：{str(e)}"}


# ===== 命令行快速测试 =====
if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("用法：python read_excel.py <文件路径> [工作表名]")
        print("示例：python read_excel.py data.xlsx")
        print("示例：python read_excel.py data.xlsx Sheet1")
        sys.exit(0)

    path = sys.argv[1]
    target_sheet = sys.argv[2] if len(sys.argv) > 2 else None

    # 先显示有哪些工作表
    print("=" * 50)
    print("工作表列表：")
    names = get_sheet_names(path)
    if isinstance(names, dict) and "error" in names:
        print(f"  错误：{names['error']}")
        sys.exit(1)
    for n in names:
        print(f"  - {n}")

    print("=" * 50)
    print("读取结果：")
    result = read_excel(path, target_sheet)

    if "error" in result:
        print(f"  错误：{result['error']}")
        sys.exit(1)

    print(f"  文件名：{result['file_name']}")
    print(f"  工作表数：{result['total_sheets']}")
    print(f"  总数据行数：{result['total_rows']}")
    print()
    for sheet in result["sheets"]:
        print(f"  [{sheet['name']}]")
        print(f"    表头：{sheet['headers']}")
        print(f"    数据行数：{sheet['row_count']}")
        if sheet["row_count"] > 0:
            print(f"    前3行示例：")
            for row in sheet["rows"][:3]:
                print(f"      {row}")
        print()
