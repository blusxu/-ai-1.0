"""
社区AI网格助手 - 数据库操作模块

功能：
    第一部分：居民基础CRUD（模块1-3a）
        - add_resident    新增居民
        - get_resident    按id查询
        - update_resident 更新居民
        - delete_resident 软删除
        - search_residents 灵活搜索
        - count_residents  计数

    第二部分：动态字段 + 标签（后续补充）

设计原则：
    - 所有SQL使用参数化查询（?占位符），防止注入
    - 连接用 try/finally 确保关闭
    - 只操作 is_deleted=0 的记录（软删除）
    - 简单直接，新手可读
"""

import sqlite3
import re
from datetime import datetime
from db.database import get_connection, _encrypt_id_card, _decrypt_id_card


# ============================================================
# 居民表合法列名（用于 update_resident 校验）
# ============================================================

# 不允许通过 update_resident 直接修改的列
_READONLY_COLUMNS = {"id", "created_at", "is_deleted"}

# 居民表全部列名（用于校验 kwargs）
_RESIDENT_COLUMNS = {
    "id", "name", "gender", "birth_date", "birth_estimated",
    "age", "id_card", "phone", "address", "household",
    "grid_name", "source_file", "source_row", "note",
    "created_at", "updated_at", "is_deleted"
}


# ============================================================
# 1. 新增居民
# ============================================================

