# ai/query_understand.py — 自然语言查询 → 查询意图JSON 的转换模块
# 本模块只负责"意图理解"这一件事，不执行查询、不操作数据库（除了读标签列表）
#
# 用法：
#     from ai.query_understand import understand_query
#     意图 = understand_query("帮我查一下3号楼有多少独居老人")
#     if 意图 is None:
#         print("意图理解失败")
#     else:
#         print(意图["action"])    # "count"
#         print(意图["human_phrase"])  # "我理解为：统计3号楼的独居老人数量，对吗？"

import sys
import os
import datetime

# 确保项目根目录在 sys.path 中（支持直接运行本文件测试）
_项目根 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _项目根 not in sys.path:
    sys.path.insert(0, _项目根)

from ai.deepseek_client import chat
from ai.extract import _parse_json      # 复用 extract.py 的 JSON 解析函数
from db.db_operations import get_all_tag_names


# ===========================================
# load_query_prompt() — 加载并预处理查询提示词
# ===========================================

def load_query_prompt(tag_list=None):
    """
    从 ai/prompt_query.txt 读取提示词正文。
    自动替换 {today}（当天日期）和 {tag_list}（可用标签列表）。

    参数：
        tag_list — 标签列表，来自 db.get_all_tag_names() 的返回值
                   list[dict]，每个 dict 含 tag_name / description 等

    返回值：
        完整的提示词字符串

    异常：
        文件不存在 → FileNotFoundError（带中文提示）
    """
    当前目录 = os.path.dirname(os.path.abspath(__file__))
    提示词路径 = os.path.join(当前目录, "prompt_query.txt")

    if not os.path.exists(提示词路径):
        raise FileNotFoundError(f"提示词文件不存在，请确认 {提示词路径} 是否已创建")

    with open(提示词路径, "r", encoding="utf-8") as f:
        内容 = f.read()

    # 替换 {today} 为当天日期
    今天 = datetime.date.today().isoformat()
    内容 = 内容.replace("{today}", 今天)

    # 替换 {tag_list} 为格式化的标签列表
    if tag_list:
        标签行列表 = []
        for t in tag_list:
            标签名 = t.get("tag_name", "")
            描述 = t.get("description", "")
            if 描述:
                标签行列表.append(f"  - {标签名}：{描述}")
            else:
                标签行列表.append(f"  - {标签名}")
        标签文本 = "\n".join(标签行列表)
    else:
        标签文本 = "  （暂无可用标签）"

    内容 = 内容.replace("{tag_list}", 标签文本)

    return 内容


# ===========================================
# _validate_and_fix_intent() — 校验并修正意图结构
# ===========================================

