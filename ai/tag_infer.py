# ai/tag_infer.py — 标签推断模块
# 结合确定性规则和 AI 分析，从居民信息和原文推断每个居民应打的标签
# 本模块只负责"推断标签建议"，不写数据库
#
# 用法：
#     from ai.tag_infer import infer_tags
#     标签列表 = infer_tags(居民列表, 原文文本)
#     if not 标签列表:
#         print("没有推断出标签")
#     for t in 标签列表:
#         print(t["resident_index"], t["tag_name"], t["source_type"])

import sys
import os
import datetime

# 确保项目根目录在 sys.path 中（支持直接运行本文件测试）
_项目根 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _项目根 not in sys.path:
    sys.path.insert(0, _项目根)

from ai.deepseek_client import chat
from ai.extract import _parse_json


# ===========================================
# 敏感标签清单 — AI 绝不许推测这些标签
# ===========================================
# 红线规则：这4个标签只认 document（文档明确记载），AI 不能 semantic guess
# 宁可漏标，不可错标
SENSITIVE_TAGS = {"低保户", "上访户", "六失一偏", "残疾"}


# ===========================================
# load_tag_prompt() — 加载标签推断提示词
# ===========================================

def load_tag_prompt():
    """
    从 ai/prompt_tag.txt 读取标签推断提示词。
    自动将 {today} 替换为当天日期（YYYY-MM-DD）。

    返回值：
        完整的提示词字符串

    异常：
        文件不存在 → FileNotFoundError（带中文提示）
    """
    当前目录 = os.path.dirname(os.path.abspath(__file__))
    提示词路径 = os.path.join(当前目录, "prompt_tag.txt")

    if not os.path.exists(提示词路径):
        raise FileNotFoundError(f"标签提示词文件不存在，请确认 {提示词路径} 是否已创建")

    with open(提示词路径, "r", encoding="utf-8") as f:
        内容 = f.read()

    # 替换 {today} 为当天日期
    今天 = datetime.date.today().isoformat()
    内容 = 内容.replace("{today}", 今天)

    return 内容


# ===========================================
# _rule_based_tags() — 确定性规则推断
# ===========================================

def _rule_based_tags(居民记录):
    """
    基于确定性规则推断单个居民的标签。
    只处理可以 100% 确定的规则（如年龄 >= 80 → 高龄老人）。

    参数：
        居民记录 — 单个居民 dict（来自 extract_residents 的输出）

    返回值：
        list[dict]，每个 dict 含：
            tag_name    — 标签名称
            source_type — 来源类型（本函数只生成 "ai_guess"）
            confidence  — 置信度 0~1
            evidence    — 判定依据文字
    """
    if not isinstance(居民记录, dict):
        return []

    推断结果 = []

    # ---- 规则1：年龄 >= 80 → 高龄老人 ----
    age = 居民记录.get("age")
    if age is not None:
        try:
            age_int = int(age)
            if age_int >= 80:
                推断结果.append({
                    "tag_name": "高龄老人",
                    "source_type": "ai_guess",
                    "confidence": 0.9,
                    "evidence": f"年龄{age_int}≥80岁，符合高龄老人标准",
                })
        except (ValueError, TypeError):
            pass  # age 无法转为整数，不是合理年龄值，跳过

    return 推断结果


# ===========================================
# _ai_infer_tags() — AI 辅助标签推断
# ===========================================

