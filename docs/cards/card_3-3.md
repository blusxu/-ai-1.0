# 交接卡片：3-3 标签推断 + 来源标记

## 1. 本模块目标（一句话）
> 写 `ai/tag_infer.py` + `ai/prompt_tag.txt`，按明规则推断标签，严格区分 document/ai_guess，敏感标签只认明写。

## 2. 依赖的前置模块
- 3-1（DeepSeek连接打通）✅
- 3-2a（主路径抽取）✅
- 3-2b（边界情况打磨）✅ — 本卡片依赖此模块的 `extract_residents()` 输出

## 3. 会读/会改的文件
- 会读：`ai/extract.py`（取抽取结果）、`db/db_operations.py`（标签函数）、`db/api_cheatsheet.md`
- 会改/新建：`ai/tag_infer.py`、`ai/prompt_tag.txt`

## 4. 新窗口开局必读文件（按顺序）
1. CLAUDE.md（规则）
2. DECISIONS.md（12项依据+关键决策）
3. PROGRESS.md（做到哪了）
4. ARCHITECTURE.md（表结构+AI接口）
5. 本卡片
6. db/api_cheatsheet.md（标签相关函数小抄）

## 5. 当前进度
- [ ] 待开始  [ ] 进行中  [x] 已完成验收
- 备注：2026-06-09 完成。tag_infer.py (567行) + prompt_tag.txt (113行)。双层推断（规则+AI），敏感标签代码层强制拦截。

## 6. 验收标准清单（全打勾才算完成）
- [x] 高龄老人能按年龄推断并标 ai_guess + 理由
- [x] 低保户/上访户/六失一偏/残疾等敏感标签不被AI凭空猜出
- [x] 来源正确区分：document / ai_guess / manual
- [x] 每个标签带来源、推测理由、confirmed=0（AI推测默认未确认）

---
## 开场指令（复制这一整段发给新窗口）
你将接续开发"社区AI网格助手"项目。请严格按步骤做，不要自由发挥：
1. 按顺序读这些文件，读完各用一句话告诉我讲了什么：
   CLAUDE.md → DECISIONS.md → PROGRESS.md → ARCHITECTURE.md →
   docs/cards/card_3-3.md → db/api_cheatsheet.md
2. 读完用三句话复述：①项目在干嘛 ②本模块目标 ③上一模块做完了什么、本模块在它基础上做什么
3. 等我回"确认无误"再动手写代码。在我确认前不要改任何文件。
4. 全程遵守 CLAUDE.md 的开发原则（最小修改、先解释再改、不乱装依赖）。
