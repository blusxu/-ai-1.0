# ai/import_pipeline.py — 导入管线模块
# 负责：AI抽取结果预览 → 数据库查重 → 确认后写入数据库
# 本模块不修改用户数据，只做查重和入库
#
# 用法：
#     from ai.import_pipeline import dedup_check, build_preview, import_tags, import_residents, run_pipeline, run_full_pipeline
#
#     # 方式1：分步调用（用户可以在UI中确认后再入库）
#     居民列表 = extract_residents(文本块)
#     预览数据 = build_preview(居民列表)
#     # ... 用户修改确认后 ...
#     结果 = import_residents(确认列表, source_file="xxx", action_map=操作映射)
#
#     # 方式2：一键跑通（适合快速测试）
#     结果 = run_pipeline(文本块, source_file="xxx")
#     # 结果 = {"preview": [...], "tags": [...]}

import sys
import os
import sqlite3
import traceback

# 确保项目根目录在 sys.path 中（支持直接运行本文件测试）
_项目根 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _项目根 not in sys.path:
    sys.path.insert(0, _项目根)

from ai.extract import extract_residents
from ai.tag_infer import infer_tags
from db.database import get_connection
from db.db_operations import (
    add_resident,
    add_tag,
    search_residents,
    update_resident,
    add_extra_field,
    update_extra_field,
    get_extra_fields,
)


# ===========================================
# 内部工具：_脱敏居民记录
# ===========================================

def _安全显示(文本):
    """
    对姓名或个人标识做最小化脱敏（只保留首字符），用于日志输出。
    非字符串原样返回。
    """
    if not 文本 or not isinstance(文本, str):
        return str(文本)
    if len(文本) <= 1:
        return 文本
    return 文本[:1] + "某"


def _脱敏居民记录(记录):
    """
    对居民记录中的 id_card 和 phone 做脱敏处理。
    不修改原 dict，返回新的 dict。
    """
    if not isinstance(记录, dict):
        return 记录
    脱敏后 = dict(记录)
    id_card = 脱敏后.get("id_card")
    if id_card and isinstance(id_card, str) and len(id_card) >= 7:
        脱敏后["id_card"] = id_card[:3] + "****" + id_card[-4:]
    phone = 脱敏后.get("phone")
    if phone and isinstance(phone, str) and len(phone) >= 7:
        脱敏后["phone"] = phone[:3] + "****" + phone[-4:]
    return 脱敏后


# ===========================================
# 内部工具：_filter_valid_residents
# ===========================================

def _filter_valid_residents(residents):
    """
    过滤掉居民列表中无效的条目（非 dict 或缺少姓名的空 dict）。

    参数：
        residents — list，extract_residents() 的输出

    返回值：
        list[dict]，只包含有效居民记录的新列表
    """
    if not residents:
        return []
    有效列表 = []
    for r in residents:
        if not isinstance(r, dict):
            continue
        姓名 = (r.get("name") or "").strip()
        if not 姓名:
            # 空 dict 或姓名缺失的记录 -> 跳过
            continue
        有效列表.append(r)
    跳过数 = len(residents) - len(有效列表)
    if 跳过数 > 0:
        print(f"  ⚠ 过滤掉 {跳过数} 条无效居民记录（非dict或缺少姓名）")
    return 有效列表


# ===========================================
# 1. dedup_check — 数据库查重（精确匹配）
# ===========================================

def dedup_check(extracted_residents):
    """
    对抽出的每位居民做数据库查重（精确匹配，不做模糊）。

    查重策略（按优先级）：
        1. 姓名 + 身份证号 精确匹配（最可靠）
        2. 姓名 + 地址 精确匹配（无身份证号时使用）
        3. 姓名和地址都为 null → 跳过查重（无法判断）

    参数：
        extracted_residents — list[dict]，extract_residents() 的输出

    返回值：
        list of (index, duplicates)
        - index: 居民在 extracted_residents 中的序号
        - duplicates: list[dict]，匹配到的已有居民记录（可能为空列表）
    """
    print("正在查重...")
    结果列表 = []

    if not extracted_residents:
        print("  ⚠ 查重：居民列表为空，跳过")
        return 结果列表

    for idx, 居民 in enumerate(extracted_residents):
        if not isinstance(居民, dict):
            # 跳过无效数据
            continue

        姓名 = (居民.get("name") or "").strip()
        身份证号 = (居民.get("id_card") or "").strip()
        地址 = (居民.get("address") or "").strip()

        # 姓名必须非空才能查重（两个策略都依赖姓名）
        if not 姓名:
            continue

        # 转义 LIKE 通配符（search_residents 内部对 name 做 LIKE '%name%' 包装）
        姓名_转义 = 姓名.replace('%', '\\%').replace('_', '\\_')

        匹配结果 = []

        try:
            # 策略1：姓名 + 身份证号 精确匹配
            if 姓名 and 身份证号:
                匹配结果 = search_residents(name=姓名_转义)
                # 再在结果中手工筛选身份证号精确匹配
                # （因为 search_residents 的 name 是模糊匹配）
                精确匹配 = []
                for r in 匹配结果:
                    if (r.get("id_card") or "").strip() == 身份证号:
                        精确匹配.append(r)
                匹配结果 = 精确匹配

            # 策略2：姓名 + 地址 精确匹配（仅在策略1无结果时使用）
            if not 匹配结果 and 姓名 and 地址:
                匹配结果 = search_residents(name=姓名_转义)
                # 再在结果中筛选地址精确匹配
                精确匹配 = []
                for r in 匹配结果:
                    if (r.get("address") or "").strip() == 地址:
                        精确匹配.append(r)
                匹配结果 = 精确匹配

        except (ValueError, sqlite3.Error) as e:
            print(f"  ⚠ 查重异常（居民#{idx} \"{_安全显示(姓名)}\"），已跳过")
            匹配结果 = []
        except (MemoryError, KeyboardInterrupt):
            raise

        if 匹配结果:
            print(f"  居民#{idx} \"{_安全显示(姓名)}\" 发现 {len(匹配结果)} 条重复记录")

        结果列表.append((idx, 匹配结果))

    _实际检查数 = sum(1 for x in extracted_residents if isinstance(x, dict))
    print(f"查重完成，共检查 {_实际检查数} 位居民，发现 {sum(1 for _, d in 结果列表 if d)} 位可能有重复")
    return 结果列表


