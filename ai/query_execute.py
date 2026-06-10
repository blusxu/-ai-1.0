# ai/query_execute.py — 查询意图 -> 数据库查询 -> 大白话结果
# 本模块只负责"执行查询+格式化结果"这一件事，不涉及意图理解、不涉及AI。
#
# 用法：
#     from ai.query_execute import execute_query
#     结果 = execute_query(意图)
#     print(结果["message"])   # 给用户看的大白话
#     print(结果["total"])     # 程序统计的人数

import sys
import os

# 确保项目根目录在 sys.path 中（支持直接运行本文件测试）
_项目根 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _项目根 not in sys.path:
    sys.path.insert(0, _项目根)

from db.db_operations import (
    search_residents,
    count_residents,
    get_residents_by_ids,
    get_tags_batch,
    get_extra_fields_batch,
    multi_tag_count_residents,
    multi_tag_search_ids,
)


# ============================================================
# 公共工具函数
# ============================================================

def _query_residents(conditions, limit=1000, sort_by=None, sort_order="desc"):
    """
    根据条件查询居民列表，自动处理多标签AND逻辑。

    多标签AND时使用数据库层面 EXISTS 子查询做交集，
    不受 search_residents 的 limit=1000 限制，不会遗漏应命中的居民。

    排序在数据库查询时完成（ORDER BY + LIMIT），
    而不是在 Python 中对截断后的结果排序，保证排序正确。

    参数：
        conditions: 查询条件 dict，来自 intent["conditions"]
        limit: 返回上限
        sort_by: "age"|"name"|"created_at"|None
        sort_order: "asc"|"desc"

    返回值：
        list[dict]: 居民字典列表
    """
    tags = conditions.get("tags", [])

    # 无标签或单标签：直接用 search_residents
    if len(tags) <= 1:
        tag_name = tags[0] if tags else None
        return search_residents(
            name=conditions.get("name"),
            gender=conditions.get("gender"),
            min_age=conditions.get("min_age"),
            max_age=conditions.get("max_age"),
            grid_name=conditions.get("grid_name"),
            tag_name=tag_name,
            keyword=conditions.get("keyword"),
            limit=limit,
            offset=0,
            sort_by=sort_by,
            sort_order=sort_order,
        )

    # 多标签AND逻辑（交集）：
    # 使用数据库层面 EXISTS 子查询完成交集和排序，不再受 1000 条截断影响
    匹配id = multi_tag_search_ids(
        name=conditions.get("name"),
        gender=conditions.get("gender"),
        min_age=conditions.get("min_age"),
        max_age=conditions.get("max_age"),
        grid_name=conditions.get("grid_name"),
        tags=tags,
        keyword=conditions.get("keyword"),
        sort_by=sort_by,
        sort_order=sort_order,
        limit=limit,
        offset=0,
    )

    if not 匹配id:
        return []

    # 用匹配到的ID批量获取完整居民数据
    居民列表 = get_residents_by_ids(匹配id)

    # get_residents_by_ids 用 WHERE id IN (...) 查询，返回顺序不保证与匹配id一致
    # （SQLite 实际按 id 顺序返回），会丢掉上面 multi_tag_search_ids 排好的顺序。
    # 这里按 匹配id 的顺序重新排列，保证多标签查询的排序结果正确。
    id到居民 = {r["id"]: r for r in 居民列表}
    return [id到居民[i] for i in 匹配id if i in id到居民]


def _count_for_conditions(conditions):
    """
    根据条件统计人数，自动处理多标签AND逻辑。

    多标签AND时使用数据库层面 EXISTS 子查询做 COUNT，
    保证计数准确且不受 limit 限制。

    参数：
        conditions: 查询条件 dict

    返回值：
        int: 符合条件的人数
    """
    tags = conditions.get("tags", [])

    # 无标签或单标签：直接用 count_residents
    if len(tags) <= 1:
        tag_name = tags[0] if tags else None
        return count_residents(
            name=conditions.get("name"),
            gender=conditions.get("gender"),
            min_age=conditions.get("min_age"),
            max_age=conditions.get("max_age"),
            grid_name=conditions.get("grid_name"),
            tag_name=tag_name,
            keyword=conditions.get("keyword"),
        )

    # 多标签AND：使用数据库层面SQL COUNT，不受limit限制
    return multi_tag_count_residents(
        name=conditions.get("name"),
        gender=conditions.get("gender"),
        min_age=conditions.get("min_age"),
        max_age=conditions.get("max_age"),
        grid_name=conditions.get("grid_name"),
        tags=tags,
        keyword=conditions.get("keyword"),
    )


