# 交接卡片：3-2a 主路径抽取

## 1. 本模块目标（一句话）
> 写抽取系统提示词（外置文件）+ 组装调用逻辑；把一小段文档文本发给 DeepSeek，拿回结构化 JSON 并解析。先调通最常见情况：姓名/性别/电话/住址正确归类。

## 2. 依赖的前置模块
- 阶段0、阶段1（已全部完成）
- 模块2-1（Word读取，已完成）、模块2-2（Excel读取，已完成）
- 模块3-1（DeepSeek 连接打通）—— 需先完成，本项目用 `ai/deepseek_client.py` 的 `chat()` 函数发请求
- `db/api_cheatsheet.md` —— 了解数据库有哪些固定字段，哪些走扩展表

## 3. 会读/会改的文件
- 会读：
  - `ai/deepseek_client.py` —— 调用 `chat(prompt, system_prompt, ...)` 发请求
  - `db/api_cheatsheet.md` —— 确认固定字段和扩展字段边界
  - `DECISIONS.md` —— 铁律 D（隐私）、铁律 E（固定+动态字段）、红线原则
  - `ARCHITECTURE.md` —— 表结构：resident 固定字段、resident_extra 键值对
- 会改/新建：
  - `ai/prompt_extract.txt` —— **新建**，提示词正文（外置，方便调优）
  - `ai/extract.py` —— **新建**，组装请求 + 调 chat() + 解析返回 JSON

## 4. 新窗口开局必读文件（按顺序）
1. CLAUDE.md（规则）
2. DECISIONS.md（12项铁律+关键决策）
3. PROGRESS.md（做到哪了）
4. ARCHITECTURE.md（表结构现状）
5. 本卡片
6. db/api_cheatsheet.md（数据库函数小抄）
7. ai/deepseek_client.py（查看 `chat()` 函数签名）

## 5. 关键上下文（开发前必须了解）

### 5.1 项目归类目录（9大类）
基本身份 / 联系居住 / 家庭关系 / 政治面貌 / 救助帮扶 / 健康医疗 / 重点关注 / 就业教育 / 自定义/其他

### 5.2 居民主表固定字段（`resident` 表）
`name`, `gender`, `birth_date`, `age`, `id_card`, `phone`, `address`, `household`, `grid_name`

这些字段 AI 抽取后**直接入主表**，不走扩展表。

### 5.3 动态字段（走 `resident_extra` 表）
文档里出现的、但不在上述固定字段列表里的信息（如"是否低保""残疾等级""工作单位"等），存入 `resident_extra` 键值对，**不改表结构**（铁律 E）。

### 5.4 传给 AI 的上下文
- 今天的日期（用于年龄反推出生年份，如"今年35岁" → 推算 birth_date + 标 `birth_estimated=1`）
- 9大归类目录名列表
- 固定字段名列表
- 明确指令：文档没写的字段留空，不编造

### 5.5 同义字段归并（提示词里要写清楚）
- "手机""手机号""联系电话""电话" → `phone`
- "现住址""住址""地址""居住地址" → `address`
- "姓名""名字""户主""姓名（户主）" → `name`
- 等等

### 5.6 红线
- 文档没写的字段**必须留空**（null 或空字符串），AI 不许编造
- 敏感标签（低保户/上访户/六失一偏/残疾）**AI 不在此模块推断**，留给模块3-3
- AI 只输出 JSON，不输出解释文字
- 居民的姓名住址只在"一小段文本"的粒度发给云端（铁律 D），本模块只处理切好的文本块

## 6. 关键函数签名（预期）
```python
# ai/extract.py

def extract_residents(chunk_text: str, source_file: str = "") -> list[dict]:
    """
    把一段文档文本发给 DeepSeek，抽取居民信息。

    参数：
        chunk_text  — 切好的文本块（字符串，不是整个文档）
        source_file — 来源文件名（用于溯源标记，可选）

    返回值：
        成功 → list[dict]，每个 dict 对应一位居民，包含：
                - 固定字段（name/gender/birth_date/age/phone/address/...）
                - birth_estimated（0 或 1）
                - extras（list[dict]，动态字段，每项含 field_key/field_value/category）
        失败 → 返回空列表，打印中文错误信息，不闪退
    """

def load_prompt() -> str:
    """
    从 ai/prompt_extract.txt 读取提示词正文。
    返回值：提示词字符串（不含文件路径硬编码）
    """
```

## 7. 当前进度
- [ ] 待开始  [ ] 进行中  [x] 已完成验收
- 备注：2026-06-09 完成。prompt_extract.txt（94行）+ extract.py（299行），审查通过，已修复2个审查发现的问题

## 8. 验收标准清单
- [x] 一段普通居民文本能返回结构正确、可解析的JSON
- [x] 没写的字段留空不编造（提示词核心红线#1）
- [x] 年份自动标 birth_estimated=1（提示词覆盖3种场景）
- [x] 同义字段正确归并（提示词7组映射）
- [x] 提示词正文外置为单独文件 ai/prompt_extract.txt
- [x] 错误不闪退（所有错误路径返回[]+中文提示）
- [x] 多居民在同一文本块中能分别抽出（提示词核心红线#3）

## 9. 注意事项
- 本模块只做"文本→结构化JSON"，**不写数据库**。入库留给模块3-4a/3-4b
- 提示词用 `temperature=0.1`（极低随机性，保证输出稳定）
- 发给 AI 的 prompt 中附上今天的日期（`datetime.date.today()`）
- JSON 解析失败时，打印原始返回内容的前200字符方便调试
- 所有错误提示用中文
- 提示词里不要硬编码任何居民真实信息