# ===========================================
# 2. build_preview — 构建预览数据
# ===========================================

def build_preview(extracted_residents):
    """
    构建预览数据，供 UI 展示或命令行调试。

    对每位居民：
        - 标注是否有数据库重复记录
        - 标注哪些字段不确定（birth_estimated=1 的字段）

    参数：
        extracted_residents — list[dict]，extract_residents() 的输出

    返回值：
        list[dict]，每个 dict 包含：
            - index:          居民在列表中的序号
            - data:           原始居民数据 dict
            - has_duplicate:  bool，是否在数据库中发现重复
            - duplicates:     list[dict]，匹配到的已有居民列表
            - uncertain_fields: list[str]，不确定的字段名列表
    """
    print("正在构建预览...")
    预览列表 = []

    if not extracted_residents:
        print("  ⚠ 预览：居民列表为空")
        return 预览列表

    # 先做查重
    查重结果 = dedup_check(extracted_residents)

    # 将查重结果转为 {index: duplicates} 方便查找
    查重映射 = {}
    for idx, dup_list in 查重结果:
        查重映射[idx] = dup_list

    for idx, 居民 in enumerate(extracted_residents):
        if not isinstance(居民, dict):
            continue

        重复记录 = 查重映射.get(idx, [])
        不确定字段 = []

        # 检查 birth_estimated 标记
        if 居民.get("birth_estimated") == 1:
            不确定字段.append("birth_date")
            不确定字段.append("age")

        # 检查 extras 中的不确定字段（AI 可能标注了置信度相关标记）
        extras = 居民.get("extras")
        if isinstance(extras, list):
            for ext in extras:
                if isinstance(ext, dict) and ext.get("category") == "uncertain":
                    不确定字段.append(ext.get("field_key", ""))

        预览条目 = {
            "index": idx,
            "data": 居民,
            "has_duplicate": len(重复记录) > 0,
            "duplicates": [_脱敏居民记录(r) for r in 重复记录],
            "uncertain_fields": 不确定字段,
        }
        预览列表.append(预览条目)

    print(f"预览构建完成，共 {len(预览列表)} 位居民")
    return 预览列表


# ===========================================
# 辅助函数：_提取居民字段
# ===========================================

def _提取居民字段(居民):
    """
    从居民 dict 提取 add_resident / update_resident 可接受的字段。

    参数：
        居民 — dict，AI 抽取的居民数据

    返回值：
        dict，只包含数据库合法字段
    """
    if not isinstance(居民, dict):
        return {}

    合法字段 = {}

    # 直接映射的字段
    映射表 = [
        ("name", "name"),
        ("gender", "gender"),
        ("birth_date", "birth_date"),
        ("birth_estimated", "birth_estimated"),
        ("age", "age"),
        ("id_card", "id_card"),
        ("phone", "phone"),
        ("address", "address"),
        ("household", "household"),
        ("grid_name", "grid_name"),
        ("note", "note"),
        ("source_file", "source_file"),
        ("_source_file", "source_file"),
        ("source_row", "source_row"),
    ]

    for 源key, 目标key in 映射表:
        值 = 居民.get(源key)
        if 值 is not None:
            合法字段[目标key] = 值

    return 合法字段


# ===========================================
# 辅助函数：_clean_phone — 清洗电话号码
# ===========================================

def _clean_phone(原始电话):
    """
    清洗电话号码：去掉所有非数字字符。
    如果以 86 开头（中国区号），去掉前缀。
    清洗后如果是 11 位且以 1 开头，返回清洗后的值。
    否则返回 None（表示无法清洗，由下游校验报错）。
    """
    if not 原始电话 or not isinstance(原始电话, str):
        return 原始电话
    原始 = 原始电话.strip()
    if not 原始:
        return 原始电话
    # 去掉所有非数字字符
    纯数字 = ''.join(ch for ch in 原始 if ch.isdigit())
    # 去掉中国区号前缀
    if 纯数字.startswith("86") and len(纯数字) >= 13:
        纯数字 = 纯数字[2:]
    elif 纯数字.startswith("86") and len(纯数字) == 13:
        纯数字 = 纯数字[2:]
    # 如果结果是 11 位且以 1 开头，返回清洗值
    if len(纯数字) == 11 and 纯数字.startswith("1"):
        return 纯数字
    # 无法清洗为有效格式，返回 None（下游 add_resident 会报明确错误）
    return None


