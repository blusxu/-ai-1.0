# 社区AI网格助手 —— 数据库设计文档

---

## 一、设计总述

### 1.1 为什么用 SQLite

| 对比项 | SQLite | MySQL/PostgreSQL |
|--------|--------|------------------|
| 安装 | 不需要（Python 自带） | 需要安装、配置、启动服务 |
| 文件形态 | 单文件 .db | 一堆系统文件 |
| 备份 | 复制 .db 文件就行 | 需要导出导入 |
| 适用场景 | 单机单人 | 多用户并发 |
| 部署难度 | 零 | 高 |

本项目是**桌面软件**，一个社区工作者在**自己电脑上**使用，不存在多人同时写数据库的情况。
SQLite **免安装、单文件、零运维**，是这类场景的最佳选择。

### 1.2 4 张表的设计思路

```
resident        ← 居民主表，固定字段（姓名、性别、身份证号、电话等）
resident_extra  ← 动态扩展字段表（键值对形式，字段可以随时加）
tag             ← 标签表（给居民打标签，同时区分标签来源）
tag_dict        ← 标签字典表（预置标签的定义和规则）
```

核心思路：

- **固定字段 + 动态扩展**：居民的基础信息用固定字段存储（resident 表），不固定的信息用键值对动态存储（resident_extra 表）。这样改需求时不用改表结构。
- **标签区分来源**：同一个标签可能是"从文档识别出来的"、"AI 推测的"或"人手工打的"，三种来源在 tag 表中用 `source_type` 字段区分。
- **标签字典**：tag_dict 是预置标签的"参考答案"，规定了有哪些标签、各自什么含义、什么条件触发。

### 1.3 命名约定

- 表名统一用**单数英文**：`resident`（不是 residents）、`tag`（不是 tags）
- 所有表都有 `id` 作为主键
- 时间统一用 TEXT 类型，存储 ISO 格式字符串，例如 `"2026-06-09 14:30:00"`

### 1.4 时间格式说明

选择 TEXT 存 ISO 字符串（而不是 INTEGER 存时间戳）的原因：

- **人眼可读**：打开数据库直接能看懂，不需要转换
- **SQLite 原生支持**：可以直接用 `datetime()`、`strftime()` 等函数查询
- **调试友好**：新手排查数据问题时一眼就能看出时间对不对

---

## 二、表 1：resident（居民主表）

### 2.1 完整字段定义

```sql
CREATE TABLE resident (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT    NOT NULL,                           -- 姓名
    gender          TEXT    DEFAULT '未知',                      -- 性别：男/女/未知
    birth_date      TEXT,                                       -- 出生日期 "2026-06-09"
    birth_estimated INTEGER DEFAULT 0,                           -- 年龄是否为估算值：0=精确 1=估算
    age             INTEGER,                                    -- 年龄，NULL表示未知
    id_card         TEXT,                                       -- 身份证号（18位，入库加密）
    phone           TEXT,                                       -- 手机号
    address         TEXT,                                       -- 现住址
    household       TEXT,                                       -- 户籍地
    grid_name       TEXT,                                       -- 所属网格
    source_file     TEXT,                                       -- 来源文件名
    source_row      INTEGER,                                    -- 来源文件中的行号
    note            TEXT,                                       -- 备注
    created_at      TEXT    NOT NULL,                            -- 创建时间
    updated_at      TEXT    NOT NULL,                            -- 最后修改时间
    is_deleted      INTEGER DEFAULT 0                            -- 软删除：0=正常 1=已删除
);
```

### 2.2 字段设计说明

#### name（姓名）— NOT NULL
姓名是最基本的信息，必须填写。如果导入时缺姓名，整条记录应该被拒绝或标记为异常。

#### gender（性别）— TEXT，不用数字
很多系统的性别用 0/1/2 表示，但这有两个问题：
- **记忆负担**：0 是男还是女？每次都要回想或查文档
- **出错风险**：写代码时容易搞反

用 `"男"` / `"女"` / `"未知"` 直接存文字，谁看都明白。

