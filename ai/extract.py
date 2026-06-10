# ai/extract.py — 文本块 → 结构化居民信息 JSON 的提取模块
# 本模块只负责"AI抽取"这一件事，不写数据库、不操作文件（除了读提示词）
#
# 用法：
#     from ai.extract import extract_residents
#     居民列表 = extract_residents("某某社区有3位孤寡老人...")
#     if not 居民列表:
#         print("没有抽取出居民信息")
#     for r in 居民列表:
#         print(r["姓名"], r["年龄"])

import sys
import os
import re
import json
import datetime

# 确保项目根目录在 sys.path 中（支持直接运行本文件测试）
_项目根 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _项目根 not in sys.path:
    sys.path.insert(0, _项目根)

from ai.deepseek_client import chat


# ===========================================
# load_prompt() — 加载并预处理提示词
# ===========================================

def load_prompt():
    """
    从 ai/prompt_extract.txt 读取提示词正文。
    自动将 {today} 替换为当天日期（YYYY-MM-DD）。

    返回值：
        完整的提示词字符串

    异常：
        文件不存在 → FileNotFoundError（带中文提示）
    """
    当前目录 = os.path.dirname(os.path.abspath(__file__))
    提示词路径 = os.path.join(当前目录, "prompt_extract.txt")

    if not os.path.exists(提示词路径):
        raise FileNotFoundError(f"提示词文件不存在，请确认 {提示词路径} 是否已创建")

    with open(提示词路径, "r", encoding="utf-8") as f:
        内容 = f.read()

    # 替换 {today} 为当天日期
    今天 = datetime.date.today().isoformat()
    内容 = 内容.replace("{today}", 今天)

    return 内容


# ===========================================
# _parse_json() — 从 AI 回复中安全提取 JSON
# ===========================================

def _parse_json(text):
    """
    从 AI 返回的文本中提取 JSON 对象或数组。

    按以下顺序尝试：
        1. 去掉 markdown 代码块标记（```json ... ```）
        2. 直接 json.loads()
        3. 正则提取第一个 {...} 或 [...]
        4. 尝试修复常见 JSON 错误（尾逗号、单引号等）

    参数：
        text — AI 返回的原始文本

    返回值：
        解析后的 Python 对象（dict 或 list）

    异常：
        全部失败 → ValueError（由上层捕获处理）
    """
    if not text or not text.strip():
        raise ValueError("AI 返回了空内容，无法解析")

    原始文本 = text.strip()

    # ---- 第一步：去掉 markdown 代码块标记 ----
    # 匹配 ```json ... ``` 或 ``` ... ```
    代码块匹配 = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", 原始文本, re.DOTALL)
    if 代码块匹配:
        原始文本 = 代码块匹配.group(1).strip()

    # ---- 第二步：尝试直接解析 ----
    try:
        return json.loads(原始文本)
    except json.JSONDecodeError:
        pass

    # ---- 第三步：用 JSONDecoder.raw_decode 提取第一个合法 JSON ----
    # raw_decode 从字符串中扫描，找到第一个完整 JSON 值并返回 (obj, end_pos)
    # 比正则贪婪匹配安全：不会跨 JSON 片段吞并，且自然处理嵌套括号
    decoder = json.JSONDecoder()
    待扫描 = 原始文本
    最大尝试次数 = 50  # 防止恶意输入导致 O(n²) 退化
    尝试计数 = 0
    while 待扫描 and 尝试计数 < 最大尝试次数:
        尝试计数 += 1
        # 跳到第一个 { 或 [ 的位置
        首个括号位置 = -1
        for i, ch in enumerate(待扫描):
            if ch in ('{', '['):
                首个括号位置 = i
                break
        if 首个括号位置 == -1:
            break  # 没有找到任何 JSON 结构
        try:
            obj, end = decoder.raw_decode(待扫描[首个括号位置:])
            return obj
        except json.JSONDecodeError:
            # 当前位置解析失败，跳过这个字符继续扫描
            待扫描 = 待扫描[首个括号位置 + 1:]

    # ---- 第四步：修复常见 JSON 格式错误后再试 ----
    # 优先修复从原文中找到的 JSON 候选片段（而非全文），提高成功率
    候选片段 = None
    for 起始符号, 结束符号 in [('{', '}'), ('[', ']')]:
        起始位置 = 原始文本.find(起始符号)
        if 起始位置 != -1:
            结束位置 = 原始文本.rfind(结束符号)
            if 结束位置 > 起始位置:
                候选片段 = 原始文本[起始位置:结束位置 + 1]
                break
    if 候选片段 is None:
        候选片段 = 原始文本  # 完全找不到 JSON 结构，只能修复全文

    修复后 = _修复常见JSON错误(候选片段)
    if 修复后:
        try:
            return json.loads(修复后)
        except json.JSONDecodeError:
            pass

    # ---- 全部失败 ----
    # 注意：不在错误信息中显示 AI 返回内容，避免泄露居民个人信息
    raise ValueError(f"无法从 AI 回复中提取有效 JSON（共{len(原始文本)}字符），返回内容非JSON格式")