# ===========================================
# 辅助函数：_clean_id_card — 清洗身份证号
# ===========================================

def _clean_id_card(原始身份证):
    """
    清洗身份证号：去掉所有非数字字符（保留末尾X），转大写。
    例："210-1234-5678-9012-34X" → "21012345678901234X"
    """
    if not 原始身份证 or not isinstance(原始身份证, str):
        return 原始身份证
    原始 = 原始身份证.strip()
    if not 原始:
        return 原始身份证
    # 只保留数字和X/x
    清洗后 = ''.join(ch for ch in 原始 if ch.isdigit() or ch.lower() == 'x')
    return 清洗后.upper() if 清洗后 else 原始身份证


# ===========================================
# 辅助函数：_新增居民
# ===========================================

def _新增居民(居民, source_file="", source_row=None, conn=None):
    """
    调用 add_resident 新增一位居民。

    参数：
        居民        — dict，居民数据
        source_file — 来源文件名
        source_row  — 来源行号
        conn        — 可选的外部数据库连接，用于事务保护

    返回值：
        int，新记录id，失败返回 -1
    """
    字段 = _提取居民字段(居民)

    # 补充来源信息（优先用传入参数）
    if "source_file" not in 字段 or not 字段["source_file"]:
        字段["source_file"] = source_file
    if "source_row" not in 字段 or not 字段["source_row"]:
        字段["source_row"] = source_row

    # ---- 数据清洗：自动修复常见格式问题 ----
    # 电话号码去横杠、空格等
    if 字段.get("phone"):
        清洗后电话 = _clean_phone(字段["phone"])
        if 清洗后电话 is not None:
            字段["phone"] = 清洗后电话
    # 身份证号去空格、横杠
    if 字段.get("id_card"):
        字段["id_card"] = _clean_id_card(字段["id_card"])
    # 年龄从字符串转整数（AI可能返回字符串，表格读取也是字符串）
    if 字段.get("age") is not None:
        try:
            字段["age"] = int(float(str(字段["age"])))
        except (ValueError, TypeError):
            字段["age"] = None
    # birth_estimated 转整数
    if 字段.get("birth_estimated") is not None:
        try:
            字段["birth_estimated"] = int(字段["birth_estimated"])
        except (ValueError, TypeError):
            字段["birth_estimated"] = 0
    # source_row 转整数
    if 字段.get("source_row") is not None:
        try:
            字段["source_row"] = int(字段["source_row"])
        except (ValueError, TypeError):
            字段["source_row"] = None

    # 确保 name 不为空
    姓名 = 字段.pop("name", None)
    if not 姓名:
        return -1

    性别 = 字段.pop("gender", "未知")
    出生日期 = 字段.pop("birth_date", None)
    推算标记 = 字段.pop("birth_estimated", 0)
    年龄 = 字段.pop("age", None)
    身份证 = 字段.pop("id_card", None)
    电话 = 字段.pop("phone", None)
    地址 = 字段.pop("address", None)
    户籍 = 字段.pop("household", None)
    网格 = 字段.pop("grid_name", None)
    来源文件 = 字段.pop("source_file", source_file)
    来源行号 = 字段.pop("source_row", source_row)
    备注 = 字段.pop("note", None)

    新id = add_resident(
        name=姓名,
        gender=性别,
        birth_date=出生日期,
        birth_estimated=推算标记,
        age=年龄,
        id_card=身份证,
        phone=电话,
        address=地址,
        household=户籍,
        grid_name=网格,
        source_file=来源文件,
        source_row=来源行号,
        note=备注,
        conn=conn,
    )

    return 新id


# ===========================================
# 辅助函数：_写入扩展字段
# ===========================================

