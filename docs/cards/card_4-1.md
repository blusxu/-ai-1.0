# 交接卡片：4-1 人话 → 查询意图

## 1. 本模块目标（一句话）
> 写 `ai/query_understand.py` + `ai/prompt_query.txt`，让 DeepSeek 把"找出所有独居老人"理解成结构化查询意图JSON（查什么、什么条件），**只输出意图JSON，不执行**。意图能翻译成人话回显给用户确认。

## 2. 依赖的前置模块
- 模块3-1（DeepSeek 连接打通）必须已验收 ✅
- 模块3-2（信息抽取，提供 `_parse_json` 复用）必须已验收 ✅
- 模块1-3b（数据库操作，提供 `get_all_tag_names`）必须已验收 ✅
- db/api_cheatsheet.md
- ai/deepseek_client.py
- ai/extract.py（复用 `_parse_json`）

## 3. 会读/会改的文件
- 会读：ai/deepseek_client.py、ai/extract.py、db/db_operations.py、db/api_cheatsheet.md
- 会新建：ai/prompt_query.txt、ai/query_understand.py、docs/cards/card_4-1.md（本卡片）

## 4. 新窗口开局必读文件
1. CLAUDE.md
2. DECISIONS.md
3. PROGRESS.md
4. ARCHITECTURE.md
5. 本卡片
6. db/api_cheatsheet.md

## 5. 关键上下文

### 5.1 查询意图JSON结构
```python
{
    "action": "count"|"list"|"detail",
    "conditions": {
        "name": None,        # 姓名模糊匹配
        "gender": None,      # "男"/"女"
        "min_age": None,     # 最小年龄
        "max_age": None,     # 最大年龄
        "grid_name": None,   # 网格精确匹配
        "tags": [],          # 标签名列表（AND逻辑）
        "keyword": None,     # 多字段关键词兜底
    },
    "sort_by": None,         # "age"/"name"/"created_at"
    "sort_order": "desc",
    "limit": 200,            # 上限500
    "human_phrase": "",      # 回显给用户确认的中文
    "needs_clarification": False,
    "clarification_question": None,
    "original_query": "",
}
```

### 5.2 要实现的公开函数
- `load_query_prompt(tag_list=None)` — 读取 prompt_query.txt，替换 {today} 和 {tag_list}
- `_validate_and_fix_intent(意图)` — 校验并修正意图结构，7大校验项
- `understand_query(user_query)` — 主入口：自然语言 → 意图JSON

### 5.3 核心红线
- 只发用户那句话+字段名清单给AI，绝不发居民数据
- AI只输出意图JSON，不生成SQL
- 标签列表从数据库动态读取（get_all_tag_names）
- JSON解析失败自动重试1次（temperature=0.0）

## 6. 验收标准清单
- [x] 多种说法的查询都能返回正确意图JSON
- [x] 意图能转成人话回显（human_phrase）
- [x] 含糊指令能要求澄清（needs_clarification=true）
- [x] 标签从数据库动态读取
- [x] 意图结构校验完整（7大项）
- [x] JSON解析失败有重试机制
- [x] 错误提示用中文大白话

---
## 开场指令（复制这一整段发给新窗口）
你将接续开发"社区AI网格助手"项目。请严格按步骤做，不要自由发挥：
1. 按顺序读这些文件，读完各用一句话告诉我讲了什么：
   CLAUDE.md → DECISIONS.md → PROGRESS.md → ARCHITECTURE.md →
   docs/cards/card_4-1.md → db/api_cheatsheet.md
2. 读完用三句话复述：①项目在干嘛 ②本模块目标 ③上一模块做完了什么、本模块在它基础上做什么
3. 等我回"确认无误"再动手写代码。在我确认前不要改任何文件。
4. 全程遵守 CLAUDE.md 的开发原则（最小修改、先解释再改、不乱装依赖）。
