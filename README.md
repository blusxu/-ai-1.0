# 社区AI网格助手

一款装在社区工作者自己电脑上的桌面软件。用**和 AI 聊天**的方式，把 Word / Excel 居民资料导进软件、自动识别归类、存到本地数据库；以后想查谁、筛哪类人（独居老人、党员、低保户等），直接打字问 AI 就行。

**核心流程：导入文档 → AI 识别 → 人工确认 → 入库 → 只读问答。**

---

## 技术栈

| 技术 | 用途 |
|------|------|
| Python 3.10+ | 开发语言 |
| PyQt6 | 桌面 GUI 界面框架 |
| SQLite | 本地数据库（免安装，单文件） |
| DeepSeek API | AI 大脑（理解文档、回答查询） |
| openpyxl | 读取 Excel 表格（.xlsx） |
| python-docx | 读取 Word 文档（.docx） |
| openai SDK | 调用 DeepSeek API（兼容 OpenAI 格式） |

---

## 怎么跑起来

### 第一步：确认 Python 已安装

打开命令行（Win+R，输入 `cmd`，回车），输入：

```bash
python --version
```

如果显示 `Python 3.10.x` 或更高版本，说明已安装。
如果显示"不是内部命令"，请去 [python.org](https://www.python.org/downloads/) 下载安装，**安装时记得勾选 "Add Python to PATH"**。

### 第二步：安装依赖

```cmd
cd /d D:\社区智能体
pip install -r requirements.txt
```

> 如果使用 PowerShell，请用 `cd D:\社区智能体`（不需要 `/d`）。

看到 `Successfully installed ...` 就说明装好了（只需执行一次）。

### 第三步：配置 API Key

1. 复制配置文件模板：
   ```cmd
   copy config_example.json config.json
   ```

2. 用记事本打开 `config.json`，把 `deepseek_api_key` 改成你自己的 Key。

   > 获取 Key：访问 [platform.deepseek.com](https://platform.deepseek.com/) 注册，在"API Keys"页面创建。

3. 保存文件。

> **重要**：`config.json` 包含你的私密 Key，已被 `.gitignore` 忽略，不会上传到 Git。请不要把此文件发给别人。

### 第四步：启动程序

```bash
python main.py
```

弹出一个窗口，标题是 **"社区AI网格助手"**，说明跑起来了。
窗口中间会显示 API Key 的配置状态 —— 绿色表示已就绪，橙色表示还需要配置。

---

## 项目目录

```
社区智能体/
├── main.py              # 程序入口
├── config.py            # 读取 config.json 配置
├── config_example.json  # 配置模板（不含真实 Key，可上传 Git）
├── config.json          # 真实配置（含 Key，已加入 .gitignore）
├── requirements.txt     # Python 依赖清单
├── README.md            # 本文件
├── .gitignore           # Git 忽略规则
│
├── ai/                  # AI 相关代码（调用 DeepSeek）
├── db/                  # 数据库相关代码
├── docparser/           # 文档解析（读取 Word / Excel）
├── ui/                  # 界面代码（窗口、面板、控件）
├── data/                # 数据文件（数据库、导出文件等）
└── docs/                # 项目文档
    └── cards/           # 开发交接卡片
```

---

## 数据隐私说明

**平时所有数据都待在本地 SQLite 文件里，绝不主动上传。**

只有以下两种情况会临时把一小段内容发给 DeepSeek：

1. **导入文档让 AI 识别时** — 只发当前正在处理的那一小段文字
2. **对话查询时** — 只发你输入的那句话 + 字段名清单

以下情况**数据不出本机**：平时浏览、查询、筛选、统计、整个数据库、全部居民名单。

---

## 常见问题

### Q：窗口弹不出来？
- 确认已安装 PyQt6：`pip show PyQt6`
- 确认 Python 版本 >= 3.10

### Q：提示"找不到配置文件"？
- 确认已执行 `copy config_example.json config.json`
- 确认 config.json 在项目根目录（和 main.py 同一层）

### Q：状态标签显示橙色"尚未配置"？
- 用记事本打开 config.json，确认 Key 已经改了
- Key 应该以 `sk-` 开头

### Q：需要联网吗？
- 基础窗口不需要联网也能打开
- 使用 AI 功能时（对话、文档分析）才需要联网调用 DeepSeek API

---

## 开发状态

当前阶段：**Phase 0 — 环境与项目骨架**（已完成）

- [x] 模块 0-1：项目目录与依赖清单
- [x] 模块 0-2：空窗口能跑 + 配置读取

下一步：Phase 1 — 数据库设计

---

## 注意事项

- 本项目为 Windows 环境开发，使用 PyQt6 作为 GUI 框架。
- API Key 存在本地 config.json 中，明文保存，请注意本地电脑安全。
- 请勿将 config.json 上传到 Git 仓库（已在 .gitignore 中忽略）。
- 软件目前是开发阶段，界面比较朴素，功能优先于美观。

---

## 许可证

内部项目，仅供团队使用。