def _ai_infer_tags(居民列表, chunk_text):
    """
    调用 AI 分析居民信息和原始文本，推断每个居民应打的标签。
    自动过滤掉 AI 试图以 ai_guess 打敏感标签的情况。

    参数：
        居民列表  — list[dict]，来自 extract_residents 的输出
        chunk_text — 原始文本块（字符串）

    返回值：
        list[dict]，每个 dict 含：
            resident_index — 对应居民在 居民列表 中的索引
            tag_name       — 标签名称
            source_type    — "document" 或 "ai_guess"
            confidence     — 置信度 0~1
            evidence       — 判定依据文字
    """
    if not 居民列表 or not isinstance(居民列表, list):
        return []

    if chunk_text is None or (isinstance(chunk_text, str) and not chunk_text.strip()):
        print("  标签推断：chunk_text 为空，跳过 AI 推断")
        return []

    # ---- 加载提示词 ----
    try:
        系统提示词 = load_tag_prompt()
    except FileNotFoundError as e:
        print(f"  {e}，跳过 AI 标签推断")
        return []
    except Exception as e:
        print(f"  加载标签提示词失败：{e}")
        return []

    # ---- 构建用户消息：居民信息 + 原始文本 ----
    居民信息行列表 = []
    for i, r in enumerate(居民列表):
        if not isinstance(r, dict):
            continue
        # 提取关键识别字段
        姓名 = r.get("姓名", r.get("name", f"居民{i+1}"))
        性别 = r.get("gender", "")
        年龄 = r.get("age", "")
        地址 = r.get("address", "")
        备注 = r.get("note", "")
        # 构建一行
        字段列表 = []
        if 姓名:
            字段列表.append(f"姓名={姓名}")
        if 性别:
            字段列表.append(f"性别={性别}")
        if 年龄 is not None and 年龄 != "":
            字段列表.append(f"年龄={年龄}")
        if 地址:
            字段列表.append(f"地址={地址}")
        if 备注:
            字段列表.append(f"备注={备注}")
        居民信息行列表.append(f"居民{i}：{', '.join(字段列表)}")

    if not 居民信息行列表:
        print("  无有效居民信息，跳过 AI 标签推断")
        return []

    用户消息 = "## 居民列表\n\n" + "\n".join(居民信息行列表)
    用户消息 += "\n\n## 原文\n\n" + chunk_text

    # ---- 调用 AI ----
    print("  正在调用 AI 推断标签...")
    回复 = chat(
        prompt=用户消息,
        system_prompt=系统提示词,
        temperature=0.1,
        max_tokens=2000,
        timeout=60,
    )

    if 回复.startswith("❌"):
        print(f"  AI 标签推断失败（网络/配置错误），跳过 AI 推断")
        return []

    # ---- 解析 AI 返回的 JSON ----
    try:
        标签列表 = _parse_json(回复)
    except ValueError as e:
        print(f"  AI 标签推断 JSON 解析失败：{e}")
        # 重试一次（AI 偶尔输出格式异常，再问一次通常能纠正）
        print("  正在重试标签推断...")
        重试提示词 = 系统提示词 + "\n\n【重要提醒】上次你的输出不是合法JSON。请严格只输出JSON，不加任何前缀后缀或markdown标记。"
        回复2 = chat(
            prompt=用户消息,
            system_prompt=重试提示词,
            temperature=0.0,
            max_tokens=2000,
            timeout=60,
        )
        if 回复2.startswith("❌"):
            print(f"  标签推断重试失败（网络/配置错误）")
            return []
        try:
            标签列表 = _parse_json(回复2)
        except ValueError as e2:
            print(f"  标签推断重试仍无法解析：{e2}")
            return []
        except Exception as e2:
            print(f"  标签推断重试出错：{e2}")
            return []
    except Exception as e:
        print(f"  标签推断解析出错：{e}")
        return []

    # ---- 确保是列表 → 解包常见包裹格式 ----
    if isinstance(标签列表, dict):
        # 可能包裹在 "tags" / "标签" 字段中（prompt_tag.txt 要求 {"tags": [...]} 格式）
        if "tags" in 标签列表:
            标签列表 = 标签列表["tags"]
        elif "标签" in 标签列表:
            标签列表 = 标签列表["标签"]
        else:
            # 单个 tag dict → 包装成列表
            标签列表 = [标签列表]

    if not isinstance(标签列表, list):
        print(f"  AI 标签推断返回了非列表结构：{type(标签列表).__name__}")
        return []

    # ---- 逐条校验和过滤 ----
    有效标签列表 = []
    被过滤的敏感标签 = []

    for item in 标签列表:
        if not isinstance(item, dict):
            continue

        # 标签名
        标签名 = item.get("tag_name", item.get("标签", ""))
        if not 标签名 or not isinstance(标签名, str):
            continue
        标签名 = 标签名.strip()

        # resident_index 校验（必须是有效整数且在范围内）
        居民索引 = item.get("resident_index", item.get("居民索引", -1))
        try:
            居民索引 = int(居民索引)
        except (ValueError, TypeError):
            continue  # 无法确定对应哪个居民，跳过

        if 居民索引 < 0 or 居民索引 >= len(居民列表):
            continue  # 索引越界，跳过

        # source_type 归一化：只接受 document / ai_guess / manual
        来源类型 = item.get("source_type", item.get("来源", "ai_guess"))
        if 来源类型 not in ("document", "ai_guess", "manual"):
            来源类型 = "ai_guess"  # 不明来源按 AI 推测处理

        # ---- 红线：敏感标签绝不允许 ai_guess ----
        if 标签名 in SENSITIVE_TAGS and 来源类型 == "ai_guess":
            被过滤的敏感标签.append(标签名)
            continue  # 扔掉，宁可漏标不可错标

        # confidence 校验（0~1）
        置信度 = item.get("confidence", 0.8)
        try:
            置信度 = float(置信度)
            if 置信度 < 0.0:
                置信度 = 0.0
            if 置信度 > 1.0:
                置信度 = 1.0
        except (ValueError, TypeError):
            置信度 = 0.8

        # evidence 校验
        依据 = item.get("evidence", item.get("依据", ""))
        if not isinstance(依据, str):
            依据 = str(依据) if 依据 else ""
        # 限制长度防异常
        依据 = 依据[:500]

        有效标签列表.append({
            "resident_index": 居民索引,
            "tag_name": 标签名,
            "source_type": 来源类型,
            "confidence": round(置信度, 2),
            "evidence": 依据,
        })

    # 报告过滤情况
    if 被过滤的敏感标签:
        print(f"  [WARN] 已拦截 AI 对敏感标签的 ai_guess 推测：{', '.join(set(被过滤的敏感标签))}")

    if 有效标签列表:
        print(f"  AI 推断出 {len(有效标签列表)} 个标签")
    else:
        print("  AI 未推断出任何有效标签")

    return 有效标签列表