def _sort_residents(居民列表, sort_by, sort_order):
    """
    在Python中对居民列表排序。

    search_residents 固定按 id DESC 排序，
    如果 intent 指定了不同的排序字段，在这里重新排。

    参数：
        居民列表: list[dict]
        sort_by: "age" | "name" | "created_at" | None
        sort_order: "asc" | "desc"

    返回值：
        list[dict]: 排序后的列表（原地排序，也返回引用）
    """
    if not sort_by or not 居民列表:
        return 居民列表

    是否倒序 = (sort_order == "desc")

    if sort_by == "age":
        # age 可能为 None，None 排到最后
        居民列表.sort(
            key=lambda r: (r.get("age") is None, r.get("age") or 0),
            reverse=是否倒序
        )
    elif sort_by == "name":
        居民列表.sort(
            key=lambda r: r.get("name") or "",
            reverse=是否倒序
        )
    elif sort_by == "created_at":
        居民列表.sort(
            key=lambda r: r.get("created_at") or "",
            reverse=是否倒序
        )

    return 居民列表


# ============================================================
# 格式化函数
# ============================================================

def _format_resident_brief(r):
    """
    格式化单个居民的简要信息（一行）。

    格式示例：
        "张三，男，68岁，住幸福小区3栋201"

    参数：
        r: 居民 dict

    返回值：
        str: 简要描述
    """
    姓名 = r.get("name", "未知")
    性别 = r.get("gender", "未知")
    年龄 = r.get("age", "?")
    年龄文本 = f"{年龄}岁" if 年龄 is not None else "年龄未知"
    地址 = r.get("address", "") or "地址未知"

    return f"{姓名}，{性别}，{年龄文本}，住{地址}"


def _format_resident_detail(r, tags, extras):
    """
    格式化单个居民的详细信息（多行档案）。

    参数：
        r: 居民 dict
        tags: list[dict]，来自 get_tags() 的返回值
        extras: list[dict]，来自 get_extra_fields() 的返回值

    返回值：
        str: 详细档案文本
    """
    行列表 = []

    # 基本信息
    姓名 = r.get("name", "未知")
    性别 = r.get("gender", "未知")
    年龄 = r.get("age", "?")
    年龄文本 = f"{年龄}岁" if 年龄 is not None else "年龄未知"
    地址 = r.get("address", "") or "未登记"
    网格 = r.get("grid_name", "") or "未分配"
    电话 = r.get("phone", "") or "未登记"

    行列表.append(f"【{姓名}】")
    行列表.append(f"  性别：{性别}")
    行列表.append(f"  年龄：{年龄文本}")
    行列表.append(f"  地址：{地址}")
    行列表.append(f"  网格：{网格}")
    行列表.append(f"  电话：{电话}")

    # 标签
    if tags:
        标签名列表 = []
        for t in tags:
            标签名 = t.get("tag_name", "")
            来源 = t.get("source_type", "")
            已确认 = t.get("confirmed", 0)
            if 来源 == "ai_guess" and not 已确认:
                标签名列表.append(f"{标签名}（AI推测，待确认）")
            elif 来源 == "ai_guess" and 已确认:
                标签名列表.append(f"{标签名}（AI推测，已确认）")
            else:
                标签名列表.append(标签名)
        行列表.append(f"  标签：{'、'.join(标签名列表)}")
    else:
        行列表.append("  标签：无")

    # 扩展字段
    if extras:
        行列表.append("  扩展信息：")
        for e in extras:
            键 = e.get("field_key", "")
            值 = e.get("field_value", "")
            来源 = e.get("source_type", "")
            if 来源 == "ai_guess":
                行列表.append(f"    {键}：{值}（AI推测）")
            else:
                行列表.append(f"    {键}：{值}")
    else:
        行列表.append("  扩展信息：无")

    return "\n".join(行列表)