def _写入扩展字段(居民id, 居民, conn=None):
    """
    将居民的 extras 写入 resident_extra 表。
    写入失败时会向上层抛出异常（不再静默吞掉），
    配合事务机制确保居民记录和扩展字段要么全写入、要么全回滚。

    参数：
        居民id — int，居民的数据库id
        居民    — dict，居民数据（可能含 extras 列表）
        conn    — 可选的外部数据库连接，用于事务保护
    """
    # 防御：非 dict 类型直接返回
    if not isinstance(居民, dict):
        return

    extras = 居民.get("extras")
    if not isinstance(extras, list):
        return

    for ext in extras:
        if not isinstance(ext, dict):
            continue
        字段key = ext.get("field_key")
        字段值 = ext.get("field_value")
        分类 = ext.get("category")
        来源 = ext.get("source_type", "document")

        if not 字段key:
            continue

        try:
            # 防止 overwrite 时产生重复记录：先查是否已有同 (resident_id, field_key)
            # 已有则 update_extra_field 更新值，没有则 add_extra_field 新增
            已有字段列表 = get_extra_fields(居民id, category=分类, conn=conn)
            已存在id = None
            for 已有 in 已有字段列表:
                if 已有.get("field_key") == 字段key:
                    已存在id = 已有.get("id")
                    break

            if 已存在id is not None:
                # 已存在，更新值
                成功 = update_extra_field(已存在id, (字段值 or ""), conn=conn)
                if not 成功:
                    raise ValueError(f"更新扩展字段失败")
            else:
                # 不存在，新增
                result = add_extra_field(
                    resident_id=居民id,
                    field_key=字段key,
                    field_value=(字段值 or ""),
                    category=分类,
                    source_type=来源,
                    conn=conn,
                )
                if result == -1:
                    raise ValueError(f"写入扩展字段失败")
        except (ValueError, sqlite3.Error) as e:
            print(f"  ⚠ 扩展字段写入失败（居民#{居民id}，字段\"{字段key}\"）")
            raise
        except (MemoryError, KeyboardInterrupt):
            raise


# ===========================================
# 3. import_tags — 将标签推断结果写入数据库
# ===========================================

def import_tags(tags_list, resident_id_map, veto_tags=None, conn=None):
    """
    将 infer_tags() 输出的标签列表写入数据库。

    参数：
        tags_list       — list[dict]，infer_tags() 的输出，
                          每项 {resident_index, tag_name, source_type, confidence, evidence}
        resident_id_map — dict，{原始index: 真实数据库id}，映射关系
        veto_tags       — set of (resident_index, tag_name) tuples，
                          用户否决的标签，这些标签不会写入
        conn            — 可选的外部数据库连接，用于事务保护

    返回值：
        dict：{"imported": int, "skipped": int, "errors": list[str]}
    """
    统计 = {"imported": 0, "skipped": 0, "errors": []}

    # ---- 边界检查 ----
    if not tags_list or not isinstance(tags_list, list):
        return 统计

    if not isinstance(resident_id_map, dict):
        统计["errors"].append("resident_id_map 不是 dict，无法继续")
        return 统计

    if veto_tags is None:
        veto_tags = set()

    # 用于去重：同一 (resident_id, tag_name) 只写入一次
    已写入 = set()

    print("正在导入标签...")

    for 标签 in tags_list:
        if not isinstance(标签, dict):
            统计["errors"].append("标签数据格式无效，已跳过一项")
            统计["skipped"] += 1
            continue

        原始index = 标签.get("resident_index")
        tag_name = (标签.get("tag_name") or "").strip()

        # ---- 必填字段检查 ----
        if 原始index is None:
            统计["errors"].append(f"标签缺少 resident_index（tag_name=\"{tag_name}\"），已跳过")
            统计["skipped"] += 1
            continue

        if not tag_name:
            统计["errors"].append(f"标签缺少 tag_name（resident_index={原始index}），已跳过")
            统计["skipped"] += 1
            continue

        # ---- resident_index 映射为真实 id ----
        resident_id = resident_id_map.get(原始index)
        if resident_id is None:
            # 这个 index 在 map 中找不到对应的数据库 id
            统计["skipped"] += 1
            continue

        # ---- 检查用户否决 ----
        if (原始index, tag_name) in veto_tags:
            统计["skipped"] += 1
            continue

        # ---- 去重检查 ----
        去重key = (resident_id, tag_name)
        if 去重key in 已写入:
            统计["skipped"] += 1
            continue

        # ---- 写入数据库 ----
        source_type = 标签.get("source_type", "ai_guess")
        confidence = 标签.get("confidence", 1.0)
        evidence = 标签.get("evidence", None)

        try:
            新id = add_tag(
                resident_id=resident_id,
                tag_name=tag_name,
                source_type=source_type,
                confidence=confidence,
                evidence=evidence,
                conn=conn,
            )
            if 新id <= 0:
                统计["errors"].append(
                    f"写入标签失败（resident_id={resident_id}，tag_name=\"{tag_name}\"），"
                    f"可能居民不存在"
                )
                统计["skipped"] += 1
            else:
                已写入.add(去重key)
                统计["imported"] += 1
        except (ValueError, sqlite3.Error) as e:
            统计["errors"].append(
                f"写入标签异常（resident_id={resident_id}，tag_name=\"{tag_name}\"）：{e}"
            )
            统计["skipped"] += 1
        except (MemoryError, KeyboardInterrupt):
            raise

    print(f"标签导入完成：写入 {统计['imported']}，跳过 {统计['skipped']}，错误 {len(统计['errors'])}")
    return 统计


# ===========================================
# 辅助函数：_写入标签
# ===========================================