def _修复常见JSON错误(text):
    """
    尝试修复 AI 返回 JSON 时的常见错误：
        - 尾逗号（如 [1,2,] 或 {"a":1,}）
        - 单引号代替双引号
        - 属性名没加引号

    参数：
        text — 可能有格式问题的 JSON 文本

    返回值：
        修复后的文本，如果无法修复则返回 None
    """
    if not text or not text.strip():
        return None

    结果 = text.strip()

    # 去掉尾逗号：逗号后面紧跟 ] 或 } 的情况
    结果 = re.sub(r",\s*([\]}])", r"\1", 结果)

    # 单引号替换为双引号：只替换作为 JSON 键/值定界符的单引号
    # 策略：替换紧跟在 :空格 或 {[ 后面的单引号，以及后面紧跟 :,}] 的单引号
    # 这样不会误伤字符串内容中的单引号（如 "O'Brien"）
    结果 = re.sub(r"(?<=[\{\[:,:\s])'([^']*?)'(?=\s*[\},\]:])", r'"\1"', 结果)
    # 如果上面没匹配到且整段看起来全是单引号JSON（无任何双引号且单引号数量≥4），
    # 回退到保守替换：只替换键名周围的单引号
    if "'" in 结果 and '"' not in 结果 and 结果.count("'") >= 4:
        # 只替换看起来像键名的单引号：后面紧跟冒号
        结果 = re.sub(r"'([^']+)'(?=\s*:)", r'"\1"', 结果)

    # 属性名没加引号：像 {name: "张三"} → {"name": "张三"}
    # 匹配模式：单词后跟冒号（不分大小写）
    结果 = re.sub(r'([{,]\s*)([a-zA-Z_]\w*)\s*:', r'\1"\2":', 结果)

    return 结果


# ===========================================
# _validate_and_fix_resident() — 校验并修正居民记录字段类型
# ===========================================

