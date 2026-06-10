# 交接卡片：2-2 Excel（.xlsx）读取 + 测试样例

## 1. 本模块目标（一句话）
写 read_excel.py 读取 .xlsx 文件的表头和数据行，造1个脱敏假居民表 Excel 样例。

## 2. 依赖的前置模块
- 阶段0、阶段1（已全部完成）
- 模块2-1（Word读取，已完成）
- openpyxl 库（已在 requirements.txt）

## 3. 产出文件
- docparser/read_excel.py — Excel 读取器（read_excel + get_sheet_names）
- docparser/_gen_excel_sample.py — Excel 样例生成脚本（临时，用完可删）
- data/samples/假居民表.xlsx — 脱敏假居民信息表（2个工作表）

## 4. 新窗口开局必读文件（按顺序）
1. CLAUDE.md（规则）
2. DECISIONS.md（12项依据+关键决策）
3. PROGRESS.md（做到哪了）
4. ARCHITECTURE.md（表结构现状）
5. 本卡片
6. docparser/read_excel.py（本模块代码）

## 5. 关键函数签名
- read_excel(file_path, sheet_name=None) → dict: 返回所有工作表的表头+数据行+统计
- get_sheet_names(file_path) → list: 快速列出工作表名，不读数据

## 6. 当前进度
- [x] read_excel.py 完成
- [x] 假居民表.xlsx 样例生成
- [x] 功能测试通过
- [x] 已完成验收 ✅

## 7. 注意事项
- 只支持 .xlsx，.xls 给出友好提示让用户另存
- openpyxl 只能读 .xlsx（铁律A）
- 跳过完全为空的行
- 所有错误提示用中文
- 损坏/不存在文件返回 error 字典不闪退