def add_resident(name, gender="未知", birth_date=None, birth_estimated=0,
                  age=None, id_card=None, phone=None, address=None,
                  household=None, grid_name=None, source_file=None,
                  source_row=None, note=None, conn=None):
    """
    新增一条居民记录。

    Args:
        name: 居民姓名（必需，非空字符串，长度 ≤ 100）
        gender: 性别，默认"未知"
        birth_date: 出生日期字符串（格式 YYYY-MM-DD）
        birth_estimated: 是否推算出生日期（0=精确，1=推算）
        age: 年龄（正整数或 None）
        id_card: 身份证号（18位，入库自动加密）
        phone: 联系电话（11位手机号）
        address: 住址
        household: 户籍信息
        grid_name: 所属网格名称
        source_file: 数据来源文件名
        source_row: 数据来源文件行号（整数或 None）
        note: 备注

    Returns:
        int: 新记录的id，失败返回 -1

    Raises:
        ValueError: 参数校验失败时抛出，附带中文提示
    """
    # --- 参数校验 ---
    # name: 必须是非空字符串，长度 ≤ 100
    if not isinstance(name, str) or not name.strip():
        raise ValueError("name 必须是非空字符串")
    if len(name) > 100:
        raise ValueError(f"name 长度不能超过100，当前长度：{len(name)}")

    # age: 必须是正整数或 None（排除 bool，因为 bool 是 int 的子类）
    if age is not None:
        if isinstance(age, bool) or not isinstance(age, int):
            raise ValueError(
                f"age 必须是正整数或 None，当前类型：{type(age).__name__}"
            )
        if age < 0:
            raise ValueError(f"age 不能为负数，当前值：{age}")

    # phone: 如果非空需匹配手机号格式（11位，1开头）
    if phone is not None and str(phone).strip():
        phone_str = str(phone).strip()
        if not re.match(r'^1[3-9]\d{9}$', phone_str):
            # 脱敏显示：只保留前3位+后4位
            _phone_masked = phone_str[:3] + "****" + phone_str[-4:] if len(phone_str) >= 7 else "***"
            raise ValueError(
                f"phone 格式不正确，需为11位手机号：{_phone_masked}"
            )
        phone = phone_str

    # id_card: 接受15-18位数字格式（自动去除非数字字符后判断）
    if id_card is not None and str(id_card).strip():
        id_card_str = str(id_card).strip()
        # 自动清洗：只保留数字和X/x
        纯字符 = ''.join(ch for ch in id_card_str if ch.isdigit() or ch.lower() == 'x')
        if len(纯字符) < 15 or len(纯字符) > 18:
            _id_masked = id_card_str[:3] + "****" + id_card_str[-4:] if len(id_card_str) >= 7 else "***"
            raise ValueError(
                f"id_card 格式不正确，当前{len(纯字符)}位（需为15-18位）：{_id_masked}"
            )
        id_card = 纯字符.upper()

    # birth_date: 如果非空需校验日期格式 YYYY-MM-DD
    if birth_date is not None and str(birth_date).strip():
        bd_str = str(birth_date).strip()
        try:
            datetime.strptime(bd_str, '%Y-%m-%d')
        except ValueError:
            # 脱敏显示：只保留年份
            _bd_masked = bd_str[:4] + "****" if len(bd_str) >= 4 else "***"
            raise ValueError(
                f"birth_date 格式不正确，需为 YYYY-MM-DD：{_bd_masked}"
            )
        birth_date = bd_str

    # source_row: 如果非空需为整数（排除 bool）
    if source_row is not None:
        if isinstance(source_row, bool) or not isinstance(source_row, int):
            raise ValueError(
                f"source_row 必须是整数或 None，当前类型：{type(source_row).__name__}"
            )

    # --- 加密敏感字段 ---
    encrypted_id_card = _encrypt_id_card(id_card) if id_card else id_card

    now = datetime.now().isoformat()
    own_conn = conn is None
    conn_obj = get_connection() if own_conn else conn
    try:
        cursor = conn_obj.execute(
            """
            INSERT INTO resident
                (name, gender, birth_date, birth_estimated, age,
                 id_card, phone, address, household, grid_name,
                 source_file, source_row, note, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (name, gender, birth_date, birth_estimated, age,
             encrypted_id_card, phone, address, household, grid_name,
             source_file, source_row, note, now, now)
        )
        if own_conn:
            conn_obj.commit()
        return cursor.lastrowid
    except sqlite3.Error:
        return -1
    finally:
        if own_conn:
            conn_obj.close()


# ============================================================
# 2. 按id查询居民
# ============================================================

def get_resident(resident_id):
    """
    按id查询单条居民记录。

    Args:
        resident_id: 居民id

    Returns:
        dict 或 None: 找到返回字典，找不到返回 None
    """
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM resident WHERE id = ? AND is_deleted = 0",
            (resident_id,)
        ).fetchone()
        if row is None:
            return None
        result = dict(row)
        # 解密身份证号
        if result.get("id_card"):
            result["id_card"] = _decrypt_id_card(result["id_card"])
        return result
    except sqlite3.Error:
        return None
    finally:
        conn.close()


# ============================================================
# 3. 更新居民
# ============================================================

def update_resident(resident_id, conn=None, **kwargs):
    """
    更新居民信息。

    Args:
        resident_id: 居民id
        **kwargs: 要更新的列名和值，例如 name="新名字", age=30
                  自动忽略 id、created_at、is_deleted 列

    Returns:
        bool: 更新成功返回 True，没有合法字段或无匹配记录返回 False
    """
    # 过滤掉不允许修改的列和不存在的列
    valid_kwargs = {}
    for key, value in kwargs.items():
        if key in _READONLY_COLUMNS:
            continue
        if key not in _RESIDENT_COLUMNS:
            continue
        # id_card 字段自动加密
        if key == "id_card" and value:
            value = _encrypt_id_card(value)
        valid_kwargs[key] = value

    if not valid_kwargs:
        return False

    # 自动更新 updated_at
    valid_kwargs["updated_at"] = datetime.now().isoformat()

    # 构建 SET 子句（参数化查询）
    # 列名来源为白名单 _RESIDENT_COLUMNS，安全，非注入风险
    set_clauses = [f"{key} = ?" for key in valid_kwargs]
    values = list(valid_kwargs.values())
    values.append(resident_id)

    sql = f"UPDATE resident SET {', '.join(set_clauses)} WHERE id = ? AND is_deleted = 0"

    own_conn = conn is None
    conn_obj = get_connection() if own_conn else conn
    try:
        cursor = conn_obj.execute(sql, values)
        if own_conn:
            conn_obj.commit()
        return cursor.rowcount > 0
    except sqlite3.Error:
        return False
    finally:
        if own_conn:
            conn_obj.close()


# ============================================================
# 4. 软删除居民
# ============================================================

def delete_resident(resident_id):
    """
    软删除居民（将 is_deleted 设为 1）。

    Args:
        resident_id: 居民id

    Returns:
        bool: 删除成功返回 True，记录不存在或已删除返回 False
    """
    now = datetime.now().isoformat()
    conn = get_connection()
    try:
        cursor = conn.execute(
            "UPDATE resident SET is_deleted = 1, updated_at = ? WHERE id = ? AND is_deleted = 0",
            (now, resident_id)
        )
        conn.commit()
        return cursor.rowcount > 0
    except sqlite3.Error:
        return False
    finally:
        conn.close()


# ============================================================
# 5a. 搜索条件构建（公共函数）
# ============================================================

def _build_resident_where_clause(name=None, gender=None, min_age=None,
                                   max_age=None, grid_name=None,
                                   tag_name=None, keyword=None):
    """
    构建居民搜索的 WHERE 条件片段。

    供 search_residents 和 count_residents 复用，确保搜索逻辑一致。

    Args:
        name: 姓名模糊匹配
        gender: 性别精确匹配
        min_age: 最小年龄
        max_age: 最大年龄
        grid_name: 所属网格精确匹配
        tag_name: 标签名
        keyword: 多字段关键词搜索

    Returns:
        (where_parts, params): where_parts 是条件字符串列表，params 是参数值列表
    """
    conditions = ["is_deleted = 0"]
    params = []

    if tag_name:
        conditions.append("t.tag_name = ?")
        params.append(tag_name)

    if name:
        conditions.append("name LIKE ?")
        params.append(f"%{name}%")

    if gender:
        conditions.append("gender = ?")
        params.append(gender)

    if min_age is not None:
        conditions.append("age >= ?")
        params.append(min_age)

    if max_age is not None:
        conditions.append("age <= ?")
        params.append(max_age)

    if grid_name:
        conditions.append("grid_name = ?")
        params.append(grid_name)

    if keyword:
        conditions.append(
            "(name LIKE ? OR address LIKE ? OR phone LIKE ? OR note LIKE ?)"
        )
        kw = f"%{keyword}%"
        params.extend([kw, kw, kw, kw])

    return conditions, params


# ============================================================
# 5. 灵活搜索居民
# ============================================================

def search_residents(name=None, gender=None, min_age=None, max_age=None,
                      grid_name=None, tag_name=None, keyword=None,
                      limit=200, offset=0, sort_by=None, sort_order="desc"):
    """
    灵活搜索居民。

    Args:
        name: 姓名模糊匹配（LIKE %关键词%）
        gender: 性别精确匹配
        min_age: 最小年龄（≥ 0）
        max_age: 最大年龄（≥ min_age）
        grid_name: 所属网格精确匹配
        tag_name: 标签名（需要JOIN tag表）
        keyword: 关键词，在name、address、phone、note中模糊搜索
        limit: 返回条数上限，默认200，最大1000
        offset: 分页偏移量（≥ 0）

    Returns:
        list[dict]: 居民字典列表，数据库异常返回空列表

    Raises:
        ValueError: 参数校验失败时抛出
    """
    # --- 边界校验 ---
    if not isinstance(limit, int) or isinstance(limit, bool):
        raise ValueError(f"limit 必须为整数，当前类型：{type(limit).__name__}")
    if limit <= 0:
        raise ValueError(f"limit 必须为正整数，当前值：{limit}")
    if limit > 1000:
        raise ValueError(f"limit 不能超过1000，当前值：{limit}")

    if not isinstance(offset, int) or isinstance(offset, bool):
        raise ValueError(f"offset 必须为整数，当前类型：{type(offset).__name__}")
    if offset < 0:
        raise ValueError(f"offset 不能为负数，当前值：{offset}")

    if min_age is not None:
        if isinstance(min_age, bool) or not isinstance(min_age, int):
            raise ValueError(
                f"min_age 必须为整数，当前类型：{type(min_age).__name__}"
            )
        if min_age < 0:
            raise ValueError(f"min_age 不能为负数，当前值：{min_age}")

    if max_age is not None:
        if isinstance(max_age, bool) or not isinstance(max_age, int):
            raise ValueError(
                f"max_age 必须为整数，当前类型：{type(max_age).__name__}"
            )
        if max_age < 0:
            raise ValueError(f"max_age 不能为负数，当前值：{max_age}")

    if min_age is not None and max_age is not None and min_age > max_age:
        raise ValueError(
            f"min_age({min_age}) 不能大于 max_age({max_age})"
        )

    conn = get_connection()
    try:
        # 基础查询
        if tag_name:
            sql = "SELECT DISTINCT r.* FROM resident r JOIN tag t ON r.id = t.resident_id"
        else:
            sql = "SELECT * FROM resident"

        # 使用公共函数构建 WHERE 条件
        where_parts, params = _build_resident_where_clause(
            name=name, gender=gender, min_age=min_age, max_age=max_age,
            grid_name=grid_name, tag_name=tag_name, keyword=keyword
        )

        if where_parts:
            sql += " WHERE " + " AND ".join(where_parts)

        # 排序和分页（支持自定义排序字段和方向，防止排序发生在limit截断之后）
        if sort_by and sort_by in ("age", "name", "created_at"):
            col = f"r.{sort_by}" if tag_name else sort_by
            direction = "DESC" if sort_order == "desc" else "ASC"
            sql += f" ORDER BY {col} {direction}"
        else:
            sql += " ORDER BY r.id DESC" if tag_name else " ORDER BY id DESC"
        sql += " LIMIT ? OFFSET ?"
        params.append(limit)
        params.append(offset)

        rows = conn.execute(sql, params).fetchall()
        results = [dict(row) for row in rows]
        # 解密每条记录的身份证号
        for result in results:
            if result.get("id_card"):
                result["id_card"] = _decrypt_id_card(result["id_card"])
        return results
    except sqlite3.Error:
        return []
    finally:
        conn.close()


# ============================================================
# 6. 计数
# ============================================================

def count_residents(**conditions):
    """
    统计符合条件的居民人数。
    参数同 search_residents（不含 limit/offset）。

    Args:
        name: 姓名模糊匹配
        gender: 性别精确匹配
        min_age: 最小年龄（≥ 0）
        max_age: 最大年龄（≥ min_age）
        grid_name: 所属网格精确匹配
        tag_name: 标签名
        keyword: 多字段关键词搜索

    Returns:
        int: 符合条件的人数，数据库异常返回 0

    Raises:
        ValueError: 参数校验失败时抛出
    """
    # 提取参数（支持 keyword arguments 也支持显式命名参数）
    name = conditions.get("name")
    gender = conditions.get("gender")
    min_age = conditions.get("min_age")
    max_age = conditions.get("max_age")
    grid_name = conditions.get("grid_name")
    tag_name = conditions.get("tag_name")
    keyword = conditions.get("keyword")

    # --- 边界校验 ---
    if min_age is not None:
        if isinstance(min_age, bool) or not isinstance(min_age, int):
            raise ValueError(
                f"min_age 必须为整数，当前类型：{type(min_age).__name__}"
            )
        if min_age < 0:
            raise ValueError(f"min_age 不能为负数，当前值：{min_age}")

    if max_age is not None:
        if isinstance(max_age, bool) or not isinstance(max_age, int):
            raise ValueError(
                f"max_age 必须为整数，当前类型：{type(max_age).__name__}"
            )
        if max_age < 0:
            raise ValueError(f"max_age 不能为负数，当前值：{max_age}")

    if min_age is not None and max_age is not None and min_age > max_age:
        raise ValueError(
            f"min_age({min_age}) 不能大于 max_age({max_age})"
        )

    conn = get_connection()
    try:
        # 基础查询
        if tag_name:
            sql = "SELECT COUNT(DISTINCT r.id) FROM resident r JOIN tag t ON r.id = t.resident_id"
        else:
            sql = "SELECT COUNT(*) FROM resident"

        # 使用公共函数构建 WHERE 条件
        where_parts, params = _build_resident_where_clause(
            name=name, gender=gender, min_age=min_age, max_age=max_age,
            grid_name=grid_name, tag_name=tag_name, keyword=keyword
        )

        if where_parts:
            sql += " WHERE " + " AND ".join(where_parts)

        row = conn.execute(sql, params).fetchone()
        return row[0]
    except sqlite3.Error:
        return 0
    finally:
        conn.close()


# ============================================================
# 模块1-3b：动态字段 + 标签操作
# ============================================================

# ============================================================
# 动态扩展字段（resident_extra 表）
# ============================================================

def add_extra_field(resident_id, field_key, field_value,
                    category=None, source_type="document", conn=None):
    """
    为指定居民添加一个扩展字段。

    Args:
        resident_id: 居民id
        field_key: 字段键名（例如 "是否独居"、"收入来源"）
        field_value: 字段值（例如 "是"、"退休金"）
        category: 字段分类（可选，例如 "收入信息"、"居住状态"）
        source_type: 来源类型，必须是 "document" 或 "ai_guess"

    Returns:
        int: 新扩展字段的id（resident_id 不存在时返回 -1）
    """
    # 校验 source_type（只允许 document 和 ai_guess）
    # 注意：扩展字段的来源只有"文档解析"和"AI推测"两种，
    # 不包含 "manual"，因为手动录入的扩展字段直接存 resident 表的固定列即可，
    # 不需要走 resident_extra 动态扩展机制。
    if source_type not in ("document", "ai_guess"):
        return -1

    own_conn = conn is None
    conn_obj = get_connection() if own_conn else conn
    try:
        # 先检查居民是否存在
        row = conn_obj.execute(
            "SELECT id FROM resident WHERE id = ? AND is_deleted = 0",
            (resident_id,)
        ).fetchone()
        if row is None:
            return -1

        now = datetime.now().isoformat()
        cursor = conn_obj.execute(
            """
            INSERT INTO resident_extra
                (resident_id, field_key, field_value, category, source_type, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (resident_id, field_key, field_value, category, source_type, now)
        )
        if own_conn:
            conn_obj.commit()
        return cursor.lastrowid
    except sqlite3.Error:
        return -1
    finally:
        if own_conn:
            conn_obj.close()


def get_extra_fields(resident_id, category=None, conn=None):
    """
    获取某居民的所有扩展字段。

    Args:
        resident_id: 居民id
        category: 可选，只返回指定分类下的字段
        conn: 可选，外部传入的数据库连接。传入后由调用方负责关闭

    Returns:
        list[dict]: 扩展字段字典列表，按 created_at 降序排列
    """
    own_conn = conn is None
    conn_obj = get_connection() if own_conn else conn
    try:
        if category:
            rows = conn_obj.execute(
                """
                SELECT * FROM resident_extra
                WHERE resident_id = ? AND category = ?
                ORDER BY created_at DESC
                """,
                (resident_id, category)
            ).fetchall()
        else:
            rows = conn_obj.execute(
                """
                SELECT * FROM resident_extra
                WHERE resident_id = ?
                ORDER BY created_at DESC
                """,
                (resident_id,)
            ).fetchall()
        return [dict(row) for row in rows]
    except sqlite3.Error:
        return []
    finally:
        if own_conn:
            conn_obj.close()


def update_extra_field(extra_id, field_value, source_type=None, conn=None):
    """
    更新扩展字段的值和/或来源类型。

    Args:
        extra_id: 扩展字段记录的id
        field_value: 新的字段值
        source_type: 可选，新的来源类型（"document" 或 "ai_guess"）
        conn: 可选，外部传入的数据库连接。传入后由调用方负责提交和关闭

    Returns:
        bool: 是否更新成功
    """
    # 如果传了 source_type，先校验
    if source_type is not None and source_type not in ("document", "ai_guess"):
        return False

    own_conn = conn is None
    conn_obj = get_connection() if own_conn else conn
    try:
        if source_type is not None:
            cursor = conn_obj.execute(
                "UPDATE resident_extra SET field_value = ?, source_type = ? WHERE id = ?",
                (field_value, source_type, extra_id)
            )
        else:
            cursor = conn_obj.execute(
                "UPDATE resident_extra SET field_value = ? WHERE id = ?",
                (field_value, extra_id)
            )
        if own_conn:
            conn_obj.commit()
        return cursor.rowcount > 0
    except sqlite3.Error:
        return False
    finally:
        if own_conn:
            conn_obj.close()


def delete_extra_field(extra_id):
    """
    真删除扩展字段（物理删除，不可恢复）。

    Args:
        extra_id: 扩展字段记录的id

    Returns:
        bool: 是否删除成功
    """
    conn = get_connection()
    try:
        cursor = conn.execute(
            "DELETE FROM resident_extra WHERE id = ?",
            (extra_id,)
        )
        conn.commit()
        return cursor.rowcount > 0
    except sqlite3.Error:
        return False
    finally:
        conn.close()


# ============================================================
# 标签操作（tag 表）
# ============================================================

def add_tag(resident_id, tag_name, source_type, confidence=1.0, evidence=None, conn=None):
    """
    为居民打标签。

    Args:
        resident_id: 居民id
        tag_name: 标签名称
        source_type: 来源类型，必须是 "document" / "ai_guess" / "manual" 之一
        confidence: 置信度 0~1（ai_guess 时建议填写）
        evidence: 判定依据原文（可选）
        conn: 可选，外部传入的数据库连接。传入后由调用方负责提交和关闭

    Returns:
        int: 新标签记录的id（resident_id 不存在时返回 -1）

    Raises:
        ValueError: source_type 不合法时抛出，附带中文提示
    """
    # 校验 source_type 三态（非法时抛 ValueError）
    ALLOWED_SOURCE_TYPES = ("document", "ai_guess", "manual")
    if source_type not in ALLOWED_SOURCE_TYPES:
        raise ValueError(
            f"source_type 不合法：'{source_type}'。"
            f"必须是 'document' / 'ai_guess' / 'manual' 之一。"
        )

    own_conn = conn is None
    conn_obj = get_connection() if own_conn else conn
    try:
        # 先检查居民是否存在
        row = conn_obj.execute(
            "SELECT id FROM resident WHERE id = ? AND is_deleted = 0",
            (resident_id,)
        ).fetchone()
        if row is None:
            return -1

        now = datetime.now().isoformat()
        cursor = conn_obj.execute(
            """
            INSERT INTO tag
                (resident_id, tag_name, source_type, confidence, evidence, confirmed, created_at)
            VALUES (?, ?, ?, ?, ?, 0, ?)
            """,
            (resident_id, tag_name, source_type, confidence, evidence, now)
        )
        if own_conn:
            conn_obj.commit()
        return cursor.lastrowid
    except sqlite3.Error:
        return -1
    finally:
        if own_conn:
            conn_obj.close()


def get_tags(resident_id, source_type=None, confirmed=None):
    """
    获取某居民的所有标签。

    Args:
        resident_id: 居民id
        source_type: 可选，按来源类型筛选（"document" / "ai_guess" / "manual"）
        confirmed: 可选，按确认状态筛选（0=未确认，1=已确认）

    Returns:
        list[dict]: 标签字典列表，按 created_at 降序排列
    """
    conn = get_connection()
    try:
        where_parts = ["resident_id = ?"]
        params = [resident_id]

        if source_type is not None:
            where_parts.append("source_type = ?")
            params.append(source_type)

        if confirmed is not None:
            where_parts.append("confirmed = ?")
            params.append(confirmed)

        where_clause = " AND ".join(where_parts)
        sql = f"SELECT * FROM tag WHERE {where_clause} ORDER BY created_at DESC"
        rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]
    except sqlite3.Error:
        return []
    finally:
        conn.close()