def _check_ai_guess_tags(residents):
    """
    检查居民列表中是否存在AI推测且未确认的标签。

    使用批量查询（get_tags_batch）一次获取所有居民的标签，
    避免对每个居民单独查询（N+1问题）。

    参数：
        residents: list[dict]，居民列表

    返回值：
        bool: 存在未确认的AI推测标签时返回 True
    """
    if not residents:
        return False

    ids = [r["id"] for r in residents]
    try:
        tags_by_id = get_tags_batch(ids)
    except Exception:
        return False

    for tags in tags_by_id.values():
        for t in tags:
            if t.get("source_type") == "ai_guess" and t.get("confirmed") == 0:
                return True
    return False


def _check_ai_guess_for_count(conditions):
    """
    count查询时轻量级检查是否存在AI推测未确认标签。

    只采样少量匹配居民（最多5条），避免全量查询。

    参数：
        conditions: 查询条件 dict

    返回值：
        bool: 存在未确认的AI推测标签时返回 True
    """
    tags = conditions.get("tags", [])
    try:
        if len(tags) <= 1:
            tag_name = tags[0] if tags else None
            采样 = search_residents(
                name=conditions.get("name"),
                gender=conditions.get("gender"),
                min_age=conditions.get("min_age"),
                max_age=conditions.get("max_age"),
                grid_name=conditions.get("grid_name"),
                tag_name=tag_name,
                keyword=conditions.get("keyword"),
                limit=5,
                offset=0,
            )
        else:
            采样id = multi_tag_search_ids(
                name=conditions.get("name"),
                gender=conditions.get("gender"),
                min_age=conditions.get("min_age"),
                max_age=conditions.get("max_age"),
                grid_name=conditions.get("grid_name"),
                tags=tags,
                keyword=conditions.get("keyword"),
                limit=5,
            )
            采样 = get_residents_by_ids(采样id) if 采样id else []
    except Exception:
        return False

    if not 采样:
        return False

    return _check_ai_guess_tags(采样)


# ============================================================
# 各 action 的执行函数
# ============================================================

def _execute_count(conditions):
    """
    执行"统计人数"查询。

    返回值：dict（同 execute_query 的返回值格式）
    """
    try:
        总数 = _count_for_conditions(conditions)

        # 空结果
        if 总数 == 0:
            return {
                "success": True,
                "action": "count",
                "total": 0,
                "residents": [],
                "message": "没有找到符合条件的人，请确认查询条件是否正确。",
                "ai_guess_warning": False,
                "error": None,
            }

        # 检查是否存在AI推测未确认标签（轻量级采样检查）
        ai警告 = _check_ai_guess_for_count(conditions)

        # 构建消息
        if 总数 > 500:
            消息 = f"共找到 {总数} 人（超过500人），建议缩小查询范围以获得更精确的结果。"
        else:
            消息 = f"共找到 {总数} 人。"

        if ai警告:
            消息 += "\n\n⚠ 提醒：部分标签为AI推测，建议核实。"

        return {
            "success": True,
            "action": "count",
            "total": 总数,
            "residents": [],
            "message": 消息,
            "ai_guess_warning": ai警告,
            "error": None,
        }

    except MemoryError:
        raise
    except Exception as e:
        return {
            "success": False,
            "action": "count",
            "total": 0,
            "residents": [],
            "message": "",
            "ai_guess_warning": False,
            "error": f"统计查询出错：{e}",
        }