def _validate_and_fix_resident(居民记录):
    """
    校验并修正单条居民记录的字段类型。
    防止 AI 返回的 birth_estimated 是字符串 "0"/"1" 或 "true" 等非预期类型，
    导致下游数据库插入报错。

    参数：
        居民记录 — 单条居民 dict

    返回值：
        修正后的 dict（直接修改原 dict 并返回），校验失败返回原记录
    """
    if not isinstance(居民记录, dict):
        return 居民记录

    # birth_estimated：只接受 0 或 1，其余情况保守设为 1
    be = 居民记录.get("birth_estimated")
    if be is not None:
        if isinstance(be, str):
            be_stripped = be.strip().lower()
            if be_stripped in ("0", "false", "no"):
                居民记录["birth_estimated"] = 0
            elif be_stripped in ("1", "true", "yes"):
                居民记录["birth_estimated"] = 1
            else:
                居民记录["birth_estimated"] = 1  # 无法判断时保守标为估算
        elif isinstance(be, bool):
            居民记录["birth_estimated"] = 1 if be else 0
        elif isinstance(be, (int, float)):
            居民记录["birth_estimated"] = 1 if be else 0
        else:
            居民记录["birth_estimated"] = 1

    # age：必须是 int 或 null，不接受 float/string
    ag = 居民记录.get("age")
    if ag is not None:
        if isinstance(ag, str):
            try:
                居民记录["age"] = int(float(ag))
            except (ValueError, TypeError):
                居民记录["age"] = None
        elif isinstance(ag, float):
            居民记录["age"] = int(ag)
        elif not isinstance(ag, int):
            居民记录["age"] = None

    # gender：只允许 "男""女""未知"，其余归一化
    g = 居民记录.get("gender")
    if g is not None and isinstance(g, str):
        g_stripped = g.strip()
        if g_stripped in ("男性", "先生", "男同志", "Man", "M", "man", "m"):
            居民记录["gender"] = "男"
        elif g_stripped in ("女性", "女士", "女同志", "Woman", "F", "woman", "f"):
            居民记录["gender"] = "女"
        elif g_stripped in ("", "无", "不详", "未知", "不清楚"):
            居民记录["gender"] = "未知"
        elif g_stripped not in ("男", "女", "未知"):
            居民记录["gender"] = "未知"  # 无法识别的值统一归为未知

    # id_card：必须是字符串，防止 AI 返回数字导致丢失前导 0
    ic = 居民记录.get("id_card")
    if ic is not None and not isinstance(ic, str):
        居民记录["id_card"] = str(ic)

    # 空字符串→null 统一兜底：phone/address/household/id_card/note 等文本字段
    # gender 已在上方处理（空→"未知"），这里处理其余字段
    for 文本字段 in ("phone", "address", "household", "grid_name",
                      "id_card", "birth_date", "note"):
        val = 居民记录.get(文本字段)
        if isinstance(val, str) and val.strip() == "":
            居民记录[文本字段] = None

    # birth_estimated 逻辑校验：如果 birth_date 以 -01-01 结尾（只有年份精度），
    # 强制 birth_estimated=1（代码层二次兜底，防止 AI 违反提示词规则）
    bd = 居民记录.get("birth_date")
    if isinstance(bd, str) and bd.endswith("-01-01") and len(bd) == 10:
        居民记录["birth_estimated"] = 1

    return 居民记录


# ===========================================
# extract_residents() — 从文本块提取居民信息
# ===========================================