def confirm_tag(tag_id):
    """
    确认标签：将 confirmed 字段设为 1。

    幂等性保护：已确认的标签（confirmed=1）不会重复更新，返回 False。

    Args:
        tag_id: 标签记录的id

    Returns:
        bool: 确认成功返回 True，标签不存在或已确认返回 False
    """
    conn = get_connection()
    try:
        cursor = conn.execute(
            "UPDATE tag SET confirmed = 1 WHERE id = ? AND confirmed = 0",
            (tag_id,)
        )
        conn.commit()
        return cursor.rowcount > 0
    except sqlite3.Error:
        return False
    finally:
        conn.close()


def delete_tag(tag_id):
    """
    真删除标签（物理删除，不可恢复）。

    Args:
        tag_id: 标签记录的id

    Returns:
        bool: 是否删除成功
    """
    conn = get_connection()
    try:
        cursor = conn.execute(
            "DELETE FROM tag WHERE id = ?",
            (tag_id,)
        )
        conn.commit()
        return cursor.rowcount > 0
    except sqlite3.Error:
        return False
    finally:
        conn.close()


# ============================================================
# 标签字典操作（tag_dict 表）
# ============================================================

def get_all_tag_names():
    """
    获取所有标签字典条目。

    Returns:
        list[dict]: 每个字典含 tag_name / description / is_sensitive / is_builtin
    """
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT id, tag_name, description, is_sensitive, is_builtin FROM tag_dict ORDER BY id"
        ).fetchall()
        return [dict(row) for row in rows]
    except sqlite3.Error:
        return []
    finally:
        conn.close()