def _execute_list(conditions, sort_by, sort_order, limit):
    """
    执行"列出居民"查询。

    返回值：dict（同 execute_query 的返回值格式）
    """
    try:
        # 查询居民列表（排序在数据库层面完成，避免排序发生在limit截断之后）
        居民列表 = _query_residents(conditions, limit=limit,
                               sort_by=sort_by, sort_order=sort_order)

        # 使用 _count_for_conditions 获取精确总数（不受limit截断影响）
        # 多标签时也会通过SQL层面COUNT保证准确
        总数 = _count_for_conditions(conditions)

        # 空结果
        if 总数 == 0 or not 居民列表:
            return {
                "success": True,
                "action": "list",
                "total": 0,
                "residents": [],
                "message": "没有找到符合条件的人，请确认查询条件是否正确。",
                "ai_guess_warning": False,
                "error": None,
            }

        # 格式化简要信息
        行列表 = []
        for i, r in enumerate(居民列表, 1):
            行列表.append(f"  {i}. {_format_resident_brief(r)}")

        # 构建消息
        消息头部 = f"共找到 {总数} 人：\n"
        if 总数 > limit:
            消息头部 = f"共找到 {总数} 人，显示前 {limit} 人：\n"
        消息 = 消息头部 + "\n".join(行列表)

        # AI推测标签检查（必须在500人检查之前，否则超500人时会跳过）
        ai警告 = _check_ai_guess_tags(居民列表)
        if ai警告:
            消息 += "\n\n⚠ 提醒：部分标签为AI推测，建议核实。"

        # 超过500人提示
        if 总数 > 500:
            消息 += "\n\n⚠ 结果超过500人，建议缩小查询范围。"

        return {
            "success": True,
            "action": "list",
            "total": 总数,
            "residents": 居民列表,
            "message": 消息,
            "ai_guess_warning": ai警告,
            "error": None,
        }

    except MemoryError:
        raise
    except Exception as e:
        return {
            "success": False,
            "action": "list",
            "total": 0,
            "residents": [],
            "message": "",
            "ai_guess_warning": False,
            "error": f"列表查询出错：{e}",
        }


def _execute_detail(conditions, sort_by, sort_order, limit):
    """
    执行"查看详情"查询。

    返回值：dict（同 execute_query 的返回值格式）
    """
    try:
        # 查询居民列表（排序在数据库层面完成，避免排序发生在limit截断之后）
        居民列表 = _query_residents(conditions, limit=limit,
                               sort_by=sort_by, sort_order=sort_order)

        # 使用 _count_for_conditions 获取精确总数（不受limit截断影响）
        总数 = _count_for_conditions(conditions)

        # 空结果
        if 总数 == 0 or not 居民列表:
            return {
                "success": True,
                "action": "detail",
                "total": 0,
                "residents": [],
                "message": "没有找到符合条件的人，请确认查询条件是否正确。",
                "ai_guess_warning": False,
                "error": None,
            }

        # 批量获取标签和扩展字段（一次查询，避免N+1问题）
        ids = [r["id"] for r in 居民列表]
        try:
            tags_by_id = get_tags_batch(ids)
        except Exception:
            tags_by_id = {}
        try:
            extras_by_id = get_extra_fields_batch(ids)
        except Exception:
            extras_by_id = {}

        # 格式化详细信息，同时在循环中检查AI推测标签
        详情块列表 = []
        发现ai推测标签 = False
        for i, r in enumerate(居民列表, 1):
            tags = tags_by_id.get(r["id"], [])
            extras = extras_by_id.get(r["id"], [])
            # 在循环中顺便检查AI推测标签
            if not 发现ai推测标签:
                for t in tags:
                    if t.get("source_type") == "ai_guess" and t.get("confirmed") == 0:
                        发现ai推测标签 = True
                        break
            详情块列表.append(f"--- 第{i}条 ---")
            详情块列表.append(_format_resident_detail(r, tags, extras))
            详情块列表.append("")

        # 构建消息
        if 总数 > limit:
            消息头部 = f"共找到 {总数} 人，显示前 {limit} 条详细信息：\n\n"
        else:
            消息头部 = f"共找到 {总数} 人：\n\n"
        消息 = 消息头部 + "\n".join(详情块列表)

        # 超过500人提示
        if 总数 > 500:
            消息 += "\n[WARN] 结果超过500人，建议缩小查询范围。\n"

        # AI推测标签提醒
        if 发现ai推测标签:
            消息 += "\n[WARN] 提醒：部分标签为AI推测，建议核实。"

        return {
            "success": True,
            "action": "detail",
            "total": 总数,
            "residents": 居民列表,
            "message": 消息,
            "ai_guess_warning": 发现ai推测标签,
            "error": None,
        }

    except MemoryError:
        raise
    except Exception as e:
        return {
            "success": False,
            "action": "detail",
            "total": 0,
            "residents": [],
            "message": "",
            "ai_guess_warning": False,
            "error": f"详情查询出错：{e}",
        }


# ============================================================
# execute_query — 主入口
# ============================================================