def extract_residents(chunk_text, source_file=""):
    """
    调用 AI 从一段文本中抽取居民结构化信息。

    参数：
        chunk_text   — 包含居民描述的文本块（字符串）
        source_file  — 来源文件名（可选），用于追溯数据来源

    返回值：
        居民信息列表 list[dict]，每个 dict 代表一位居民
        失败或未抽取到时返回空列表 []
    """
    # ---- 第零步：校验输入 ----
    if chunk_text is None:
        print("⚠ 文本块为 None，跳过抽取")
        return []
    if isinstance(chunk_text, bytes):
        # bytes 需要解码，不能用 str()（会变成 "b'...'"）
        try:
            chunk_text = chunk_text.decode("utf-8")
        except UnicodeDecodeError:
            # 尝试 GBK（Windows 中文环境常见）
            try:
                chunk_text = chunk_text.decode("gbk")
            except Exception:
                print("⚠ 文本块编码无法识别，跳过抽取")
                return []
    elif not isinstance(chunk_text, str):
        print(f"⚠ 文本块类型异常（{type(chunk_text).__name__}），已转为字符串")
        chunk_text = str(chunk_text)
    # 移除可能干扰 JSON 解析的控制字符（空字节等）
    if "\0" in chunk_text:
        chunk_text = chunk_text.replace("\0", "")
    if not chunk_text or not chunk_text.strip():
        print("⚠ 文本块为空，跳过抽取")
        return []

    # ---- 第一步：获取系统提示词 ----
    try:
        系统提示词 = load_prompt()
    except MemoryError:
        raise  # 系统级异常，不吞没
    except FileNotFoundError as e:
        print(f"❌ 提示词加载失败：{e}")
        return []
    except Exception as e:
        print(f"❌ 读取提示词文件时出错：{e}")
        return []

    # ---- 第二步：调用 AI 进行抽取 ----
    print("  正在调用 AI 抽取居民信息...")
    回复 = chat(
        prompt=chunk_text,
        system_prompt=系统提示词,
        temperature=0.1,
        max_tokens=4000,
        timeout=60,
    )

    # ---- 第三步：检查 AI 返回是否成功 ----
    if 回复.startswith("❌"):
        print(f"❌ AI 抽取失败：{回复}")
        return []

    # ---- 第四步：解析返回的 JSON ----
    try:
        居民列表 = _parse_json(回复)
    except ValueError as e:
        print(f"❌ 第一次 JSON 解析失败：{e}")
        # 重试一次（AI 偶尔输出格式异常，再问一次通常能纠正）
        print("  正在重试（第2次）...")
        重试提示词 = 系统提示词 + "\n\n【重要提醒】上次你的输出不是合法JSON。请严格只输出JSON，不加任何前缀后缀或markdown标记。"
        回复2 = chat(
            prompt=chunk_text,
            system_prompt=重试提示词,
            temperature=0.0,  # 重试时温度降到最低
            max_tokens=4000,
            timeout=60,
        )
        if 回复2.startswith("❌"):
            print(f"❌ 重试失败：{回复2}")
            return []
        try:
            居民列表 = _parse_json(回复2)
        except ValueError as e2:
            print(f"❌ 重试后仍然无法解析 JSON：{e2}")
            return []
        except Exception as e2:
            print(f"❌ 重试解析过程出现意外错误：{e2}")
            return []
    except MemoryError:
        raise  # 系统级异常，不吞没
    except Exception as e:
        print(f"❌ 解析过程出现意外错误：{e}")
        return []

    # ---- 第五步：确保返回值是列表 ----
    # AI 可能返回单个 dict（一个居民），统一转成列表
    if isinstance(居民列表, dict):
        # 可能是 { "residents": [...] } 这种包裹格式
        if "residents" in 居民列表:
            居民列表 = 居民列表["residents"]
        elif "居民" in 居民列表:
            居民列表 = 居民列表["居民"]
        else:
            居民列表 = [居民列表]

    if not isinstance(居民列表, list):
        print(f"⚠ AI 返回了非列表结构（{type(居民列表).__name__}），无法处理")
        return []

    # ---- 过滤掉列表中非 dict 的元素（防止下游拿到字符串等非预期类型）----
    过滤后 = [x for x in 居民列表 if isinstance(x, dict)]
    if len(过滤后) < len(居民列表):
        print(f"⚠ 从 AI 返回中剔除了 {len(居民列表) - len(过滤后)} 个非居民记录")
    居民列表 = 过滤后

    # ---- 第五步半：逐条校验并修正字段类型 ----
    for i, 居民 in enumerate(居民列表):
        居民列表[i] = _validate_and_fix_resident(居民)

    # ---- 第六步：补充来源文件字段 ----
    if source_file:
        for 居民 in 居民列表:
            if isinstance(居民, dict):
                居民["_source_file"] = source_file

    return 居民列表


# ===========================================
# __main__ — 直接运行本文件时的自测
# ===========================================