# ===========================================
# infer_tags() — 主入口：合并规则推断和 AI 推断
# ===========================================

def infer_tags(居民列表, chunk_text, source_file=""):
    """
    对居民列表进行标签推断，合并规则推断和 AI 推断结果。
    规则推断优先于 AI 推断（同一居民同一标签，规则结果保留）。

    参数：
        居民列表   — list[dict]，来自 extract_residents() 的输出
        chunk_text — 原始文本块（字符串）
        source_file — 来源文件名（可选，预留扩展）

    返回值：
        list[dict]，每个 dict 含：
            resident_index — 对应居民在居民列表中的索引
            tag_name       — 标签名称
            source_type    — "document" 或 "ai_guess"
            confidence     — 置信度 0~1
            evidence       — 判定依据文字
        适合直接传给 db_operations.add_tag() 作为参数参考

        失败或无法推断时返回空列表 []
    """
    # ---- 第零步：校验输入 ----
    if 居民列表 is None:
        print("  居民列表为 None，跳过标签推断")
        return []

    if not isinstance(居民列表, list):
        print(f"  居民列表类型异常（{type(居民列表).__name__}），跳过标签推断")
        return []

    if not 居民列表:
        print("  居民列表为空，跳过标签推断")
        return []

    # bytes 处理（与 extract.py 一致：UTF-8 → GBK 回退）
    if isinstance(chunk_text, bytes):
        try:
            chunk_text = chunk_text.decode("utf-8")
        except UnicodeDecodeError:
            try:
                chunk_text = chunk_text.decode("gbk")
            except Exception:
                print("  chunk_text 编码无法识别，跳过标签推断")
                return []

    if chunk_text is None:
        chunk_text = ""
    elif not isinstance(chunk_text, str):
        chunk_text = str(chunk_text)

    # 移除可能干扰的空字节
    if "\0" in chunk_text:
        chunk_text = chunk_text.replace("\0", "")

    # ---- 第一步：规则推断（确定性规则，不会失败）----
    try:
        规则标签列表 = []
        for i, 居民 in enumerate(居民列表):
            if not isinstance(居民, dict):
                continue
            个人标签列表 = _rule_based_tags(居民)
            for tag in 个人标签列表:
                tag_with_index = {
                    "resident_index": i,
                    "tag_name": tag["tag_name"],
                    "source_type": tag["source_type"],
                    "confidence": tag["confidence"],
                    "evidence": tag["evidence"],
                }
                规则标签列表.append(tag_with_index)
    except Exception as e:
        print(f"  规则标签推断出错：{e}")
        规则标签列表 = []

    # ---- 第二步：AI 推断 ----
    try:
        AI标签列表 = _ai_infer_tags(居民列表, chunk_text)
    except Exception as e:
        print(f"  AI 标签推断出错：{e}")
        AI标签列表 = []

    # ---- 第三步：合并去重（规则优先）----
    # 用 (resident_index, tag_name) 作为去重键
    去重字典 = {}

    # 规则标签先入，优先级最高
    for tag in 规则标签列表:
        键 = (tag["resident_index"], tag["tag_name"])
        去重字典[键] = tag

    # AI 标签后入，但已有键不覆盖
    for tag in AI标签列表:
        键 = (tag["resident_index"], tag["tag_name"])
        if 键 not in 去重字典:
            # 二次保险：再次检查敏感标签红线
            if tag["tag_name"] in SENSITIVE_TAGS and tag["source_type"] == "ai_guess":
                continue
            去重字典[键] = tag

    # 整理输出
    最终结果 = list(去重字典.values())
    # 按 resident_index 排序，再按 tag_name 排序
    最终结果.sort(key=lambda x: (x["resident_index"], x["tag_name"]))

    return 最终结果