def execute_query(intent):
    """
    接收查询意图JSON，执行本地数据库查询，用大白话返回结果。

    参数：
        intent: dict，来自 understand_query() 的返回值。
                结构参见 query_understand.py 的 _validate_and_fix_intent()。

    返回值：dict
        {
            "success": True/False,        # 查询是否成功
            "action": "count"|"list"|"detail"|None,  # 查询类型
            "total": 0,                   # 匹配到的总人数（程序统计，绝不靠AI）
            "residents": [],              # 居民列表（count时为空）
            "message": "",                # 给用户看的大白话消息
            "ai_guess_warning": False,    # 结果中有未确认的AI推测标签时为True
            "error": None,                # 错误信息（success=False时）
        }
    """
    # ---- 第1步：输入校验 ----
    if intent is None:
        return {
            "success": False,
            "action": None,
            "total": 0,
            "residents": [],
            "message": "",
            "ai_guess_warning": False,
            "error": "查询意图为空，无法执行查询。请先输入查询条件。",
        }

    if not isinstance(intent, dict):
        return {
            "success": False,
            "action": None,
            "total": 0,
            "residents": [],
            "message": "",
            "ai_guess_warning": False,
            "error": f"查询意图类型错误（收到{type(intent).__name__}），需要字典类型。",
        }

    # ---- 第2步：needs_clarification 检查 ----
    # 如果AI认为查询条件不够清楚，需要用户澄清，
    # 此时不执行查询，直接返回澄清问题。
    if intent.get("needs_clarification"):
        澄清问题 = intent.get("clarification_question", "请提供更多信息帮助准确定位。")
        return {
            "success": False,
            "action": intent.get("action"),
            "total": 0,
            "residents": [],
            "message": 澄清问题,
            "ai_guess_warning": False,
            "error": None,
        }

    # ---- 第3步：提取参数 ----
    action = intent.get("action", "list")
    conditions = intent.get("conditions", {})
    sort_by = intent.get("sort_by")
    sort_order = intent.get("sort_order", "desc")
    limit = intent.get("limit", 200)

    # ---- 第4步：根据 action 分发 ----
    try:
        if action == "count":
            return _execute_count(conditions)
        elif action == "list":
            return _execute_list(conditions, sort_by, sort_order, limit)
        elif action == "detail":
            detail_limit = min(limit, 20)  # 详情最多20条，避免输出过长
            return _execute_detail(conditions, sort_by, sort_order, detail_limit)
        else:
            return {
                "success": False,
                "action": action,
                "total": 0,
                "residents": [],
                "message": "",
                "ai_guess_warning": False,
                "error": f"不支持的操作类型：{action}（只支持 count/list/detail）",
            }
    except MemoryError:
        # 内存错误不捕获，让它自然抛出
        raise
    except Exception as e:
        return {
            "success": False,
            "action": action,
            "total": 0,
            "residents": [],
            "message": "",
            "ai_guess_warning": False,
            "error": f"查询执行出错：{e}",
        }


# ============================================================
# __main__ — 直接运行本文件时的自测
# ============================================================

