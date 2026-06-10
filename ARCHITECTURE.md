# 项目架构现状

> 永远反映数据库和目录真实状态。表结构变动时必须更新。新窗口开局第4个读的文件。

---

## 当前目录结构

```
社区智能体/
├── main.py              # 程序入口（PyQt6 空窗口，标题"社区AI网格助手"）
├── config.py            # 读取 config.json 配置（含 Key 校验）
├── config_example.json  # 配置模板（不含真实 Key，可上传 Git）
├── config.json          # 真实配置（含 Key，已加入 .gitignore）
├── requirements.txt     # Python 依赖清单
├── README.md            # 项目说明
├── .gitignore           # Git 忽略规则
├── DECISIONS.md         # 12项铁律 + 关键决策
├── PROGRESS.md          # 总进度看板
├── ARCHITECTURE.md      # 本文件
│
├── ai/                  # AI 相关代码（阶段3+4已完成 ✅）
│   ├── __init__.py
│   ├── deepseek_client.py  # DeepSeek API 客户端
│   ├── extract.py          # 居民信息抽取
│   ├── prompt_extract.txt  # 抽取提示词
│   ├── tag_infer.py        # 标签推断（3-3 ✅）
│   ├── prompt_tag.txt      # 标签推断提示词（3-3 ✅）
│   ├── import_pipeline.py  # 导入管线：预览+查重+入库（3-4 ✅）
│   ├── query_understand.py # 自然语言→查询意图（4-1 ✅）
│   ├── prompt_query.txt    # 查询意图理解提示词（4-1 ✅）
│   └── query_execute.py    # 执行查询+统计+讲结果（4-2 ✅）
├── db/                  # 数据库相关代码（已完成 ✅）
├── docparser/           # 文档解析代码（已完成 ✅）
│   ├── __init__.py
│   ├── read_word.py       # 读取 .docx 文件
│   ├── read_excel.py      # 读取 .xlsx 文件
│   ├── _gen_word_sample.py  # 生成 Word 示例文件
│   └── _gen_excel_sample.py # 生成 Excel 示例文件
├── ui/                  # 界面代码（阶段5已完成 ✅）
│   ├── __init__.py         # 包初始化
│   ├── main_window.py      # 主窗口（左侧导航+QStackedWidget+状态栏）
│   ├── page_import.py      # 导入文档页（选文件→AI识别→预览→入库）
│   ├── page_chat.py        # 对话查询页（输入→意图回显→表格+人数→导出）
│   ├── page_list.py        # 居民列表/档案页（搜索+分页+档案弹窗+手动标签）
│   ├── page_settings.py    # 设置页（API配置+隐私说明+备份+关于）
│   └── export_excel.py     # 导出Excel工具（身份证/电话自动打码）
├── data/                # 数据文件（数据库、导出文件等）
└── docs/                # 项目文档
    ├── 开发流程任务规划.md  # 总纲领
    └── cards/           # 开发交接卡片
```

---

## 数据库表结构（第一阶段已完成 ✅）

### 表1：`resident` — 居民主表（固定字段）

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | INTEGER PK AUTOINCREMENT | 居民唯一编号 |
| `name` | TEXT | 姓名 |
| `gender` | TEXT | 性别（存"男/女/未知"文字） |
| `birth_date` | TEXT | 出生日期 YYYY-MM-DD，可空 |
| `birth_estimated` | INTEGER | 是否估算：0=精确，1=估算，默认0 |
| `age` | INTEGER | 年龄，可空 |
| `id_card` | TEXT | 身份证号（敏感，发云端前脱敏） |
| `phone` | TEXT | 联系电话 |
| `address` | TEXT | 现住址 |
| `household` | TEXT | 户籍地 |
| `grid_name` | TEXT | 所属网格，可空 |
| `source_file` | TEXT | 来源文件名（简化溯源） |
| `source_row` | INTEGER | 来源行号，可空 |
| `note` | TEXT | 备注 |
| `created_at` | TEXT | 创建时间 ISO 字符串 |
| `updated_at` | TEXT | 最后修改时间 ISO 字符串 |
| `is_deleted` | INTEGER | 软删除：0=正常，1=已删，默认0 |