#### id_card（身份证号）— 入库加密，不设唯一约束
通常身份证号应该唯一，但本项目**故意不设唯一约束**，原因是：
- 实际工作中可能遇到**身份证号重复**的情况（历史遗留、录入错误）
- 如果设了唯一约束，导入时遇到重复就直接报错，数据导不进去
- 宁可在导入后**由人手动处理重复**，也比导不进去好

身份证号在入库时使用 HMAC-SHA256 + XOR 加密存储，查询时自动解密。
数据库中存的是密文，即使 .db 文件泄露也无法直接读取。

#### phone（手机号）
手机号可能为空（老人没有手机）、可能有多条（只取第一条）、可能格式不统一。这里存原始字符串，清洗和校验放在应用层。

#### household（户籍地）
社区居民的户籍所在地信息，用于区分人户一致、人在户不在等情况。

#### birth_date / age / birth_estimated（出生日期 / 年龄 / 是否估算）
这三个字段配合使用：

| 情况 | birth_date | age | birth_estimated |
|------|------------|-----|-----------------|
| 身份证提供了完整出生日期 | "1960-03-15" | 从生日算出 | 0 |
| 文档只写了"65岁"，没有生日 | NULL | 65 | 1 |
| 文档里写了"约60岁" | NULL | 60 | 1 |
| 完全没有年龄信息 | NULL | NULL | 0 |

`birth_estimated = 1` 的意思是"这个年龄是推算的，不一定准"。
这对后续的**高龄老人标签自动识别**很重要——估算的年龄可能触发也可能不触发标签，需要人工确认。

#### address / grid_name（现住址 / 所属网格）
`address` 存完整的居住地址，`grid_name` 存属于哪个网格/社区。
分离的好处：可以按 `grid_name` 快速筛选某个网格的居民，不需要解析 `address`。

#### source_file + source_row（来源文件名 + 行号）— 简化溯源
这是项目的**简化溯源方案**，而不是建复杂的导入日志表。

当居民数据有问题时（比如身份证号看起来不对、姓名和性别不匹配），可以：
1. 看 `source_file` 知道是从哪个 Word/Excel 导进来的
2. 看 `source_row` 定位到原始文件的第几行

这样排查问题非常方便，而且实现成本极低。

#### is_deleted（软删除）— 0=正常 1=已删除
**不物理删除数据**，而是打一个"已删除"标记。

原因：
- 误删可以恢复
- 保留历史记录供追溯
- 查询时加 `WHERE is_deleted = 0` 就能过滤掉已删除数据

默认显示时只查 `is_deleted = 0` 的记录，用户感觉不到差异。

#### created_at / updated_at（创建时间 / 修改时间）
每次插入或更新时记录时间戳。用 SQLite 的 `datetime('now','localtime')` 自动填充。

---

## 三、表 2：resident_extra（动态扩展字段表）

### 3.1 完整字段定义

```sql
CREATE TABLE resident_extra (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    resident_id   INTEGER NOT NULL,                     -- 关联 resident.id
    field_key     TEXT    NOT NULL,                      -- 字段名，如 "政治面貌"
    field_value   TEXT,                                  -- 字段值，如 "中共党员"
    category      TEXT,                                  -- 分类，如 "政治信息"/"健康信息"
    source_type   TEXT    DEFAULT 'document',            -- 来源类型：document / ai_guess
    created_at    TEXT    NOT NULL,                       -- 创建时间
    FOREIGN KEY (resident_id) REFERENCES resident(id)
);
```

### 3.2 为什么用键值表而不是 JSON 大列

这是项目的**设计铁律 E**。对比两种方案：

**方案 A：在 resident 表里加一个 JSON 大列**
```sql
-- 不推荐的写法
CREATE TABLE resident (
    ...
    extra_fields TEXT  -- 存 JSON: {"政治面貌":"党员","残疾等级":"二级","是否低保":"是"}
);
```

问题：
- 要用 `json_extract()` 查询，语法复杂，新手不友好
- 想查"所有政治面貌是党员的人"很别扭
- 想按分类筛选（比如只看"健康信息"类的字段）几乎做不到
- SQLite 的 JSON 函数性能不如普通查询

**方案 B：键值表（本项目采用）**
```sql
-- 推荐的写法
INSERT INTO resident_extra (resident_id, field_key, field_value, category)
VALUES (1, '政治面貌', '中共党员', '政治信息');
```