def add_custom_tag(tag_name, description=None):
    """
    用户自定义新标签（加入标签字典）。

    特性：
        - is_builtin = 0（非预置）
        - is_sensitive = 0（非敏感）
        - 使用 INSERT OR IGNORE 防止重复添加
        - 标签已存在时返回已有记录的id

    Args:
        tag_name: 标签名称
        description: 标签描述（可选）

    Returns:
        int: 标签在 tag_dict 中的id（新建或已存在的）
    """
    conn = get_connection()
    try:
        now = datetime.now().isoformat()

        # 先尝试插入（防重复）
        conn.execute(
            """
            INSERT OR IGNORE INTO tag_dict
                (tag_name, description, is_sensitive, is_builtin, created_at)
            VALUES (?, ?, 0, 0, ?)
            """,
            (tag_name, description, now)
        )
        conn.commit()

        # 无论新建还是已存在，取回id
        row = conn.execute(
            "SELECT id FROM tag_dict WHERE tag_name = ?",
            (tag_name,)
        ).fetchone()
        if row:
            return row["id"]
        return -1
    except sqlite3.Error:
        return -1
    finally:
        conn.close()


# ============================================================
# 批量查询函数（避免N+1查询问题）
# ============================================================

def get_residents_by_ids(resident_ids):
    """
    批量获取居民完整数据（一次查询，避免N+1）。

    Args:
        resident_ids: list[int]，居民ID列表

    Returns:
        list[dict]: 居民字典列表

    Raises:
        ValueError: resident_ids 为空时抛出
    """
    if not resident_ids:
        return []

    conn = get_connection()
    try:
        placeholders = ",".join(["?"] * len(resident_ids))
        sql = f"SELECT * FROM resident WHERE id IN ({placeholders}) AND is_deleted = 0"
        rows = conn.execute(sql, resident_ids).fetchall()
        results = [dict(row) for row in rows]
        # 解密身份证号
        for result in results:
            if result.get("id_card"):
                result["id_card"] = _decrypt_id_card(result["id_card"])
        return results
    except sqlite3.Error:
        return []
    finally:
        conn.close()