def _validate_and_fix_intent(意图):
    """
    校验并修正 AI 返回的查询意图 dict。
    确保所有必需字段存在、类型正确，缺失字段填默认值。

    参数：
        意图 — AI 解析后的 dict

    返回值：
        修正后的 dict
    """
    if not isinstance(意图, dict):
        return None

    # ---- 1. action 校验 ----
    允许的动作 = ("count", "list", "detail")
    if 意图.get("action") not in 允许的动作:
        意图["action"] = "list"  # 默认列出

    # ---- 2. conditions 校验 ----
    if not isinstance(意图.get("conditions"), dict):
        意图["conditions"] = {}

    条件 = 意图["conditions"]

    # 默认条件结构
    默认条件 = {
        "name": None,
        "gender": None,
        "min_age": None,
        "max_age": None,
        "grid_name": None,
        "tags": [],
        "keyword": None,
    }

    for 字段, 默认值 in 默认条件.items():
        if 字段 not in 条件:
            条件[字段] = 默认值

    # name：必须是字符串或 None
    if 条件["name"] is not None and not isinstance(条件["name"], str):
        条件["name"] = str(条件["name"])
    if isinstance(条件["name"], str) and 条件["name"].strip() == "":
        条件["name"] = None

    # gender：只能是 "男""女" 或 None（查询意图中不设"未知"条件，不设条件用None）
    if 条件["gender"] is not None:
        if isinstance(条件["gender"], str):
            g = 条件["gender"].strip()
            if g in ("男", "女"):
                条件["gender"] = g
            else:
                条件["gender"] = None  # 无法识别的值丢弃
        else:
            条件["gender"] = None

    # min_age / max_age：必须是整数或 None
    for 年龄字段 in ("min_age", "max_age"):
        val = 条件.get(年龄字段)
        if val is not None:
            if isinstance(val, str):
                try:
                    条件[年龄字段] = int(float(val))
                except (ValueError, TypeError):
                    条件[年龄字段] = None
            elif isinstance(val, float):
                条件[年龄字段] = int(val)
            elif not isinstance(val, int):
                条件[年龄字段] = None
            # 年龄不能为负数
            if isinstance(条件[年龄字段], int) and 条件[年龄字段] < 0:
                条件[年龄字段] = None

    # 逻辑校验：min_age 不能大于 max_age
    if isinstance(条件.get("min_age"), int) and isinstance(条件.get("max_age"), int):
        if 条件["min_age"] > 条件["max_age"]:
            # 交换
            条件["min_age"], 条件["max_age"] = 条件["max_age"], 条件["min_age"]

    # grid_name：必须是字符串或 None
    if 条件["grid_name"] is not None and not isinstance(条件["grid_name"], str):
        条件["grid_name"] = str(条件["grid_name"])
    if isinstance(条件.get("grid_name"), str) and 条件["grid_name"].strip() == "":
        条件["grid_name"] = None

    # tags：必须是 list[str]
    if not isinstance(条件.get("tags"), list):
        条件["tags"] = []
    else:
        # 过滤掉非字符串元素
        条件["tags"] = [str(t) for t in 条件["tags"] if t is not None and str(t).strip() != ""]

    # keyword：必须是字符串或 None
    if 条件["keyword"] is not None and not isinstance(条件["keyword"], str):
        条件["keyword"] = str(条件["keyword"])
    if isinstance(条件.get("keyword"), str) and 条件["keyword"].strip() == "":
        条件["keyword"] = None

    # ---- 3. sort_by / sort_order 校验 ----
    允许的排序 = ("age", "name", "created_at", None)
    if 意图.get("sort_by") not in 允许的排序:
        意图["sort_by"] = None

    if 意图.get("sort_order") not in ("asc", "desc"):
        意图["sort_order"] = "desc"

    # ---- 4. limit 校验 ----
    limit_val = 意图.get("limit")
    if not isinstance(limit_val, (int, float)) or limit_val is None:
        意图["limit"] = 200
    else:
        limit_val = int(limit_val)
        if limit_val < 1:
            limit_val = 1
        if limit_val > 500:
            limit_val = 500
        意图["limit"] = limit_val

    # ---- 5. human_phrase 校验 ----
    if not isinstance(意图.get("human_phrase"), str) or 意图["human_phrase"].strip() == "":
        # 自动生成一个简单的 human_phrase
        意图["human_phrase"] = _生成默认短语(意图)
    else:
        意图["human_phrase"] = 意图["human_phrase"].strip()

    # ---- 6. needs_clarification / clarification_question 校验 ----
    if not isinstance(意图.get("needs_clarification"), bool):
        # "true"/"false" 字符串转换
        nc = 意图.get("needs_clarification")
        if isinstance(nc, str) and nc.strip().lower() in ("true", "yes", "1"):
            意图["needs_clarification"] = True
        else:
            意图["needs_clarification"] = False

    if 意图["needs_clarification"]:
        if not isinstance(意图.get("clarification_question"), str) or not 意图["clarification_question"].strip():
            意图["clarification_question"] = "请提供更多信息帮助准确定位"
        else:
            意图["clarification_question"] = 意图["clarification_question"].strip()
    else:
        意图["clarification_question"] = None

    # ---- 7. original_query 校验 ----
    if not isinstance(意图.get("original_query"), str):
        意图["original_query"] = ""

    return 意图


def _生成默认短语(意图):
    """当 AI 未返回 human_phrase 时，自动生成一个简单的确认语句"""
    动作 = 意图.get("action", "list")
    条件 = 意图.get("conditions", {})

    动作映射 = {"count": "统计", "list": "查找", "detail": "查看"}
    动作词 = 动作映射.get(动作, "查找")

    片段列表 = []
    if 条件.get("keyword"):
        片段列表.append(条件["keyword"])
    if 条件.get("grid_name"):
        片段列表.append(条件["grid_name"])
    if 条件.get("gender") and 条件["gender"] != "未知":
        片段列表.append(条件["gender"] + "性")
    if 条件.get("min_age") is not None and 条件.get("max_age") is not None:
        片段列表.append(f"{条件['min_age']}-{条件['max_age']}岁")
    elif 条件.get("min_age") is not None:
        片段列表.append(f"{条件['min_age']}岁以上")
    elif 条件.get("max_age") is not None:
        片段列表.append(f"{条件['max_age']}岁以下")
    if 条件.get("tags"):
        片段列表.append("、".join(条件["tags"]))
    if 条件.get("name"):
        片段列表.append(条件["name"])

    if 片段列表:
        return f"我理解为：{动作词}{'、'.join(片段列表)}的居民，对吗？"
    else:
        return f"我理解为：{动作词}所有居民信息，对吗？"