# ===========================================
# __main__ — 直接运行本文件时的自测
# ===========================================

if __name__ == "__main__":
    print("=" * 50)
    print("  标签推断模块 — 自测")
    print("=" * 50)
    print()

    # ---- 测试1：_rule_based_tags 规则推断 ----
    print("【测试1】_rule_based_tags 规则推断")

    # 1a：年龄 >= 80 → 高龄老人
    高龄居民 = {"姓名": "张大爷", "age": 82, "gender": "男"}
    结果 = _rule_based_tags(高龄居民)
    if len(结果) == 1 and 结果[0]["tag_name"] == "高龄老人" and 结果[0]["source_type"] == "ai_guess":
        print("  [OK] 年龄82 -> 高龄老人（ai_guess），evidence：", 结果[0]["evidence"])
    else:
        print(f"  [FAIL] 期望高龄老人，实际得到：{结果}")

    # 1b：年龄 < 80 不应触发
    中年居民 = {"姓名": "李阿姨", "age": 65, "gender": "女"}
    结果2 = _rule_based_tags(中年居民)
    if len(结果2) == 0:
        print("  [OK] 年龄65 → 不打标签")
    else:
        print(f"  [FAIL] 期望空列表，实际得到：{结果2}")

    # 1c：无年龄字段
    无年龄居民 = {"姓名": "王五", "gender": "男"}
    结果3 = _rule_based_tags(无年龄居民)
    if len(结果3) == 0:
        print("  [OK] 无年龄字段 → 不打标签")
    else:
        print(f"  [FAIL] 期望空列表，实际得到：{结果3}")

    # 1d：None 输入
    结果4 = _rule_based_tags(None)
    if len(结果4) == 0:
        print("  [OK] None 输入 → 返回空列表")
    else:
        print(f"  [FAIL] 期望空列表，实际得到：{结果4}")

    # 1e：非 dict 输入
    结果4b = _rule_based_tags("不是字典")
    if len(结果4b) == 0:
        print("  [OK] 非 dict 输入 → 返回空列表")
    else:
        print(f"  [FAIL] 期望空列表，实际得到：{结果4b}")

    # 1f：年龄恰好 80（边界值）
    八十居民 = {"姓名": "赵老", "age": 80, "gender": "男"}
    结果5 = _rule_based_tags(八十居民)
    if len(结果5) == 1 and 结果5[0]["tag_name"] == "高龄老人":
        print("  [OK] 年龄80 → 高龄老人（边界值）")
    else:
        print(f"  [FAIL] 期望高龄老人，实际得到：{结果5}")

    # 1g：年龄 79（不应触发）
    七十九居民 = {"姓名": "钱伯", "age": 79, "gender": "男"}
    结果5b = _rule_based_tags(七十九居民)
    if len(结果5b) == 0:
        print("  [OK] 年龄79 → 不打标签")
    else:
        print(f"  [FAIL] 期望空列表，实际得到：{结果5b}")

    print()

    # ---- 测试2：SENSITIVE_TAGS 常量完整性 ----
    print("【测试2】SENSITIVE_TAGS 常量完整性")
    if ("低保户" in SENSITIVE_TAGS and "上访户" in SENSITIVE_TAGS and
            "六失一偏" in SENSITIVE_TAGS and "残疾" in SENSITIVE_TAGS):
        print(f"  [OK] 4个敏感标签全部定义：{SENSITIVE_TAGS}")
    else:
        print(f"  [FAIL] 敏感标签不完整，当前：{SENSITIVE_TAGS}")

    # 模拟敏感标签过滤逻辑
    print("【测试2b】敏感标签 ai_guess 过滤逻辑")
    模拟AI返回 = [
        {"resident_index": 0, "tag_name": "低保户", "source_type": "ai_guess", "confidence": 0.7, "evidence": "看起来像"},
        {"resident_index": 0, "tag_name": "党员", "source_type": "document", "confidence": 1.0, "evidence": "党支部"},
        {"resident_index": 1, "tag_name": "上访户", "source_type": "ai_guess", "confidence": 0.5, "evidence": ""},
        {"resident_index": 2, "tag_name": "残疾", "source_type": "document", "confidence": 1.0, "evidence": "残疾证"},
    ]
    保留 = []
    过滤 = []
    for item in 模拟AI返回:
        if item["tag_name"] in SENSITIVE_TAGS and item["source_type"] == "ai_guess":
            过滤.append(item["tag_name"])
        else:
            保留.append(item["tag_name"])
    if len(保留) == 2 and "党员" in 保留 and "残疾" in 保留:
        if "低保户" in 过滤 and "上访户" in 过滤:
            print("  [OK] ai_guess 的低保户/上访户被过滤，document 的党员/残疾被保留")
        else:
            print(f"  [WARN] 过滤内容异常：过滤={过滤}")
    else:
        print(f"  [FAIL] 过滤异常：保留={保留}，过滤={过滤}")

    print()

    # ---- 测试3：infer_tags 输入校验 ----
    print("【测试3】infer_tags 输入校验")

    # 3a：None 居民列表
    结果 = infer_tags(None, "")
    if 结果 == []:
        print("  [OK] None 居民列表 → 返回空列表")
    else:
        print(f"  [FAIL] 期望 []，实际 {结果}")

    # 3b：空居民列表
    结果2 = infer_tags([], "")
    if 结果2 == []:
        print("  [OK] 空居民列表 → 返回空列表")
    else:
        print(f"  [FAIL] 期望 []，实际 {结果2}")

    # 3c：非列表类型
    结果3 = infer_tags("不是列表", "")
    if 结果3 == []:
        print("  [OK] 非列表输入 → 返回空列表")
    else:
        print(f"  [FAIL] 期望 []，实际 {结果3}")

    # 3d：空 chunk_text 也能跑（至少规则推断能工作）
    结果4 = infer_tags([{"姓名": "张大爷", "age": 85}], "")
    if isinstance(结果4, list):
        高龄标签 = [t for t in 结果4 if t["tag_name"] == "高龄老人"]
        if 高龄标签:
            print(f"  [OK] 空文本时规则标签推断成功：{高龄标签[0]['tag_name']} → {高龄标签[0]['evidence']}")
        else:
            print("  [INFO] 规则推断未触发（可能 age 类型异常）")
    else:
        print(f"  [FAIL] 期望 list，实际 {type(结果4).__name__}")

    # 3e：正常输入（规则推断能工作 + AI 可选）
    结果5 = infer_tags(
        [{"姓名": "张大爷", "age": 85}, {"姓名": "李阿姨", "age": 62}],
        "张大爷今年85岁，独居。李阿姨是党员，党龄20年。"
    )
    print(f"  [INFO] 合并推断结果共 {len(结果5)} 个标签：")
    for t in 结果5:
        print(f"    居民{t['resident_index']} | {t['tag_name']} | {t['source_type']} | {t['evidence'][:50]}")

    print()
    print("自测完成。")