def get_tags_batch(resident_ids):
    """
    批量获取多个居民的标签（一次查询，避免N+1问题）。

    Args:
        resident_ids: list[int]，居民ID列表

    Returns:
        dict[int, list[dict]]: {resident_id: [标签dict, ...]}
    """
    if not resident_ids:
        return {}

    conn = get_connection()
    try:
        placeholders = ",".join(["?"] * len(resident_ids))
        sql = f"SELECT * FROM tag WHERE resident_id IN ({placeholders}) ORDER BY created_at DESC"
        rows = conn.execute(sql, resident_ids).fetchall()
        result = {}
        for row in rows:
            d = dict(row)
            rid = d["resident_id"]
            if rid not in result:
                result[rid] = []
            result[rid].append(d)
        return result
    except sqlite3.Error:
        return {}
    finally:
        conn.close()


def get_extra_fields_batch(resident_ids):
    """
    批量获取多个居民的扩展字段（一次查询，避免N+1问题）。

    Args:
        resident_ids: list[int]，居民ID列表

    Returns:
        dict[int, list[dict]]: {resident_id: [扩展字段dict, ...]}
    """
    if not resident_ids:
        return {}

    conn = get_connection()
    try:
        placeholders = ",".join(["?"] * len(resident_ids))
        sql = f"SELECT * FROM resident_extra WHERE resident_id IN ({placeholders}) ORDER BY created_at DESC"
        rows = conn.execute(sql, resident_ids).fetchall()
        result = {}
        for row in rows:
            d = dict(row)
            rid = d["resident_id"]
            if rid not in result:
                result[rid] = []
            result[rid].append(d)
        return result
    except sqlite3.Error:
        return {}
    finally:
        conn.close()


