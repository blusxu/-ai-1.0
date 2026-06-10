# 交接卡片：模块 0-1 项目目录与依赖清单

## 1. 本模块目标（一句话）
> 搭好项目骨架：建目录结构、写 `requirements.txt`、写 `README.md`。

## 2. 依赖的前置模块
- 无（项目第一个模块）

## 3. 会读/会改的文件
- 新建：目录树（`/ai` `/db` `/docparser` `/ui` `/data` `/docs/cards`）
- 新建：`requirements.txt`、`README.md`、`config_example.json`

## 4. 新窗口开局必读文件（按顺序）
1. CLAUDE.md（规则）
2. DECISIONS.md（12项依据+关键决策）
3. PROGRESS.md（做到哪了）
4. ARCHITECTURE.md（表结构现状）
5. 本卡片

## 5. 当前进度
- [x] 已完成验收
- 备注：目录结构已建好，`pip install -r requirements.txt` 能装上无报错。`config_example.json` 已放空 Key 模板。

## 6. 验收标准清单（全打勾才算完成）
- [x] 目录建好（`/ai` `/db` `/docparser` `/ui` `/data` `/docs/cards`）
- [x] `requirements.txt` 内容正确（PyQt6、openpyxl、python-docx、openai SDK）
- [x] `pip install -r requirements.txt` 能装上无报错
- [x] `README.md` 写清技术栈、怎么跑起来、项目目录、数据隐私说明
- [x] `config_example.json` 放 Key 位置，不填真 Key

---
## 开场指令（复制这一整段发给新窗口）
你将接续开发"社区AI网格助手"项目。请严格按步骤做，不要自由发挥：
1. 按顺序读这些文件，读完各用一句话告诉我讲了什么：
   CLAUDE.md → DECISIONS.md → PROGRESS.md → ARCHITECTURE.md →
   docs/cards/card_本模块.md → db/api_cheatsheet.md
2. 读完用三句话复述：①项目在干嘛 ②本模块目标 ③上一模块做完了什么、本模块在它基础上做什么
3. 等我回"确认无误"再动手写代码。在我确认前不要改任何文件。
4. 全程遵守 CLAUDE.md 的开发原则（最小修改、先解释再改、不乱装依赖）。