def _写入标签(居民id, 标签条目列表, conn=None):
    """
    将一位居民的标签列表写入 tag 表。
    写入失败时会向上层抛出异常，配合事务机制确保原子性。

    与 import_tags() 不同：本函数不吞掉错误，异常会向上传播触发事务回滚。

    注意：本函数自身不做去重，直接逐条 INSERT。
    调用方必须在上游完成去重过滤（例如用 set 或 dict 做已写入标记），
    传进来的标签条目列表必须是唯一的，否则会产生重复标签记录。

    参数：
        居民id — int，居民的数据库id
        标签条目列表 — list[dict]，该居民对应的标签（已过滤 veto 且已去重）
        conn — 可选的外部数据库连接，用于事务保护
    """
    if not isinstance(标签条目列表, list):
        return

    for 标签 in 标签条目列表:
        if not isinstance(标签, dict):
            continue

        标签名 = (标签.get("tag_name") or "").strip()
        if not 标签名:
            continue

        来源类型 = 标签.get("source_type", "ai_guess")
        置信度 = 标签.get("confidence", 1.0)
        依据 = 标签.get("evidence", None)

        try:
            新id = add_tag(
                resident_id=居民id,
                tag_name=标签名,
                source_type=来源类型,
                confidence=置信度,
                evidence=依据,
                conn=conn,
            )
            if 新id <= 0:
                raise ValueError(f"写入标签失败（add_tag 返回 {新id}）")
        except (ValueError, sqlite3.Error) as e:
            print(f"  ⚠ 标签写入失败（居民#{居民id}，标签\"{标签名}\"）")
            raise
        except (MemoryError, KeyboardInterrupt):
            raise


# ===========================================
# 4. import_residents — 入库已确认的居民
# ===========================================