# ============================================================
# 多标签AND查询函数（数据库层面做交集，避免Python内存交集因limit截断而遗漏）
# ============================================================

def multi_tag_count_residents(name=None, gender=None, min_age=None,
                               max_age=None, grid_name=None,
                               tags=None, keyword=None):
    """
    多标签AND交集计数 — 在数据库层面用 EXISTS 子查询完成。
    不受 search_residents 的 limit=1000 限制，计数准确。

    Args:
        name: 姓名模糊匹配
        gender: 性别精确匹配
        min_age: 最小年龄
        max_age: 最大年龄
        grid_name: 所属网格精确匹配
        tags: list[str]，标签名列表（AND逻辑）
        keyword: 多字段关键词搜索

    Returns:
        int: 同时拥有所有指定标签的居民人数
    """
    if not tags:
        return 0

    conn = get_connection()
    try:
        # 非标签条件
        conditions = ["r.is_deleted = 0"]
        params = []

        if name:
            conditions.append("r.name LIKE ?")
            params.append(f"%{name}%")
        if gender:
            conditions.append("r.gender = ?")
            params.append(gender)
        if min_age is not None:
            conditions.append("r.age >= ?")
            params.append(min_age)
        if max_age is not None:
            conditions.append("r.age <= ?")
            params.append(max_age)
        if grid_name:
            conditions.append("r.grid_name = ?")
            params.append(grid_name)
        if keyword:
            conditions.append(
                "(r.name LIKE ? OR r.address LIKE ? OR r.phone LIKE ? OR r.note LIKE ?)"
            )
            kw = f"%{keyword}%"
            params.extend([kw, kw, kw, kw])

        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""

        # 每个标签一个 EXISTS 子查询
        tag_parts = []
        for tag in tags:
            tag_parts.append(
                "EXISTS(SELECT 1 FROM tag t WHERE t.resident_id = r.id AND t.tag_name = ?)"
            )
            params.append(tag)

        tag_where = " AND " + " AND ".join(tag_parts)

        sql = f"SELECT COUNT(DISTINCT r.id) FROM resident r{where_clause}{tag_where}"
        row = conn.execute(sql, params).fetchone()
        return row[0]
    except sqlite3.Error:
        return 0
    finally:
        conn.close()


