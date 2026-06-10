# 交接卡片：3-4b 动态字段 + 标签入库

## 1. 本模块目标（一句话）
> 在 import_pipeline.py 中补全：把 AI 推断的标签写入 tag 表；完善动态字段入库；提供端到端的完整导入管线。

## 2. 依赖的前置模块
- 模块3-4a（预览确认+查重+固定字段入库）必须已验收 ✅
- db/db_operations.py（add_tag/get_tags/confirm_tag 等）
- ai/extract.py（extract_residents）
- ai/tag_infer.py（infer_tags）
- db/api_cheatsheet.md

## 3. 会读/会改的文件
- 会读：ai/extract.py、ai/tag_infer.py、db/db_operations.py、db/api_cheatsheet.md、docs/cards/card_3-4a.md
- 会改：ai/import_pipeline.py（主要）、db/db_operations.py（add_tag 加 conn 参数）
- 会新建：docs/cards/card_3-4b.md（本卡片）

## 4. 新窗口开局必读文件
1. CLAUDE.md
2. DECISIONS.md
3. PROGRESS.md
4. ARCHITECTURE.md
5. 本卡片
6. db/api_cheatsheet.md

## 5. 关键上下文

### 5.1 要实现的公开函数
- import_tags(tags_list, resident_id_map, veto_tags=None, conn=None) → dict — 将标签列表写入数据库
- run_full_pipeline(chunk_text, source_file="") → dict — 端到端：抽取→推断→预览→入库
- import_residents() 更新：新增 tags_list/veto_tags 参数

### 5.2 标签数据流
infer_tags() → [{resident_index, tag_name, source_type, confidence, evidence}] 
→ import_tags() 将 resident_index 映射为真实 resident_id 
→ 调用 add_tag() 写入 tag 表

### 5.3 设计决策
- add_tag 需要新增 conn=None 参数以支持事务保护
- 标签写入和居民写入必须在同一事务中
- 用户否决的标签（veto_tags）不写入
- 标签去重：同一居民同一标签名不重复写入

## 6. 当前进度
- [x] 待开始  [x] 进行中  [x] 已完成验收
- 备注：2026-06-09 完成。15个子智能体参与开发+审查，发现7个问题全部修复。新增 import_tags/run_full_pipeline/_写入标签，add_tag 增加 conn 参数。

## 7. 验收标准清单
- [x] add_tag 支持 conn 参数，向后兼容
- [x] import_tags 正确写入标签，支持事务
- [x] import_residents 支持标签参数，标签和居民在同一事务中
- [x] run_full_pipeline 端到端可运行：AI抽取→标签推断→预览→全部入库
- [x] 用户否决的标签（veto_tags）不写入数据库
- [x] 同一居民同一标签名不重复写入
- [x] 错误不闪退，中文提示
- [x] 所有已有功能不受影响（向后兼容）