### 表2：`resident_extra` — 动态扩展字段表

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | INTEGER PK AUTOINCREMENT | 编号 |
| `resident_id` | INTEGER | 关联 resident.id |
| `field_key` | TEXT | 字段名 |
| `field_value` | TEXT | 字段值（统一用文字存） |
| `category` | TEXT | 归类大类 |
| `source_type` | TEXT | 来源：document / ai_guess |
| `created_at` | TEXT | 时间 |

### 表3：`tag` — 标签表

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | INTEGER PK AUTOINCREMENT | 编号 |
| `resident_id` | INTEGER | 关联 resident.id |
| `tag_name` | TEXT | 标签名 |
| `source_type` | TEXT | 来源：document / ai_guess / manual |
| `confidence` | REAL | AI 把握度 0~1（第一版界面不显示） |
| `evidence` | TEXT | 判定依据原文 |
| `confirmed` | INTEGER | 是否确认：0=未确认，1=已确认 |
| `created_at` | TEXT | 时间 |

### 表4：`tag_dict` — 标签字典

| 字段 | 类型 | 说明 |
|------|------|------|
| `id` | INTEGER PK AUTOINCREMENT | 编号 |
| `tag_name` | TEXT | 标签名 |
| `description` | TEXT | 口语解释（AI 读此理解如何判定） |
| `is_sensitive` | INTEGER | 是否敏感：1=敏感，0=普通 |
| `is_builtin` | INTEGER | 1=系统预置，0=用户自定义 |
| `created_at` | TEXT | 时间 |

### 预置标签字典（建库时灌入）

| 标签名 | is_sensitive | 说明 |
|--------|-------------|------|
| 独居老人 | 0 | 60岁以上且单独居住 |
| 党员 | 0 | 政治面貌 |
| 低保户 | 1 | 敏感，只认文档明写 |
| 上访户 | 1 | 敏感，只认文档明写 |
| 六失一偏 | 1 | 敏感，只认文档明写 |
| 高龄老人 | 0 | 年龄≥80，可由AI按年龄推断 |

---

## API 接口（AI 调用点，阶段1已完成）

数据库函数清单见 `db/api_cheatsheet.md`（16个公开函数速查表）。

### 数据库函数概览

| 分类 | 函数 | 说明 |
|------|------|------|
| 连接 | `get_connection()` | 获取数据库连接（自动检查表存在） |
| 初始化 | `init_db()` | 初始化数据库（建表+灌入预置标签，可重复执行） |
| 居民CRUD | `add_resident()` | 新增居民（含参数校验+id_card加密） |
| | `get_resident()` | 按id查询（自动解密id_card） |
| | `update_resident()` | 更新居民信息（自动忽略只读列） |
| | `delete_resident()` | 软删除（设is_deleted=1） |
| | `search_residents()` | 灵活搜索（多条件+分页） |
| | `count_residents()` | 计数 |
| 扩展字段 | `add_extra_field()` | 添加动态扩展字段 |
| | `get_extra_fields()` | 获取扩展字段（可按category筛选） |
| | `update_extra_field()` | 更新扩展字段 |
| | `delete_extra_field()` | 真删除扩展字段 |
| 标签 | `add_tag()` | 打标签（三态校验 document/ai_guess/manual） |
| | `get_tags()` | 获取标签（可按source_type/confirmed筛选） |
| | `confirm_tag()` | 确认标签（幂等） |
| | `delete_tag()` | 真删除标签 |
| 标签字典 | `get_all_tag_names()` | 获取所有标签字典条目 |
| | `add_custom_tag()` | 添加自定义标签（防重复） |

---

## 文档解析模块（阶段2已完成 ✅）

### read_word.py
- `read_docx(file_path)` — 读取 .docx 文件，提取段落和表格
- `chunk_document(parsed_doc, chunk_size=20)` — 将文档切分成小段（为AI处理做准备）

