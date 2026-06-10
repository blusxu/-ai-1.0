# 交接卡片：3-4a 预览确认表 + 查重 + 固定字段入库

## 1. 本模块目标（一句话）
> 把 AI 抽取的居民结果做查重、构建预览数据、用户确认后写入数据库固定字段。

## 2. 依赖的前置模块
- 阶段0、阶段1、阶段2 全部完成
- 模块3-1（DeepSeek 连接打通）✅
- 模块3-2a/3-2b（居民信息抽取）✅
- 模块3-3（标签推断）✅
- `db/api_cheatsheet.md` — 数据库函数速查

## 3. 会读/会改的文件
- 会读：
  - `ai/extract.py` — 调用 extract_residents()
  - `ai/tag_infer.py` — 调用 infer_tags()
  - `db/db_operations.py` — 调用 add_resident/search_residents/update_resident/add_extra_field/update_extra_field/get_extra_fields
  - `db/database.py` — 调用 get_connection()
- 会改/新建：
  - `ai/import_pipeline.py` — **新建**
- 修改过的文件：
  - `db/db_operations.py` — add_resident/update_resident/add_extra_field 新增可选参数 `conn=None`，支持外部事务控制

## 4. 新窗口开局必读文件（按顺序）
1. CLAUDE.md（规则）
2. DECISIONS.md（12项铁律+关键决策）
3. PROGRESS.md（做到哪了）
4. ARCHITECTURE.md（表结构现状）
5. 本卡片
6. db/api_cheatsheet.md（数据库函数小抄）
7. ai/extract.py（了解 extract_residents 返回格式）
8. ai/tag_infer.py（了解 infer_tags 返回格式）

## 5. 关键上下文

### 5.1 公开函数（4个）

```python
# 1. 查重
dedup_check(extracted_residents) -> list of (index, duplicates)
# 策略：姓名+身份证号 → 姓名+地址（精确匹配）
# 姓名含 LIKE 通配符(%和_)会自动转义

# 2. 构建预览
build_preview(extracted_residents) -> list[dict]
# 每个 dict: {index, data, has_duplicate, duplicates, uncertain_fields}
# duplicates 中的居民记录已做 id_card/phone 脱敏

# 3. 入库
import_residents(confirmed_list, source_file="", action_map=None) -> dict
# action_map: {index: "skip"|"overwrite"|"add"}
# 返回: {imported, skipped, updated, errors}
# 单次最多500条，超出会拒绝

# 4. 一键管线
run_pipeline(chunk_text, source_file="") -> dict
# 返回: {preview, tags}
```

### 5.2 extract_residents() 返回格式
- 每个居民 dict 字段（英文key）：name, gender, birth_date, birth_estimated(0/1), age, id_card, phone, address, household, grid_name, note
- 可能有 extras: list[dict]，每项 {field_key, field_value, category}
- 可能有 _source_file

### 5.3 infer_tags() 返回格式
- list[dict]，每项：resident_index, tag_name, source_type, confidence, evidence

### 5.4 数据流
```
extract_residents() → build_preview() → 用户修改确认 → import_residents()
                   → infer_tags() → 标签暂时不在此模块入库（留给3-4b）
```

### 5.5 设计决策
- 查重只做精确匹配，不做模糊（按规划要求）
- 查重只报告不阻止，由用户决定 skip/overwrite/add
- 事务保护：import_residents 使用单一连接+统一commit，失败则全部回滚
- 敏感数据：日志中的姓名/身份证/电话做了脱敏处理
- 数据量上限：单次导入最多500条
- 扩展字段 overwrite 时先检查是否已存在同 key，存在则更新值（防重复）

## 6. 当前进度
- [x] 待开始  [x] 进行中  [x] 已完成验收
- 备注：2026-06-09 完成。实现+多角度审查+修复，共8个子智能体参与。db_operations.py 的 add_resident/update_resident/add_extra_field 新增了 conn 参数支持事务。

## 7. 验收标准清单
- [x] 能预览 AI 抽取结果（build_preview 返回结构化数据）
- [x] 查重按"姓名+身份证"或"姓名+地址"精确匹配
- [x] 确认后固定字段正确入库（import_residents 工作正常）
- [x] 不确认不写库
- [x] 重复记录能提示并让用户选择操作（skip/overwrite/add）
- [x] 错误不闪退，中文提示
- [x] 身份证/电话在日志中脱敏
- [x] 空列表等边界输入安全处理
- [x] db_operations.py 修改向后兼容（不传 conn 时行为不变）

---
## 开场指令（复制这一整段发给新窗口）
你将接续开发"社区AI网格助手"项目。请严格按步骤做，不要自由发挥：
1. 按顺序读这些文件，读完各用一句话告诉我讲了什么：
   CLAUDE.md → DECISIONS.md → PROGRESS.md → ARCHITECTURE.md →
   docs/cards/card_3-4b.md → db/api_cheatsheet.md
2. 读完用三句话复述：①项目在干嘛 ②本模块目标 ③上一模块做完了什么、本模块在它基础上做什么
3. 等我回"确认无误"再动手写代码。在我确认前不要改任何文件。
4. 全程遵守 CLAUDE.md 的开发原则（最小修改、先解释再改、不乱装依赖）。