def multi_tag_search_ids(name=None, gender=None, min_age=None,
                          max_age=None, grid_name=None,
                          tags=None, keyword=None,
                          sort_by=None, sort_order="desc",
                          limit=None, offset=0):
    """
    多标签AND交集查ID — 返回同时满足所有标签的居民ID列表。
    在数据库层面完成交集，不受 limit 截断影响交集正确性。

    Args:
        name/gender/min_age/max_age/grid_name/keyword: 同 search_residents
        tags: list[str]，标签名列表（AND逻辑）
        sort_by: "age"|"name"|"created_at"|None（默认按id降序）
        sort_order: "asc"|"desc"
        limit: 返回上限（None表示不限制）
        offset: 偏移量

    Returns:
        list[int]: 居民ID列表
    """
    if not tags:
        return []

    conn = get_connection()
    try:
        conditions = ["r.is_deleted = 0"]
        params = []

        if name:
            conditions.append("r.name LIKE ?")
            params.append(f"%{name}%")
        if gender:
            conditions.append("r.gender = ?")
            params.append(gender)
        if min_age is not None:
            conditions.append("r.age >= ?")
            params.append(min_age)
        if max_age is not None:
            conditions.append("r.age <= ?")
            params.append(max_age)
        if grid_name:
            conditions.append("r.grid_name = ?")
            params.append(grid_name)
        if keyword:
            conditions.append(
                "(r.name LIKE ? OR r.address LIKE ? OR r.phone LIKE ? OR r.note LIKE ?)"
            )
            kw = f"%{keyword}%"
            params.extend([kw, kw, kw, kw])

        where_clause = " WHERE " + " AND ".join(conditions) if conditions else ""

        # 每个标签一个 EXISTS 子查询
        tag_parts = []
        for tag in tags:
            tag_parts.append(
                "EXISTS(SELECT 1 FROM tag t WHERE t.resident_id = r.id AND t.tag_name = ?)"
            )
            params.append(tag)

        tag_where = " AND " + " AND ".join(tag_parts)

        # 排序
        if sort_by and sort_by in ("age", "name", "created_at"):
            col = f"r.{sort_by}"
            direction = "DESC" if sort_order == "desc" else "ASC"
            order = f" ORDER BY {col} {direction}"
        else:
            order = " ORDER BY r.id DESC"

        sql = f"SELECT DISTINCT r.id FROM resident r{where_clause}{tag_where}{order}"

        if limit is not None:
            sql += " LIMIT ? OFFSET ?"
            params.extend([limit, offset])

        rows = conn.execute(sql, params).fetchall()
        return [row[0] for row in rows]
    except sqlite3.Error:
        return []
    finally:
        conn.close()