### read_excel.py
- `read_excel(file_path, sheet_name=None)` — 读取 .xlsx 文件，提取表头和数据行
- `get_sheet_names(file_path)` — 列出所有工作表名（不读数据）

---

## AI 连接模块（阶段3进行中）

### deepseek_client.py
- `chat(prompt, system_prompt=None, temperature=0.3, max_tokens=2000, timeout=30)` — 发送消息给DeepSeek，返回AI回复。所有外发数据的唯一出口。

### prompt_extract.txt（3-2a新增 ✅）
- 系统提示词外置文件，定义居民信息抽取规则：固定字段、同义归并、日期处理、动态字段归类、核心禁令
- `{today}` 占位符由代码运行时替换为当天日期

### extract.py（3-2a新增 ✅，3-2b增强 ✅）
- `load_prompt()` — 读取 prompt_extract.txt 并替换 `{today}` 为当天日期
- `extract_residents(chunk_text, source_file="")` — 把文本块发给DeepSeek，返回居民结构化信息列表
  - 输入校验：None/bytes/非字符串/空字节全面防护
  - JSON解析失败时自动重试1次（temperature=0.0）
- `_parse_json(text)` — 4步策略：去代码块→直接解析→raw_decode扫描(防贪婪)→修复常见JSON错误
  - raw_decode 替代正则贪婪匹配，防止多JSON片段误吞
  - 最大扫描50次上限，防止恶意输入DoS
- `_修复常见JSON错误(text)` — 修复尾逗号/单引号/缺引号键名，上下文限定替换不误伤
- `_validate_and_fix_resident(居民记录)` — 类型校验+归一化+空值→null兜底+birth_estimated逻辑校验
  - gender: "男性/先生/M/F"→"男/女/未知"
  - birth_estimated: 字符串/布尔→整数，birth_date为-01-01时强制=1
  - age: 字符串/float→int
  - 文本字段空字符串→null统一兜底
- 温度0.1（重试0.0），max_tokens=4000，全部错误中文提示不闪退

### prompt_tag.txt（3-3新增 ✅）
- 标签推断系统提示词外置文件，定义标签推断规则：党员/独居老人/敏感标签的判定标准
- 明确4个敏感标签红线（低保户/上访户/六失一偏/残疾）：只认document，绝不ai_guess
- 明确告诉AI跳过"高龄老人"标签（由代码规则层处理）
- 输出格式：{"tags": [{"resident_index", "tag_name", "source_type", "confidence", "evidence"}]}

### tag_infer.py（3-3新增 ✅）
- `load_tag_prompt()` — 读取 prompt_tag.txt 并替换 `{today}` 为当天日期
- `_rule_based_tags(居民记录)` — 确定性规则推断：年龄≥80 → 高龄老人（ai_guess + 依据）
- `_ai_infer_tags(居民列表, chunk_text)` — AI辅助标签推断，含两层敏感标签防护：
  - 第一层：提示词禁止AI推测敏感标签
  - 第二层：代码层强制过滤ai_guess的敏感标签
  - JSON解析失败自动重试1次（temperature=0.0）
- `infer_tags(居民列表, chunk_text, source_file="")` — 主入口：规则推断 + AI推断 → 合并去重（规则优先）
  - 输入校验：None/bytes/非列表/空列表全面防护
  - 输出格式：list[dict]，可直接传给 db_operations.add_tag()
- SENSITIVE_TAGS 常量：{"低保户", "上访户", "六失一偏", "残疾"} — 硬编码安全网
- 温度0.1（重试0.0），max_tokens=2000，全部错误中文提示不闪退