if __name__ == "__main__":
    print("=" * 50)
    print("  查询执行模块 — 自测")
    print("=" * 50)
    print()

    # ---- 准备测试数据 ----
    print("【准备】检查数据库是否有测试数据...")
    try:
        总人数 = count_residents()
        print(f"  数据库中居民总数：{总人数}")
        if 总人数 == 0:
            print("  [WARN] 数据库为空，部分测试可能无法验证实际数据。")
            print("  （函数逻辑测试仍会运行）")
    except Exception as e:
        print(f"  [WARN] 无法连接数据库：{e}")
    print()

    # ---- 测试1：输入校验 ----
    print("【测试1】输入校验")
    结果1 = execute_query(None)
    assert 结果1["success"] is False, "None输入应返回失败"
    assert 结果1["error"] is not None, "None输入应有错误信息"
    print(f"  [PASS] None输入 -> success=False, error={结果1['error'][:30]}...")

    结果2 = execute_query("不是dict")
    assert 结果2["success"] is False, "非dict输入应返回失败"
    print(f"  [PASS] 非dict输入 -> success=False, error={结果2['error'][:30]}...")

    结果3 = execute_query(123)
    assert 结果3["success"] is False, "数字输入应返回失败"
    print(f"  [PASS] 数字输入 -> success=False")
    print()

    # ---- 测试2：needs_clarification 检查 ----
    print("【测试2】needs_clarification 检查")
    澄清意图 = {
        "action": "list",
        "needs_clarification": True,
        "clarification_question": "请问您说的是哪个3号楼？小区里有A区3号楼和B区3号楼。",
        "conditions": {},
    }
    结果4 = execute_query(澄清意图)
    assert 结果4["success"] is False, "需要澄清时应返回失败"
    assert 结果4["message"] == 澄清意图["clarification_question"], "应返回澄清问题"
    print(f"  [PASS] 需要澄清 -> message={结果4['message']}")
    print()

    # ---- 测试3：count 查询 ----
    print("【测试3】count 查询")
    计数意图 = {
        "action": "count",
        "conditions": {},
        "needs_clarification": False,
        "limit": 200,
    }
    try:
        结果5 = execute_query(计数意图)
        assert 结果5["success"] is True, "count查询应成功"
        assert isinstance(结果5["total"], int), "total应为整数"
        assert 结果5["total"] == 总人数, f"total应与数据库总数一致：期望{总人数}，实际{结果5['total']}"
        print(f"  [PASS] 全量count -> total={结果5['total']}, message={结果5['message']}")
    except AssertionError as e:
        print(f"  [FAIL] {e}")
    except Exception as e:
        print(f"  [FAIL] 出错：{e}")
    print()

    # ---- 测试4：list 查询 ----
    print("【测试4】list 查询")
    列表意图 = {
        "action": "list",
        "conditions": {},
        "needs_clarification": False,
        "limit": 5,
        "sort_by": None,
        "sort_order": "desc",
    }
    try:
        结果6 = execute_query(列表意图)
        assert 结果6["success"] is True, "list查询应成功"
        assert isinstance(结果6["residents"], list), "residents应为列表"
        if 总人数 > 0:
            assert len(结果6["residents"]) > 0, "有数据时residents不应为空"
            print(f"  [PASS] list查询 -> total={结果6['total']}, 返回{len(结果6['residents'])}条")
            print(f"  消息预览：{结果6['message'][:120]}...")
        else:
            print(f"  [PASS] list查询（空库）-> message={结果6['message']}")
    except AssertionError as e:
        print(f"  [FAIL] {e}")
    except Exception as e:
        print(f"  [FAIL] 出错：{e}")
    print()

    # ---- 测试5：detail 查询 ----
    print("【测试5】detail 查询")
    详情意图 = {
        "action": "detail",
        "conditions": {},
        "needs_clarification": False,
        "limit": 3,
        "sort_by": None,
        "sort_order": "desc",
    }
    try:
        结果7 = execute_query(详情意图)
        assert 结果7["success"] is True, "detail查询应成功"
        if 总人数 > 0:
            assert len(结果7["residents"]) <= 3, "detail最多返回limit条"
            print(f"  [PASS] detail查询 -> total={结果7['total']}, 返回{len(结果7['residents'])}条")
            print(f"  消息预览：{结果7['message'][:200]}...")
        else:
            print(f"  [PASS] detail查询（空库）-> message={结果7['message']}")
    except AssertionError as e:
        print(f"  [FAIL] {e}")
    except Exception as e:
        print(f"  [FAIL] 出错：{e}")
    print()

    # ---- 测试6：空结果处理 ----
    print("【测试6】空结果处理")
    空结果意图 = {
        "action": "count",
        "conditions": {
            "name": "不存在的人XYZ123",
            "gender": None,
            "min_age": None,
            "max_age": None,
            "grid_name": None,
            "tags": [],
            "keyword": None,
        },
        "needs_clarification": False,
        "limit": 200,
    }
    try:
        结果8 = execute_query(空结果意图)
        assert 结果8["success"] is True, "空结果也应返回success=True"
        assert 结果8["total"] == 0, "空结果total应为0"
        assert "没有找到" in 结果8["message"], "空结果应有友好提示"
        print(f"  [PASS] 空结果 -> message={结果8['message']}")
    except AssertionError as e:
        print(f"  [FAIL] {e}")
    except Exception as e:
        print(f"  [FAIL] 出错：{e}")
    print()

    # ---- 测试7：格式化函数 ----
    print("【测试7】格式化函数")
    模拟居民 = {
        "id": 1,
        "name": "张三",
        "gender": "男",
        "age": 68,
        "address": "幸福小区3栋201",
        "grid_name": "第一网格",
        "phone": "13800138000",
    }
    简要 = _format_resident_brief(模拟居民)
    assert "张三" in 简要 and "68岁" in 简要, "简要信息应包含姓名和年龄"
    print(f"  [PASS] _format_resident_brief -> {简要}")

    模拟标签 = [
        {"tag_name": "独居老人", "source_type": "ai_guess", "confirmed": 0},
        {"tag_name": "党员", "source_type": "document", "confirmed": 1},
    ]
    模拟扩展 = [
        {"field_key": "收入来源", "field_value": "退休金", "source_type": "document"},
        {"field_key": "是否独居", "field_value": "是", "source_type": "ai_guess"},
    ]
    详情 = _format_resident_detail(模拟居民, 模拟标签, 模拟扩展)
    assert "张三" in 详情, "详情应包含姓名"
    assert "独居老人" in 详情, "详情应包含标签"
    assert "AI推测" in 详情, "AI推测标签应标注"
    assert "退休金" in 详情, "详情应包含扩展字段"
    print(f"  [PASS] _format_resident_detail -> 通过（{len(详情)}字）")
    print()

    # ---- 测试8：_check_ai_guess_tags ----
    print("【测试8】_check_ai_guess_tags（需要数据库中有AI推测标签才能验证True分支）")
    # 用空列表测试False分支
    assert _check_ai_guess_tags([]) is False, "空列表应返回False"
    print("  [PASS] 空列表 -> False")
    print("  （True分支需要数据库中有未确认的AI推测标签，无法在此测试）")
    print()

    # ---- 测试9：不支持的action ----
    print("【测试9】不支持的action")
    非法意图 = {
        "action": "unknown_action",
        "conditions": {},
        "needs_clarification": False,
        "limit": 200,
    }
    结果9 = execute_query(非法意图)
    assert 结果9["success"] is False, "不支持的action应返回失败"
    assert "不支持" in 结果9.get("error", ""), "应提示不支持"
    print(f"  [PASS] 不支持的action -> error={结果9['error']}")
    print()

    # ---- 测试10：500人阈值提示 ----
    print("【测试10】500人阈值提示（逻辑验证）")
    # 当总数>500时，消息中应包含"建议缩小"
    # 这个测试不依赖实际数据库，只验证消息生成逻辑
    超限意图 = {
        "action": "count",
        "conditions": {},
        "needs_clarification": False,
        "limit": 200,
    }
    结果10 = execute_query(超限意图)
    if 结果10["total"] > 500:
        assert "建议缩小" in 结果10["message"], "超过500人应建议缩小范围"
        print(f"  [PASS] 超过500人 -> 消息包含缩小建议 -> total={结果10['total']}")
    else:
        print(f"  [SKIP] 跳过（当前数据库人数={结果10['total']}，未超过500）")
    print()

    # ---- 测试11：多标签AND逻辑 ----
    print("【测试11】多标签AND逻辑")
    多标签意图 = {
        "action": "count",
        "conditions": {
            "name": None,
            "gender": None,
            "min_age": None,
            "max_age": None,
            "grid_name": None,
            "tags": ["独居老人", "党员"],
            "keyword": None,
        },
        "needs_clarification": False,
        "limit": 200,
    }
    try:
        结果11 = execute_query(多标签意图)
        assert 结果11["success"] is True, "多标签查询应成功"
        assert isinstance(结果11["total"], int), "total应为整数"
        # 多标签AND的结果不应超过单标签的结果
        单标签意图 = {
            "action": "count",
            "conditions": {"tags": ["独居老人"], "name": None, "gender": None,
                           "min_age": None, "max_age": None, "grid_name": None, "keyword": None},
            "needs_clarification": False,
            "limit": 200,
        }
        结果单 = execute_query(单标签意图)
        assert 结果11["total"] <= 结果单["total"], (
            f"多标签AND结果({结果11['total']})不应超过单标签结果({结果单['total']})"
        )
        print(f"  [PASS] 多标签AND -> 独居老人={结果单['total']}, 独居老人+党员={结果11['total']}")
    except AssertionError as e:
        print(f"  [FAIL] {e}")
    except Exception as e:
        print(f"  [FAIL] 出错：{e}")
    print()

    print("=" * 50)
    print("  自测完成")
    print("=" * 50)