def import_residents(confirmed_list, source_file="", action_map=None, tags_list=None, veto_tags=None):
    """
    将用户确认（可能已修改）的居民列表写入数据库。

    参数：
        confirmed_list — list[dict]，用户确认后的居民数据
        source_file    — 来源文件名（用于追溯）
        action_map     — dict，格式 {index: "skip"|"overwrite"|"add"}
                         不传则默认全部 "add"
                         "skip"     → 跳过此居民，不写入
                         "overwrite"→ 更新已有记录（需要数据中有 duplicate_id 字段）
                         "add"      → 强制新增（即使有重复也新增）
        tags_list      — list[dict]，可选，infer_tags() 的输出
                         传入后会在居民写入成功后为其打标签
                         为 None 或空列表时静默跳过标签写入（向后兼容）
        veto_tags      — set of (resident_index, tag_name) tuples，可选
                         用户否决的标签，这些标签不会写入

    返回值：
        dict：
            - imported: int  成功新增的数量
            - skipped:  int  跳过的数量
            - updated:  int  成功更新的数量
            - errors:   list[str]  错误信息列表
    """
    结果 = {"imported": 0, "skipped": 0, "updated": 0, "errors": []}

    if not confirmed_list:
        print("  ⚠ 导入：居民列表为空")
        return 结果

    # 数据量上限检查
    if len(confirmed_list) > 500:
        错误信息 = f"单次导入不能超过500条，当前 {len(confirmed_list)} 条"
        print(f"  ❌ {错误信息}")
        结果["errors"].append(错误信息)
        return 结果

    if action_map is None:
        action_map = {}

    # 规范化否决标签集合（方便 O(1) 查重）
    if veto_tags is None:
        veto_tags = set()

    # 标签列表为空或 None 时静默跳过（向后兼容）
    _启用标签写入 = bool(tags_list) if tags_list is not None else False

    print("正在导入居民...")

    # 用于记录 resident_index -> 真实数据库id 的映射
    索引到id = {}

    # 使用单一数据库连接，全部成功才 commit，任何写入失败则 rollback
    try:
        conn = get_connection()
        for idx, 居民 in enumerate(confirmed_list):
            if not isinstance(居民, dict):
                结果["errors"].append(f"居民#{idx} 数据格式无效，已跳过")
                结果["skipped"] += 1
                continue

            # ---- 确定操作类型 ----
            操作 = action_map.get(idx, "add")

            if 操作 == "skip":
                print(f"  居民#{idx} 已跳过（用户指定）")
                结果["skipped"] += 1
                continue

            elif 操作 == "overwrite":
                # 更新已有记录
                已有id = 居民.get("duplicate_id")
                if not 已有id:
                    错误信息 = f"居民#{idx} 操作类型为 overwrite 但缺少 duplicate_id，已跳过"
                    print(f"  ⚠ 警告：{错误信息}")
                    结果["errors"].append(错误信息)
                    结果["skipped"] += 1
                    continue

                更新数据 = _提取居民字段(居民)
                更新数据.pop("source_file", None)  # 不更新来源文件
                更新数据.pop("source_row", None)   # 不更新来源行号

                成功 = update_resident(已有id, conn=conn, **更新数据)
                if not 成功:
                    raise ValueError(
                        f"居民#{idx} \"{_安全显示(居民.get('name','?'))}\" 更新失败（id={已有id}），"
                        f"全部已回滚"
                    )

                print(f"  居民#{idx} \"{_安全显示(居民.get('name','?'))}\" 已更新（id={已有id}）")
                结果["updated"] += 1
                # 更新时也写入 extras（标签持久化由调用方负责）
                _写入扩展字段(已有id, 居民, conn=conn)
                # 记录索引映射 + 写入标签
                索引到id[idx] = 已有id
                if _启用标签写入:
                    该居民标签 = [
                        t for t in tags_list
                        if isinstance(t, dict)
                        and t.get("resident_index") == idx
                        and (idx, (t.get("tag_name") or "").strip()) not in veto_tags
                    ]
                    if 该居民标签:
                        _写入标签(已有id, 该居民标签, conn=conn)

            else:
                # 默认 "add"：强制新增
                # 写入前快速查重（仅警告，不阻止写入）
                _姓名 = (居民.get("name") or "").strip()
                _身份证 = (居民.get("id_card") or "").strip()
                if _姓名 and _身份证:
                    try:
                        _已有 = search_residents(name=_姓名)
                        for _r in _已有:
                            if (_r.get("id_card") or "").strip() == _身份证:
                                print(f"  ⚠ 居民#{idx} \"{_安全显示(_姓名)}\" 可能已存在（相同姓名+身份证号），仍将新增")
                                break
                    except (ValueError, sqlite3.Error):
                        pass
                    except (MemoryError, KeyboardInterrupt):
                        raise

                新id = _新增居民(居民, source_file=source_file, source_row=idx + 1, conn=conn)
                if 新id <= 0:
                    raise ValueError(
                        f"居民#{idx} \"{_安全显示(居民.get('name','?'))}\" 新增失败，"
                        f"全部已回滚"
                    )

                print(f"  居民#{idx} \"{_安全显示(居民.get('name','?'))}\" 已导入（新id={新id}）")
                结果["imported"] += 1
                # 写入扩展字段
                _写入扩展字段(新id, 居民, conn=conn)
                # 记录索引映射 + 写入标签
                索引到id[idx] = 新id
                if _启用标签写入:
                    该居民标签 = [
                        t for t in tags_list
                        if isinstance(t, dict)
                        and t.get("resident_index") == idx
                        and (idx, (t.get("tag_name") or "").strip()) not in veto_tags
                    ]
                    if 该居民标签:
                        _写入标签(新id, 该居民标签, conn=conn)

        # 全部成功，提交事务
        conn.commit()

    except ValueError as e:
        # 数据相关异常：回滚并返回友好提示（保留原始错误中的具体字段信息）
        conn.rollback()
        原始错误 = str(e)
        # 将技术性错误转换为用户友好提示
        if "格式不正确" in 原始错误:
            友好错误 = f"数据格式有误：{原始错误}\n\n提示：请检查预览表格中的电话号码（需11位手机号）、身份证号（需15-18位）、出生日期（需YYYY-MM-DD格式）"
        elif "长度不能超过" in 原始错误:
            友好错误 = f"居民姓名过长：{原始错误}"
        elif "必须是非空字符串" in 原始错误:
            友好错误 = f"居民姓名为空：{原始错误}"
        elif "必须是正整数" in 原始错误 or "不能为负数" in 原始错误:
            友好错误 = f"居民年龄格式不正确：{原始错误}"
        elif "必须是整数" in 原始错误:
            友好错误 = f"数据格式有误：{原始错误}"
        elif "更新失败" in 原始错误 or "新增失败" in 原始错误:
            友好错误 = f"写入数据库失败：{原始错误}"
        else:
            友好错误 = f"导入失败：{原始错误}"
        结果 = {"imported": 0, "skipped": 0, "updated": 0, "errors": [友好错误]}
        print(f"  ❌ {友好错误}")
    except (MemoryError, KeyboardInterrupt):
        conn.rollback()
        raise
    except Exception as e:
        conn.rollback()
        错误详情 = traceback.format_exc()
        结果 = {"imported": 0, "skipped": 0, "updated": 0, "errors": [f"导入过程发生未知异常，全部已回滚。异常类型：{type(e).__name__}，详情：{e}"]}
        print(f"  ❌ 导入过程发生未知异常，全部已回滚")
        print(f"     异常详情：{e}")
        print(f"     完整跟踪：\n{错误详情}")
    finally:
        if 'conn' in locals():
            conn.close()

    print(f"导入完成：新增 {结果['imported']}，更新 {结果['updated']}，跳过 {结果['skipped']}，错误 {len(结果['errors'])}")
    return 结果


# ===========================================
# 5. run_pipeline — 一键跑通全流程
# ===========================================