### import_pipeline.py（3-4a新增 ✅，3-4b增强 ✅）
- `dedup_check(extracted_residents)` — 数据库查重，双策略：姓名+身份证号 → 姓名+地址，LIKE通配符转义
- `build_preview(extracted_residents)` — 构建预览数据，含重复标记和不确定字段列表，敏感字段脱敏
- `import_residents(confirmed_list, source_file="", action_map=None, tags_list=None, veto_tags=None)` — 入库已确认居民，支持 skip/overwrite/add 三操作，事务保护（全部成功或全部回滚），单次上限500条；3-4b新增标签连带入库
- `run_pipeline(chunk_text, source_file="")` — 一键跑通：AI抽取→标签推断→查重预览
- `_安全显示(文本)` / `_脱敏居民记录(记录)` — 日志输出脱敏工具
- `_提取居民字段(居民)` / `_新增居民(居民, ...)` / `_写入扩展字段(居民id, 居民, conn=None)` — 内部辅助函数
- `_写入标签(resident_id, 标签列表, conn=None)` — 写入居民标签（3-4b新增）
- `import_tags(tags_list, resident_id_map, veto_tags=None, conn=None)` — 标签批量入库，含否决标签过滤（3-4b新增）
- `run_full_pipeline(chunk_text, source_file="")` — 端到端完整导入管线：抽取→标签推断→查重→入库居民+动态字段+标签（3-4b新增）
- db_operations.py 配套修改：add_resident/update_resident/add_extra_field/add_tag 新增可选参数 `conn=None` 支持外部事务

### prompt_query.txt（4-1新增 ✅）
- 查询意图理解系统提示词外置文件，定义：角色、可用字段、标签列表占位符 `{tag_list}`、日期占位符 `{today}`
- 三类查询动作（count/list/detail）的触发词和判断规则
- 六类条件映射规则：年龄表达（11种）、性别（6种说法归一化）、标签查询、姓名、地址/网格、复合条件
- human_phrase 生成规则、needs_clarification 判断规则（5种场景）、排序与分页规则
- 6个完整JSON输出示例，覆盖从简单统计到复杂的排序分页查询

### query_understand.py（4-1新增 ✅）
- `load_query_prompt(tag_list=None)` — 读取 prompt_query.txt，替换 `{today}` 和 `{tag_list}` 占位符
- `_validate_and_fix_intent(意图)` — 校验并修正 AI 返回的查询意图 dict，7大校验项：action/conditions/name/gender/age/grid_name/tags/keyword/sort/limit/human_phrase/clarification/original_query
- `_生成默认短语(意图)` — AI 未返回 human_phrase 时的兜底生成
- `understand_query(user_query)` — 主入口：输入校验（None/bytes/空）→ 获取标签列表 → 加载提示词 → 调用 AI（temperature=0.1，max_tokens=1000）→ JSON解析（失败自动重试1次 temperature=0.0）→ 意图结构校验 → 返回 dict

### query_execute.py（4-2新增 ✅）
- `_query_residents(conditions, limit=1000)` — 条件查询居民列表，自动处理多标签AND逻辑（用第一个标签查完整数据，其余标签取ID交集过滤）
- `_count_for_conditions(conditions)` — 条件统计人数，单标签用 count_residents，多标签用 _query_residents 取 len()
- `_sort_residents(居民列表, sort_by, sort_order)` — Python端排序（支持 age/name/created_at 双方向）
- `_format_resident_brief(r)` — 格式化单个居民简要信息（一行），格式："张三，男，68岁，住幸福小区3栋201"
- `_format_resident_detail(r, tags, extras)` — 格式化单个居民详细信息（多行档案），含标签（区分AI推测/已确认）和扩展字段
- `_check_ai_guess_tags(residents)` — 检查居民列表中是否有未确认的AI推测标签
- `_execute_count(conditions)` — 执行统计查询，消息格式"共找到 X 人"，>500人提示缩小范围
- `_execute_list(conditions, sort_by, sort_order, limit)` — 执行列表查询，含排序、AI推测标签提醒
- `_execute_detail(conditions, sort_by, sort_order, limit)` — 执行详情查询（上限20条），含完整档案格式化、AI推测标签在循环中检测避免重复DB查询
- `execute_query(intent)` — 主入口：输入校验 → needs_clarification 检查 → 按 action 分发 → 返回 {success, action, total, residents, message, ai_guess_warning, error}

---


## 最后更新：2026-06-10（阶段5 全部5个模块完成，PyQt6桌面界面全部就绪，含代码审查+修复）
