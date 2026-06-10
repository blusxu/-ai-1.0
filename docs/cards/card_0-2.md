# 交接卡片：模块 0-2 空窗口能跑 + 配置读取（API Key 存储）

## 1. 本模块目标（一句话）
> 写 `main.py` 弹出空 PyQt6 窗口（标题"社区AI网格助手"）；写 `config.py` 读取用户填的 API Key。

## 2. 依赖的前置模块
- 模块 0-1（项目目录与依赖清单）必须已验收。依赖没完成就先停。

## 3. 会读/会改的文件
- 会读：`requirements.txt`、`config_example.json`
- 会改/新建：`main.py`、`config.py`、`.gitignore`

## 4. 新窗口开局必读文件（按顺序）
1. CLAUDE.md（规则）
2. DECISIONS.md（12项依据+关键决策）
3. PROGRESS.md（做到哪了）
4. ARCHITECTURE.md（表结构现状）
5. 本卡片

## 5. 当前进度
- [x] 已完成验收
- 备注：`main.py` 能弹出窗口显示 API Key 配置状态；`config.py` 支持四个公开函数（get_api_key、get_base_url、get_model、get_api_config），有空值和默认值校验，中文友好报错；`.gitignore` 已覆盖 config.json、Python 缓存、虚拟环境、数据库、IDE 配置等。

## 6. 验收标准清单（全打勾才算完成）
- [x] 双击 `python main.py` 能弹出窗口，标题为"社区AI网格助手"
- [x] 窗口中间显示 API Key 配置状态（绿色=已就绪 / 橙色=尚未配置）
- [x] 改 `config.json` 里的 Key 后程序能读到
- [x] 配置文件不存在时给出中文提示（包含解决步骤）
- [x] Key 为空或未修改默认值时给出中文提示
- [x] `.gitignore` 正确忽略 `config.json`、`__pycache__/`、`*.db` 等

---
## 开场指令（复制这一整段发给新窗口）
你将接续开发"社区AI网格助手"项目。请严格按步骤做，不要自由发挥：
1. 按顺序读这些文件，读完各用一句话告诉我讲了什么：
   CLAUDE.md → DECISIONS.md → PROGRESS.md → ARCHITECTURE.md →
   docs/cards/card_本模块.md → db/api_cheatsheet.md
2. 读完用三句话复述：①项目在干嘛 ②本模块目标 ③上一模块做完了什么、本模块在它基础上做什么
3. 等我回"确认无误"再动手写代码。在我确认前不要改任何文件。
4. 全程遵守 CLAUDE.md 的开发原则（最小修改、先解释再改、不乱装依赖）。