优势：
- 用普通 SELECT 就能查，不需要学 JSON 函数
- 可以按 `field_key` 精确查询："所有 `field_key='政治面貌' AND field_value='中共党员'` 的记录"
- 可以按 `category` 分组查看："这个人的健康信息有哪些字段"
- 字段随便加，不需要改表结构——存入 resident_extra 就行
- 每个扩展字段独立一行，修改和删除都很直观

**一句话总结：键值表对新手最友好，查询最灵活，是最适合本项目的方式。**

### 3.3 字段设计说明

#### field_key / field_value（字段名 / 字段值）
标准的键值对结构。`field_key` 存字段名称（如"政治面貌"），`field_value` 存对应的值（如"群众"）。

#### source_type（来源类型）
标记扩展字段的来源：
- `document` — 从导入文档中解析出来的字段
- `ai_guess` — AI 从文档中推测出的字段

注意：扩展字段的来源只有这两种，不包含 `manual`。
因为手动录入的信息直接存 resident 表的固定列即可，不需要走动态扩展机制。

#### category（分类）
对扩展字段进行分组，例如：
- `"政治信息"`：政治面貌、是否党员
- `"健康信息"`：残疾等级、慢性病、是否失能
- `"经济信息"`：是否低保、收入情况
- `"家庭信息"`：家庭成员、居住情况

分类的好处：在界面上可以分组显示，数据分析和筛选也更方便。

---

## 四、表 3：tag（标签表）

### 4.1 完整字段定义

```sql
CREATE TABLE tag (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    resident_id  INTEGER NOT NULL,                     -- 关联 resident.id
    tag_name     TEXT    NOT NULL,                      -- 标签名，如 "独居老人"
    source_type  TEXT    NOT NULL DEFAULT 'manual',      -- 来源类型：document / ai_guess / manual
    confidence   REAL    DEFAULT 1.0,                    -- 置信度：0.0~1.0，手动=1.0
    evidence     TEXT,                                   -- 判定依据原文
    confirmed    INTEGER DEFAULT 0,                       -- 是否确认：0=未确认 1=已确认
    created_at   TEXT    NOT NULL,                       -- 创建时间
    FOREIGN KEY (resident_id) REFERENCES resident(id)
);
```

### 4.2 核心设计：source_type 三态

这是**全项目统一的来源区分写法**。任何标签都必定属于以下三种来源之一：

| source_type | 含义 | 典型场景 | confidence（置信度） |
|-------------|------|----------|---------------------|
| `document` | 从导入文档中识别 | Word 里写了"低保户" | 0.8 ~ 0.95 |
| `ai_guess` | AI 推测的 | 综合数据判断可能是独居老人 | 0.5 ~ 0.9 |
| `manual` | 人手工打的标签 | 社区工作者确认的 | 1.0 |

**三个字段联手区分来源：**

```
source_type   → 来源大类（document / ai_guess / manual）
confidence    → 可信度（0.0 到 1.0），手动标签默认 1.0
evidence      → 判定依据原文（从文档摘录的句子或 AI 推理理由）
```

`confirmed` 字段额外标记标签是否经过人工确认：
- `0` = 未确认（AI 或文档自动打的标签，待人工审核）
- `1` = 已确认（人工看过并认可）

示例数据：

```
id=1, resident_id=5, tag_name="低保户", source_type="document",
    confidence=0.9, evidence="低保名单_2026.xlsx第3行", confirmed=0

id=2, resident_id=5, tag_name="独居老人", source_type="ai_guess",
    confidence=0.7, evidence="年龄68岁，居住状态为独居", confirmed=0

id=3, resident_id=5, tag_name="重点关注", source_type="manual",
    confidence=1.0, evidence="网格员张三标注", confirmed=1
```

这样设计的好处：**一眼就能看出标签是怎么来的、有多可靠、谁打的**。

### 4.3 标签重复处理

同一个居民、同一个标签，如果已经存在且 `source_type='manual'`，则：
- 新的 `document` 或 `ai_guess` 来源的标签**不覆盖**手动标签
- 手动确认过的标签优先级最高

这个逻辑在应用层实现，数据库层不强制约束。

### 4.4 字段设计说明

