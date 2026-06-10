# 交接卡片：4-2 执行查询 + 程序统计人数 + 大白话讲结果

## 1. 本模块目标（一句话）
> 写 `ai/query_execute.py`，拿4-1的意图 → 调 db_operations 查询函数 → 拿结果 → **人数/占比由程序数（绝不让AI算数）** → 用大白话回给用户。覆盖查找、筛选、找特殊群体、自定义标签。查询结果含AI推测标签时回话顺带提醒"建议核实"。

## 2. 依赖的前置模块
- 模块4-1（query_understand.py，提供意图JSON格式）必须已验收 ✅
- 模块1-3b（db_operations.py，提供 search_residents/count_residents/get_tags/get_extra_fields）必须已验收 ✅
- db/api_cheatsheet.md

## 3. 会读/会改的文件
- 会读：ai/query_understand.py、db/db_operations.py、db/api_cheatsheet.md
- 会新建：ai/query_execute.py、docs/cards/card_4-2.md（本卡片）

## 4. 新窗口开局必读文件
1. CLAUDE.md
2. DECISIONS.md
3. PROGRESS.md
4. ARCHITECTURE.md
5. 本卡片
6. db/api_cheatsheet.md

## 5. 关键上下文

### 5.1 返回结构
```python
{
    "success": True/False,
    "action": "count"|"list"|"detail",
    "total": 0,              # 程序统计，绝不靠AI
    "residents": [],
    "message": "",           # 给用户看的大白话
    "ai_guess_warning": False,
    "error": None,
}
```

### 5.2 要实现的函数
- `_query_residents(conditions, limit=1000)` — 条件查询，多标签AND用交集（不重新查询，避免limit截断丢结果）
- `_count_for_conditions(conditions)` — 统计人数，单标签用 count_residents，多标签用 _query_residents
- `_sort_residents(居民列表, sort_by, sort_order)` — Python端排序（age/name/created_at）
- `_format_resident_brief(r)` — 简要信息格式化（一行）
- `_format_resident_detail(r, tags, extras)` — 详细信息格式化（多行档案）
- `_check_ai_guess_tags(residents)` — 检查是否有未确认的AI推测标签
- `_execute_count` / `_execute_list` / `_execute_detail` — 三种action执行函数
- `execute_query(intent)` — 主入口

### 5.3 核心红线
- 人数由程序算（count_residents 返回整数），绝不让AI算数
- 绝不把居民数据发给AI
- 结果用中文大白话，不返回JSON给用户
- 空结果友好提示、>500人建议缩小范围
- AI推测标签提醒（在 detail 中跟踪检测，避免重复DB查询）

## 6. 验收标准清单
- [x] 问"有多少党员""列出独居老人"，能返回正确结果
- [x] 人数由程序算准并用中文说清
- [x] 含推测标签有提醒（ai_guess_warning=True + message追加提醒）
- [x] 多标签AND逻辑正确（取交集）
- [x] 空结果友好提示
- [x] 超过500人建议缩小范围
- [x] detail查询上限保护（≤20条）
- [x] needs_clarification 拦截（不执行查询，直接返回澄清问题）
- [x] 所有错误用中文大白话

---
## 开场指令（复制这一整段发给新窗口）
你将接续开发"社区AI网格助手"项目。请严格按步骤做，不要自由发挥：
1. 按顺序读这些文件，读完各用一句话告诉我讲了什么：
   CLAUDE.md → DECISIONS.md → PROGRESS.md → ARCHITECTURE.md →
   docs/cards/card_4-2.md → db/api_cheatsheet.md
2. 读完用三句话复述：①项目在干嘛 ②本模块目标 ③上一模块做完了什么、本模块在它基础上做什么
3. 等我回"确认无误"再动手写代码。在我确认前不要改任何文件。
4. 全程遵守 CLAUDE.md 的开发原则（最小修改、先解释再改、不乱装依赖）。