def run_pipeline(chunk_text, source_file=""):
    """
    便捷函数，一次跑通：AI抽取 → 标签推断 → 查重预览。

    参数：
        chunk_text  — 包含居民描述的文本块（字符串）
        source_file — 来源文件名（可选）

    返回值：
        dict：
            - preview: list[dict]  预览数据（build_preview 的输出）
            - tags:    list[dict]  标签建议（infer_tags 的输出）
            失败时返回 {"preview": [], "tags": []}
    """
    print("=" * 50)
    print(f"管线启动" + (f"（来源：{source_file}）" if source_file else ""))
    print("=" * 50)

    # ---- 第一步：AI 抽取居民信息 ----
    print("\n[1/3] AI抽取居民信息...")
    try:
        居民列表 = extract_residents(chunk_text, source_file=source_file)
    except (ValueError, FileNotFoundError) as e:
        print(f"❌ 抽取失败：{e}")
        return {"preview": [], "tags": []}
    except (MemoryError, KeyboardInterrupt):
        raise
    except Exception:
        print(f"❌ 抽取过程发生未知异常")
        return {"preview": [], "tags": []}

    if not 居民列表:
        print("⚠ 未抽取出居民信息，管线终止")
        return {"preview": [], "tags": []}

    # 过滤无效记录（非dict或缺少姓名的空dict）
    居民列表 = _filter_valid_residents(居民列表)
    if not 居民列表:
        print("⚠ 过滤后无有效居民记录，管线终止")
        return {"preview": [], "tags": []}

    print(f"  抽取到 {len(居民列表)} 位居民")

    # 数据量上限检查（仅警告，不阻止预览）
    if len(居民列表) > 500:
        print(f"  ⚠ 抽取到 {len(居民列表)} 位居民，超过单次导入上限（500条），"
              f"请在导入时使用 import_residents() 分批处理")

    # ---- 第二步：标签推断 ----
    print("\n[2/3] 标签推断...")
    try:
        标签列表 = infer_tags(居民列表, chunk_text, source_file=source_file)
    except (ValueError, FileNotFoundError) as e:
        print(f"⚠ 标签推断失败，继续")
        标签列表 = []
    except (MemoryError, KeyboardInterrupt):
        raise
    except Exception:
        print(f"⚠ 标签推断发生未知异常，继续")
        标签列表 = []

    print(f"  推断出 {len(标签列表)} 条标签建议")

    # ---- 第三步：查重预览 ----
    print("\n[3/3] 构建预览...")
    try:
        预览数据 = build_preview(居民列表)
    except (ValueError, sqlite3.Error) as e:
        print(f"❌ 预览构建失败")
        预览数据 = []
    except (MemoryError, KeyboardInterrupt):
        raise
    except Exception:
        print(f"❌ 预览构建发生未知异常")
        预览数据 = []

    有重复 = sum(1 for p in 预览数据 if p.get("has_duplicate"))
    print(f"  预览 {len(预览数据)} 位居民，其中 {有重复} 位有重复记录")

    print("\n" + "=" * 50)
    print("管线完成！")
    print("=" * 50)

    return {"preview": 预览数据, "tags": 标签列表}


# ===========================================
# 6. run_full_pipeline — 端到端完整导入管线
# ===========================================

def run_full_pipeline(chunk_text, source_file=""):
    """
    端到端的完整导入管线，不需要UI交互，一键完成：
    AI抽取 → 标签推断 → 查重预览 → 全部入库（居民+扩展字段+标签）

    参数：
        chunk_text  — 包含居民描述的文本块（字符串）
        source_file — 来源文件名（可选）

    返回值：
        dict：
            - imported:     int  成功导入的居民数（新增+更新）
            - tags_written: int  成功写入的标签数
            - errors:       list[str]  错误信息列表
            - preview:      list  预览数据（供参考）
    """
    结果 = {"imported": 0, "tags_written": 0, "errors": [], "preview": []}

    print("=" * 50)
    print(f"完整管线启动" + (f"（来源：{source_file}）" if source_file else ""))
    print("=" * 50)

    # ---- 第一步：AI 抽取居民信息 ----
    print("\n[1/4] AI抽取居民信息...")
    try:
        居民列表 = extract_residents(chunk_text, source_file=source_file)
    except (ValueError, FileNotFoundError) as e:
        错误信息 = f"AI抽取失败：{e}"
        print(f"  ❌ {错误信息}")
        结果["errors"].append(错误信息)
        return 结果
    except (MemoryError, KeyboardInterrupt):
        raise
    except Exception:
        错误信息 = "AI抽取过程发生未知异常"
        print(f"  ❌ {错误信息}")
        结果["errors"].append(错误信息)
        return 结果

    if not 居民列表:
        print("  ⚠ 未抽取出居民信息，管线终止")
        return 结果

    # 过滤无效记录（非dict或缺少姓名的空dict）
    居民列表 = _filter_valid_residents(居民列表)
    if not 居民列表:
        print("  ⚠ 过滤后无有效居民记录，管线终止")
        return 结果

    print(f"  抽取到 {len(居民列表)} 位居民")

    # 数据量上限检查（超过上限直接终止，不导入）
    if len(居民列表) > 500:
        错误信息 = f"抽取到 {len(居民列表)} 位居民，超过单次导入上限（500条），无法自动导入"
        print(f"  ⚠ {错误信息}")
        结果["errors"].append(错误信息)
        return 结果

    # ---- 第二步：标签推断 ----
    print("\n[2/4] 标签推断...")
    try:
        标签列表 = infer_tags(居民列表, chunk_text, source_file=source_file)
    except (ValueError, FileNotFoundError) as e:
        print(f"  ⚠ 标签推断失败：{e}，继续")
        标签列表 = []
    except (MemoryError, KeyboardInterrupt):
        raise
    except Exception:
        print(f"  ⚠ 标签推断发生未知异常，继续")
        标签列表 = []

    print(f"  推断出 {len(标签列表)} 条标签建议")

    # ---- 第三步：构建预览 ----
    print("\n[3/4] 构建预览...")
    try:
        预览数据 = build_preview(居民列表)
        结果["preview"] = 预览数据
    except (ValueError, sqlite3.Error) as e:
        print(f"  ⚠ 预览构建失败：{e}，继续")
        预览数据 = []
    except (MemoryError, KeyboardInterrupt):
        raise
    except Exception:
        print(f"  ⚠ 预览构建发生未知异常，继续")
        预览数据 = []

    有重复 = sum(1 for p in 预览数据 if p.get("has_duplicate"))
    print(f"  预览 {len(预览数据)} 位居民，其中 {有重复} 位有重复记录")

    # ---- 第四步：入库（居民+扩展字段+标签）----
    print("\n[4/4] 入库...")
    try:
        # import_residents 内部已支持 tags_list 参数，标签会在同一事务中写入
        导入结果 = import_residents(
            居民列表,
            source_file=source_file,
            tags_list=标签列表,
        )
        结果["imported"] = 导入结果.get("imported", 0) + 导入结果.get("updated", 0)
        if 导入结果.get("errors"):
            结果["errors"].extend(导入结果["errors"])

        # 统计标签写入数：入库成功时不回滚，所有关联标签都写了
        if 导入结果.get("imported", 0) > 0 or 导入结果.get("updated", 0) > 0:
            # 计算成功导入的居民对应的标签数
            成功导入的索引 = set()
            for idx, 居民 in enumerate(居民列表):
                # 居民列表中所有非 dict 的会被 import_residents 自动跳过
                # 其余默认 "add" 操作都会尝试写入
                成功导入的索引.add(idx)

            if 导入结果.get("errors"):
                # 有错误说明可能有回滚或部分失败，保守统计
                结果["tags_written"] = 0
            else:
                # 无错误，统计标签列表中属于成功导入居民的标签数
                for 标签 in 标签列表:
                    if 标签.get("resident_index") in 成功导入的索引:
                        结果["tags_written"] += 1

        print(f"  成功导入 {结果['imported']} 位居民，写入 {结果['tags_written']} 条标签")
    except (MemoryError, KeyboardInterrupt):
        raise
    except Exception as e:
        错误信息 = f"入库失败：{e}"
        print(f"  ❌ {错误信息}")
        结果["errors"].append(错误信息)
        return 结果

    print("\n" + "=" * 50)
    print(f"完整管线完成！导入 {结果['imported']} 位居民，"
          f"写入 {结果['tags_written']} 条标签")
    if 结果["errors"]:
        print(f"共 {len(结果['errors'])} 个错误")
    print("=" * 50)

    return 结果