#### evidence（判定依据）
记录标签的判定依据原文，例如：
- 文档来源：摘录文档中的关键句子
- AI 推测：记录 AI 的推理理由
- 手动标签：记录操作人的备注

这个字段让后续审核时能快速回溯"为什么打这个标签"。

#### confirmed（确认状态）
- `0` = 未确认：标签由文档解析或 AI 自动生成，尚未经人工审核
- `1` = 已确认：人工看过并认可该标签

`confirm_tag()` 函数具有幂等性保护：重复确认已确认的标签不会产生副作用（通过 `WHERE confirmed = 0` 实现）。

#### confidence（置信度）
浮点数 0.0 ~ 1.0：
- 手动标签固定 1.0（人确认过的，默认可信）
- AI 推测标签根据模型输出设置
- 文档识别标签根据匹配准确性设置

confidence 值可以用于过滤："只看高置信度的标签"。

---

## 五、表 4：tag_dict（标签字典表）

### 5.1 完整字段定义

```sql
CREATE TABLE tag_dict (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    tag_name     TEXT    NOT NULL UNIQUE,                -- 标签名，如 "独居老人"
    description  TEXT,                                   -- 标签说明
    is_sensitive INTEGER DEFAULT 0,                       -- 是否敏感标签：0=普通 1=敏感
    is_builtin   INTEGER DEFAULT 0,                       -- 是否为系统预置：0=自定义 1=预置
    created_at   TEXT    NOT NULL                         -- 创建时间
);
```

### 5.2 设计说明

tag_dict 是**标签的参考答案表**，作用：
- 规定了系统认识哪些标签
- 提供标签的标准描述
- 标记敏感标签（需要权限控制才能查看）
- 区分预置标签和用户自定义标签

**它不是强制约束**：居民可以有字典之外的标签（用户自定义标签），但字典里的标签有统一的标准含义。

### 5.3 字段设计说明

#### tag_name（标签名）
标签的中文显示名（如 `独居老人`），同时也是唯一标识。`tag` 表通过 `tag_name` 与字典关联。

#### description（标签说明）
对标签含义的口语化解释。这段文字既给人看，也给 AI 看——AI 可以读取描述来理解如何判定该标签。

#### is_sensitive（是否敏感标签）
- `0` = 普通标签，所有人都能看
- `1` = 敏感标签，需要权限才能查看（如"低保户"、"上访户"）

敏感标签在界面上应该做脱敏处理或权限校验。敏感标签的 AI 推测有红线限制（见 DECISIONS.md）。

#### is_builtin（是否预置标签）
- `1` = 系统预置标签（建库时灌入，不可通过界面删除）
- `0` = 用户自定义标签（通过 `add_custom_tag()` 创建）

---

## 六、预置标签字典

系统初始化时预置以下 7 个标签（通过 `seed_tag_dict()` 函数灌入，使用 `INSERT OR IGNORE` 防重复）：

| 序号 | tag_name | is_sensitive | is_builtin | 说明 |
|------|----------|-------------|------------|------|
| 1 | 独居老人 | 0（普通） | 1（预置） | 60岁以上且单独居住的老年人 |
| 2 | 党员 | 0（普通） | 1（预置） | 中国共产党党员 |
| 3 | 低保户 | 1（敏感） | 1（预置） | 享受最低生活保障的家庭或个人 |
| 4 | 上访户 | 1（敏感） | 1（预置） | 有过上访经历的居民 |
| 5 | 六失一偏 | 1（敏感） | 1（预置） | 失学失业失管失能失亲失养或行为偏执人员 |
| 6 | 残疾 | 1（敏感） | 1（预置） | 身体残疾人员 |
| 7 | 高龄老人 | 0（普通） | 1（预置） | 年龄达到或超过80岁的老年人 |

### 敏感标签（共4个）

根据 DECISIONS.md 的规定，以下 4 个标签为敏感标签（`is_sensitive=1`）：
**低保户、上访户、六失一偏、残疾**

敏感标签的红线规则：**只认文档明写（source_type='document'），绝不让 AI 凭语义猜测**。宁可漏标，不可错标。

---

## 七、表关系说明