if __name__ == "__main__":
    print("=" * 50)
    print("  居民信息提取模块 — 自测")
    print("=" * 50)
    print()

    # ---- 测试 1：加载提示词 ----
    print("【测试1】加载提示词文件")
    try:
        提示词 = load_prompt()
        print(f"  ✅ 提示词加载成功，共 {len(提示词)} 字")
        print(f"  前100字预览：{提示词[:100]}...")
    except FileNotFoundError as e:
        print(f"  ⚠ 提示词文件不存在：{e}")
        print("  （这是正常的，等你创建 prompt_extract.txt 后即可使用）")
    except Exception as e:
        print(f"  ❌ 加载失败：{e}")
    print()

    # ---- 测试2：JSON 解析能力 ----
    print("【测试2】_parse_json 解析能力")
    测试用例列表 = [
        # （输入，期望类型或"error"，标签）
        ('{"姓名": "张三", "年龄": 65}', dict, "正常JSON对象"),
        ('[{"姓名": "张三"}, {"姓名": "李四"}]', list, "正常JSON数组"),
        ('```json\n{"姓名": "张三"}\n```', dict, "带markdown代码块"),
        ('一些废话\n{"姓名": "王五"}\n更多废话', dict, "前后有废话"),
        ('[{"姓名": "赵六",},]', dict, "尾逗号数组（修复后提取内部对象）"),
        # --- 新增边界用例 ---
        ("{'name': '测试'}", dict, "单引号JSON（需修复）"),
        ('{"name": "O\'Brien"}', dict, "字符串含单引号（不误伤）"),
        ('{"a":1} 说明文字 {"b":2}', dict, "多JSON片段（不贪婪，取第一个）"),
        ('', "error", "空字符串（应抛异常）"),
        ('纯中文无JSON无括号', "error", "无JSON内容（应抛异常）"),
        ('{"a":1,}', dict, "尾逗号对象"),
        ('[1,2,]', list, "尾逗号数组"),
    ]

    for 测试文本, 期望结果, 标签 in 测试用例列表:
        if 期望结果 == "error":
            # 期望抛异常
            try:
                _parse_json(测试文本)
                print(f"  ❌ {标签}：应该抛异常但却解析成功了")
            except ValueError:
                print(f"  ✅ {标签}：正确抛出 ValueError")
            except Exception as e:
                print(f"  ✅ {标签}：抛出异常 {type(e).__name__}（非预期类型但可接受）")
        else:
            # 期望解析成功
            try:
                结果 = _parse_json(测试文本)
                类型名 = type(结果).__name__
                if isinstance(结果, 期望结果):
                    print(f"  ✅ {标签}：解析为 {类型名}，通过")
                else:
                    print(f"  ⚠ {标签}：解析为 {类型名}，期望 {期望结果.__name__}")
            except ValueError as e:
                print(f"  ❌ {标签}：解析失败 — {e}")
    print()

    # ---- 测试2.5：_validate_and_fix_resident 类型修正测试 ----
    print("【测试2.5】_validate_and_fix_resident 类型修正")
    测试居民列表 = [
        ({"name": "张三", "birth_estimated": "1", "age": "68"},
         {"birth_estimated": 1, "age": 68}, "字符串数字→整数"),
        ({"name": "李四", "gender": "男性"},
         {"gender": "男"}, "性别归一化（男性→男）"),
        ({"name": "王五", "birth_estimated": True},
         {"birth_estimated": 1}, "布尔true→整数1"),
        ({"name": "赵六", "birth_estimated": "false", "age": 70.5},
         {"birth_estimated": 0, "age": 70}, "字符串false→0, float age→int"),
        ({"name": "孙七", "gender": "F"},
         {"gender": "女"}, "性别F→女"),
        ({"name": "周八", "gender": "", "id_card": 123456},
         {"gender": "未知", "id_card": "123456"}, "空gender→未知, int id_card→str"),
    ]
    for 输入, 期望值, 标签 in 测试居民列表:
        修正后 = _validate_and_fix_resident(dict(输入))  # 拷贝避免修改原dict
        全部通过 = True
        for k, v in 期望值.items():
            if 修正后.get(k) != v:
                print(f"  ❌ {标签}：期望{k}={v}({type(v).__name__})，实际{k}={修正后.get(k)}({type(修正后.get(k)).__name__})")
                全部通过 = False
        if 全部通过:
            print(f"  ✅ {标签}：通过")
    print()

    # ---- 测试3：可选抽取测试 ----
    print("【测试3】实际抽取测试（需要提示词文件和 AI 连接）")
    测试文本 = "张大爷今年68岁，住在3号楼，患有高血压。"
    try:
        结果 = extract_residents(测试文本, source_file="测试文件.txt")
        if 结果:
            print(f"  ✅ 抽取成功，共 {len(结果)} 位居民：")
            for i, r in enumerate(结果):
                print(f"    居民{i+1}：{json.dumps(r, ensure_ascii=False, indent=6)}")
        else:
            print("  ⚠ 未抽取出居民信息（可能是提示词文件缺失或 AI 连接问题）")
    except Exception as e:
        print(f"  ❌ 抽取过程出错：{e}")

    print()
    print("自测完成。")