# ===========================================
# understand_query() — 将自然语言查询转为意图JSON
# ===========================================

def understand_query(user_query):
    """
    调用 AI 将用户的自然语言查询转为结构化的查询意图 JSON。

    参数：
        user_query — 用户的自然语言查询（字符串）

    返回值：
        成功 → dict，包含 action / conditions / sort_by / sort_order / limit / human_phrase 等
        失败 → None
    """
    # ---- 第零步：校验输入 ----
    if user_query is None:
        print("⚠ 查询文本为 None，无法理解")
        return None
    if isinstance(user_query, bytes):
        # bytes 需要解码
        try:
            user_query = user_query.decode("utf-8")
        except UnicodeDecodeError:
            try:
                user_query = user_query.decode("gbk")
            except Exception:
                print("⚠ 查询文本编码无法识别，无法理解")
                return None
    elif not isinstance(user_query, str):
        print(f"⚠ 查询文本类型异常（{type(user_query).__name__}），已转为字符串")
        user_query = str(user_query)
    # 移除可能干扰的控制字符
    if "\0" in user_query:
        user_query = user_query.replace("\0", "")
    if not user_query or not user_query.strip():
        print("⚠ 查询文本为空，无法理解")
        return None

    user_query = user_query.strip()

    # ---- 第一步：获取可用标签列表 ----
    try:
        标签列表 = get_all_tag_names()
    except Exception as e:
        print(f"⚠ 获取标签列表失败：{e}，将使用空标签列表继续")
        标签列表 = []

    # ---- 第二步：加载系统提示词 ----
    try:
        系统提示词 = load_query_prompt(tag_list=标签列表)
    except MemoryError:
        raise
    except FileNotFoundError as e:
        print(f"❌ 查询提示词加载失败：{e}")
        return None
    except Exception as e:
        print(f"❌ 读取查询提示词时出错：{e}")
        return None

    # ---- 第三步：构建用户消息 ----
    # 注意：标签列表已在系统提示词中（通过 {tag_list} 注入），
    # 用户消息只发查询文本，避免重复浪费 token
    用户消息 = user_query

    # ---- 第四步：调用 AI 进行意图理解 ----
    print(f"  正在理解查询意图：{user_query[:50]}{'...' if len(user_query) > 50 else ''}")
    回复 = chat(
        prompt=用户消息,
        system_prompt=系统提示词,
        temperature=0.1,
        max_tokens=1000,
        timeout=30,
    )

    # ---- 第五步：检查 AI 返回是否成功 ----
    if 回复.startswith("❌"):
        print(f"❌ AI 意图理解失败：{回复}")
        return None

    # ---- 第六步：解析返回的 JSON ----
    try:
        意图 = _parse_json(回复)
    except ValueError as e:
        print(f"❌ 第一次 JSON 解析失败：{e}")
        # 重试一次（AI 偶尔输出格式异常，再问一次通常能纠正）
        print("  正在重试（第2次）...")
        重试提示词 = 系统提示词 + "\n\n【重要提醒】上次你的输出不是合法JSON。请严格只输出JSON，不加任何前缀后缀或markdown标记。"
        回复2 = chat(
            prompt=用户消息,
            system_prompt=重试提示词,
            temperature=0.0,
            max_tokens=1000,
            timeout=30,
        )
        if 回复2.startswith("❌"):
            print(f"❌ 重试失败：{回复2}")
            return None
        try:
            意图 = _parse_json(回复2)
        except ValueError as e2:
            print(f"❌ 重试后仍然无法解析 JSON：{e2}")
            return None
        except Exception as e2:
            print(f"❌ 重试解析过程出现意外错误：{e2}")
            return None
    except MemoryError:
        raise
    except Exception as e:
        print(f"❌ 解析过程出现意外错误：{e}")
        return None

    # ---- 第七步：校验并修正意图结构 ----
    意图 = _validate_and_fix_intent(意图)
    if 意图 is None:
        print("❌ 意图结构校验失败，返回的 JSON 格式不正确")
        return None

    # ---- 第八步：补充 original_query（如果 AI 没填） ----
    if not 意图.get("original_query"):
        意图["original_query"] = user_query

    print(f"  ✅ 意图理解完成：action={意图['action']}, needs_clarification={意图['needs_clarification']}")
    return 意图