# ===========================================
# __main__ — 直接运行本文件时的自测
# ===========================================

if __name__ == "__main__":
    # Windows GBK 终端兼容：强制 UTF-8 输出
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass

    OK = "[OK]"
    FAIL = "[FAIL]"
    WARN = "[WARN]"

    print("=" * 50)
    print("  导入管线模块 — 自测")
    print("=" * 50)
    print()

    # ---- 测试1：模块导入检查 ----
    print("【测试1】模块导入检查")
    try:
        from ai.extract import extract_residents
        from ai.tag_infer import infer_tags
        from db.database import get_connection
        from db.db_operations import (
            add_resident,
            add_tag,
            search_residents,
            update_resident,
            add_extra_field,
            update_extra_field,
        )
        print(f"  {OK} 所有依赖模块导入成功")
    except ImportError as e:
        print(f"  {FAIL} 模块导入失败：{e}")
    print()

    # ---- 测试2：公开函数检查 ----
    print("【测试2】公开函数检查")
    公开函数列表 = [
        ("dedup_check", dedup_check),
        ("build_preview", build_preview),
        ("import_tags", import_tags),
        ("import_residents", import_residents),
        ("run_pipeline", run_pipeline),
        ("run_full_pipeline", run_full_pipeline),
    ]
    for 函数名, 函数对象 in 公开函数列表:
        if callable(函数对象):
            print(f"  {OK} {函数名}() — 可调用")
        else:
            print(f"  {FAIL} {函数名}() — 不可调用或不存在")
    print()

    # ---- 测试3：空列表边界测试 ----
    print("【测试3】空列表边界测试")
    try:
        查重结果 = dedup_check([])
        assert 查重结果 == [], f"期望空列表，实际 {查重结果}"
        print(f"  {OK} dedup_check([]) 返回空列表")

        预览结果 = build_preview([])
        assert 预览结果 == [], f"期望空列表，实际 {预览结果}"
        print(f"  {OK} build_preview([]) 返回空列表")

        导入结果 = import_residents([])
        assert 导入结果["imported"] == 0
        assert 导入结果["skipped"] == 0
        print(f"  {OK} import_residents([]) 返回零统计")

        标签结果 = import_tags([], {})
        assert 标签结果["imported"] == 0
        assert 标签结果["skipped"] == 0
        print(f"  {OK} import_tags([], {{}}) 返回零统计")
    except Exception as e:
        print(f"  {FAIL} 边界测试异常：{e}")
    print()

    print("自测完成。")