```
┌──────────────┐       ┌──────────────────┐
│   resident   │       │  resident_extra  │
│              │1────* │                  │
│  居民主表     │       │  动态扩展字段      │
│  (固定字段)   │       │  (键值对, 随便加)  │
└──────┬───────┘       └──────────────────┘
       │
       │ 1
       │
       ├──── * ────┐
       │           │
       ▼           ▼
┌──────────────┐   ┌──────────────────┐
│     tag      │   │    tag_dict      │
│              │   │                  │
│  居民标签      │   │  标签字典         │
│  (分来源)     │   │  (参考答案, 独立)   │
└──────────────┘   └──────────────────┘
       │
       │ tag_code 可选关联
       │
       └── ── ── ── ── ── ┘  (非强制外键)
```

- **一个 resident 可以有多个 tag**：一个人可以同时有"独居老人"、"党员"等多个标签
- **一个 resident 可以有多个 resident_extra**：一个人的扩展信息可以有多条
- **tag_dict 是独立表**：它只管"有哪些标签可用"，不直接绑定到具体居民
- **tag 通过 tag_name 可选关联 tag_dict**：不是强制外键，因为用户可以自定义字典之外的标签
- **所有关联全靠 resident_id**：resident_extra.resident_id 和 tag.resident_id 指向 resident.id

### 软删除策略

| 表 | 删除方式 | 原因 |
|----|---------|------|
| `resident` | **软删除**（is_deleted=1） | 居民数据是核心资产，误删需可恢复 |
| `resident_extra` | **物理删除**（真删） | 扩展字段是辅助信息，变更频繁，物理删除更简洁 |
| `tag` | **物理删除**（真删） | 标签是临时标记，打错就删掉重打，不需要保留历史 |
| `tag_dict` | **不删**（保留） | 标签字典作为参考答案永久保留 |

这个决策与 ARCHITECTURE.md 一致。只对核心居民数据启用软删除保护。

---

## 八、为 AI 预留的接口

本设计为后续接入 AI（大语言模型）预留了以下接口点：

### 8.1 category 归类
`resident_extra.category` 字段可用于 AI 归类。
AI 分析居民数据后，可以将扩展字段自动归入对应的 category，便于结构化展示和查询。

### 8.2 标签来源区分
`tag.source_type` 的三态（document / ai_guess / manual）专门为 AI 场景设计：
- AI 打标签时，`source_type` 设为 `ai_guess`，`confirmed` 设为 0
- 同时填入 `confidence`（AI 的置信度分数）和 `evidence`（AI 的推理理由）
- 人在界面上审核后，调用 `confirm_tag()` 将 `confirmed` 设为 1

这样形成了一个 **AI 猜 → 人审核 → 确认入库** 的工作流。

### 8.3 标签字典可读描述
`tag_dict.description` 字段存的是自然语言描述（如"60岁以上且单独居住的老年人"）。
AI 可以读取这些描述作为判断依据，结合居民数据自动判断是否应该打标签。

### 8.4 动态字段不改表结构
`resident_extra` 键值表让 AI 可以自由添加新字段，完全不需要改数据库表结构。
例如：AI 从一段文档中提取出"是否退役军人"这个信息，直接 INSERT 到 resident_extra 即可，
不需要 ALTER TABLE。这对频繁迭代的 AI 功能特别友好。

### 8.5 软删除 + confirmed 确认机制
- `resident.is_deleted`：软删除保护居民核心数据，AI 查询时自动过滤已删除记录
- `tag.confirmed`：AI 打的标签需要人工确认，形成审核闭环
- 所有表都有 `created_at` 时间戳，可用于判断数据的新旧程度

### 8.6 简化溯源
`source_file` + `source_row` 字段让 AI 出问题时可以快速定位原始数据。
排查流程：AI 判断错误 → 看 source_file 和 source_row → 打开原始文件核对 → 修正。

---

## 附录：建库脚本示例

完整的建库 + 预置数据脚本，参见 `D:\社区智能体\db\database.py`（`init_db()` 函数）。

核心建表顺序（按外键依赖）：
1. `resident` — 最先创建，被其他表引用
2. `resident_extra` — 外键引用 resident
3. `tag_dict` — 独立表，先于 tag 创建
4. `tag` — 外键引用 resident，通过 tag_name 可选关联 tag_dict
