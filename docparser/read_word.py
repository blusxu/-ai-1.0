# read_word.py — Word (.docx) 文档读取器
# 用 python-docx 读取 .docx 文件，提取段落和表格，支持分段切块。
#
# 用法：
#     from docparser.read_word import read_docx, chunk_document
#     结果 = read_docx("居民信息.docx")
#     切块 = chunk_document(结果, chunk_size=20)

import os


# ===========================================
# 核心函数：读取 .docx 文件
# ===========================================

def read_docx(file_path):
    """
    读取 .docx 文件，提取所有段落文字和表格。

    参数：
        file_path: str — .docx 文件的路径

    返回：
        dict — 格式如下：
        {
            "file_name": "xxx.docx",
            "paragraphs": ["段落1", "段落2", ...],
            "tables": [
                {
                    "rows": [["单元格", "单元格", ...], ...],
                    "row_count": 4
                },
                ...
            ],
            "total_paragraphs": 10,
            "total_tables": 2
        }

    错误时返回包含 error 字段的字典：
        {"error": "文件不存在：xxx", "file_name": "xxx.docx"}
    """
    # ---------- 提取文件名 ----------
    file_name = os.path.basename(file_path)

    # ---------- 检查文件是否存在 ----------
    if not os.path.exists(file_path):
        return {
            "error": f"文件不存在：{file_path}",
            "file_name": file_name,
        }

    # ---------- 检查文件扩展名 ----------
    if not file_path.lower().endswith(".docx"):
        return {
            "error": "文件格式不支持，请提供 .docx 文件",
            "file_name": file_name,
        }

    # ---------- 导入 python-docx ----------
    try:
        from docx import Document
    except ImportError:
        return {
            "error": "缺少 python-docx 库，请运行：pip install python-docx",
            "file_name": file_name,
        }

    # ---------- 打开并解析文档 ----------
    try:
        doc = Document(file_path)
    except Exception as e:
        # 文件损坏或其他无法打开的情况
        return {
            "error": f"文件无法打开，可能已损坏：{file_path}\n详细原因：{e}",
            "file_name": file_name,
        }

    # ---------- 提取段落文字 ----------
    paragraphs = []
    for para in doc.paragraphs:
        text = para.text
        # 保留空段落（有些文档用空行分隔内容），但去掉首尾空白
        paragraphs.append(text.strip())

    # ---------- 提取表格 ----------
    tables = []
    for table in doc.tables:
        rows = []
        for row in table.rows:
            # 读取一行中的所有单元格文字
            row_cells = []
            for cell in row.cells:
                row_cells.append(cell.text.strip())
            rows.append(row_cells)

        tables.append({
            "rows": rows,
            "row_count": len(rows),
        })

    # ---------- 返回结果 ----------
    return {
        "file_name": file_name,
        "paragraphs": paragraphs,
        "tables": tables,
        "total_paragraphs": len(paragraphs),
        "total_tables": len(tables),
    }


# ===========================================
# 分段切块函数
# ===========================================

def chunk_document(parsed_doc, chunk_size=20):
    """
    把 read_docx 的返回结果切成多个文字块，方便后续 AI 处理。

    切块规则：
    - 段落按 chunk_size 个一组切分，每组合并成一个文字块
    - 每个表格单独成一个文字块
    - 表格第一行当表头，后续行转成"列名=值"的格式

    参数：
        parsed_doc: dict — read_docx 的返回值（必须不含 error 字段）
        chunk_size: int — 每块包含的段落数量，默认 20

    返回：
        list — 每个元素是一个文字块字典：
        [
            {"type": "paragraphs", "index": 0, "text": "段落1\n段落2\n..."},
            {"type": "table", "index": 0, "text": "表头：xxx\n行1：xxx\n行2：xxx"},
            ...
        ]
    """
    # ---------- 如果传入的是错误结果，直接返回错误信息 ----------
    if "error" in parsed_doc:
        return [{"type": "error", "index": 0, "text": parsed_doc["error"]}]

    chunks = []

    # ---------- 处理段落：按 chunk_size 分组 ----------
    paragraphs = parsed_doc.get("paragraphs", [])
    for i in range(0, len(paragraphs), chunk_size):
        # 取一组段落
        group = paragraphs[i : i + chunk_size]
        # 去掉组内的空段落（纯空字符串），避免无意义的空行
        non_empty = [p for p in group if p]
        if not non_empty:
            # 整组都是空段落，跳过
            continue
        text = "\n".join(non_empty)
        chunk_index = i // chunk_size
        chunks.append({
            "type": "paragraphs",
            "index": chunk_index,
            "text": text,
        })

    # ---------- 处理表格：每个表格单独成块 ----------
    tables = parsed_doc.get("tables", [])
    for idx, table in enumerate(tables):
        rows = table.get("rows", [])
        if not rows:
            continue

        # 第一行作为表头
        header = rows[0]
        # 表头行文字
        header_text = " | ".join(header)

        # 后续行转成"列名=值"的格式
        row_texts = []
        for row in rows[1:]:
            # 把每列的值和表头对应起来
            parts = []
            for col_idx, value in enumerate(row):
                col_name = header[col_idx] if col_idx < len(header) else f"列{col_idx + 1}"
                parts.append(f"{col_name}={value}")
            row_texts.append("，".join(parts))

        # 合并成最终文字
        text_parts = [f"表头：{header_text}"]
        for ri, row_text in enumerate(row_texts):
            text_parts.append(f"行{ri + 1}：{row_text}")

        text = "\n".join(text_parts)
        chunks.append({
            "type": "table",
            "index": idx,
            "text": text,
        })

    return chunks


# ===========================================
# 自测（直接运行本文件时执行）
# ===========================================

if __name__ == "__main__":
    import sys

    # 用法提示
    if len(sys.argv) < 2:
        print("用法：python read_word.py <文件路径.docx>")
        print("示例：python read_word.py 居民信息.docx")
        sys.exit(1)

    文件路径 = sys.argv[1]

    # 读取文档
    print(f"正在读取：{文件路径}")
    print("-" * 50)

    结果 = read_docx(文件路径)

    if "error" in 结果:
        print(f"出错了：{结果['error']}")
        sys.exit(1)

    # 显示统计信息
    print(f"文件名：{结果['file_name']}")
    print(f"段落数：{结果['total_paragraphs']}")
    print(f"表格数：{结果['total_tables']}")
    print()

    # 显示前 3 段段落（预览）
    if 结果["paragraphs"]:
        print("【段落预览（前3段）】")
        for i, p in enumerate(结果["paragraphs"][:3]):
            # 长段落截断显示
            display = p if len(p) <= 80 else p[:80] + "…"
            print(f"  [{i}] {display}")
        print()

    # 显示表格概况
    if 结果["tables"]:
        print("【表格概况】")
        for i, t in enumerate(结果["tables"]):
            print(f"  表格{i}：{t['row_count']} 行")
        print()

    # 测试切块
    print("=" * 50)
    print("【切块测试】")
    切块 = chunk_document(结果, chunk_size=5)
    print(f"共切出 {len(切块)} 个文字块：")
    for c in 切块:
        prefix = c["text"][:60].replace("\n", " ")
        print(f"  [{c['type']} 块{c['index']}] {prefix}…")