# ===========================================
# __main__ — 直接运行本文件时的自测
# ===========================================

if __name__ == "__main__":
    print("=" * 50)
    print("  查询意图理解模块 — 自测")
    print("=" * 50)
    print()

    # ---- 测试1：加载提示词 ----
    print("【测试1】加载提示词文件")
    try:
        提示词 = load_query_prompt()
        print(f"  ✅ 提示词加载成功，共 {len(提示词)} 字")
        print(f"  前100字预览：{提示词[:100]}...")
    except FileNotFoundError as e:
        print(f"  ⚠ 提示词文件不存在：{e}")
        print("  （这是正常的，等你创建 prompt_query.txt 后即可使用）")
    except Exception as e:
        print(f"  ❌ 加载失败：{e}")
    print()

    # ---- 测试2：带标签列表加载提示词 ----
    print("【测试2】带标签列表加载提示词")
    模拟标签 = [
        {"tag_name": "独居老人", "description": "独自居住的老年人"},
        {"tag_name": "党员", "description": "中国共产党党员"},
        {"tag_name": "低保户", "description": "享受最低生活保障的家庭"},
    ]
    try:
        提示词2 = load_query_prompt(tag_list=模拟标签)
        if "独居老人" in 提示词2 and "党员" in 提示词2:
            print("  ✅ 标签列表正确嵌入提示词")
        else:
            print("  ⚠ 标签列表可能未正确嵌入")
    except Exception as e:
        print(f"  ❌ 加载失败：{e}")
    print()

    # ---- 测试3：意图结构校验 ----
    print("【测试3】_validate_and_fix_intent 结构校验")
    测试意图列表 = [
        # (输入, 期望检查项, 标签)
        (
            {"action": "count", "conditions": {}, "human_phrase": "统计所有居民"},
            {"action": "count", "limit": 200},
            "最小完整意图"
        ),
        (
            {"action": "unknown", "conditions": {"gender": "男性", "min_age": "68"}, "limit": 999},
            {"action": "list", "gender": None, "min_age": 68, "limit": 500},
            "类型错误修正（未知action→list, 性别归一化, 年龄字符串→整数, limit超限截断）"
        ),
        (
            {"action": "detail", "conditions": {"min_age": 80, "max_age": 60}},
            {"conditions": {"min_age": 60, "max_age": 80}},
            "min_age>max_age自动交换"
        ),
        (
            {"action": "list", "conditions": {"tags": ["独居老人", None, "", 123]}},
            {"conditions": {"tags": ["独居老人", "123"]}},
            "tags数组过滤非法元素"
        ),
        (
            {},
            {"action": "list", "limit": 200, "human_phrase": "我理解为："},
            "空意图全部填默认值"
        ),
    ]

    for 输入, 期望, 标签 in 测试意图列表:
        修正 = _validate_and_fix_intent(dict(输入))  # 拷贝避免修改原dict
        全部通过 = True
        for 字段, 期望值 in 期望.items():
            实际值 = 修正.get(字段) if 字段 in 修正 else _获取嵌套值(修正, 字段)
            if 实际值 != 期望值:
                print(f"  ❌ {标签}：{字段} 期望={期望值}，实际={实际值}")
                全部通过 = False
        if 全部通过:
            print(f"  ✅ {标签}：通过")
    print()

    # ---- 测试4：实际查询测试 ----
    print("【测试4】实际意图理解测试（需要提示词文件和 AI 连接）")
    测试查询列表 = [
        "帮我查一下3号楼有多少独居老人",
        "找出80岁以上的男性党员",
        "张三的电话是多少",
    ]
    for q in 测试查询列表:
        try:
            结果 = understand_query(q)
            if 结果:
                print(f"  查询：{q}")
                print(f"  → action={结果['action']}, human_phrase={结果['human_phrase']}")
            else:
                print(f"  查询：{q} → 理解失败")
        except Exception as e:
            print(f"  查询：{q} → 出错：{e}")
        print()

    print("自测完成。")


def _获取嵌套值(d, 字段路径):
    """辅助函数：从 dict 中获取嵌套值，字段路径用 . 分隔，如 'conditions.gender'"""
    路径 = 字段路径.split(".")
    当前 = d
    for k in 路径:
        if isinstance(当前, dict) and k in 当前:
            当前 = 当前[k]
        else:
            return None
    return 当前
