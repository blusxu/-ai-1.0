# 交接卡片：2-1 Word（.docx）读取 + 测试样例

## 1. 本模块目标（一句话）
写 read_word.py 读取 .docx 文件的段落和表格，支持分段切块，造1个脱敏假台账 Word 样例。

## 2. 依赖的前置模块
- 阶段0、阶段1（已全部完成）
- python-docx 库（已在 requirements.txt）

## 3. 产出文件
- docparser/read_word.py — Word 文档读取器（read_docx + chunk_document）
- docparser/_gen_word_sample.py — Word 样例生成脚本（临时，用完可删）
- data/samples/假台账.docx — 脱敏假社区台账文档

## 4. 新窗口开局必读文件（按顺序）
1. CLAUDE.md（规则）
2. DECISIONS.md（12项依据+关键决策）
3. PROGRESS.md（做到哪了）
4. ARCHITECTURE.md（表结构现状）
5. 本卡片
6. docparser/read_word.py（本模块代码）

## 5. 关键函数签名
- read_docx(file_path) → dict: 返回段落列表+表格列表+统计信息
- chunk_document(parsed_doc, chunk_size=20) → list: 切分成小段，每段含类型和文字

## 6. 当前进度
- [x] read_word.py 完成
- [x] 假台账.docx 样例生成
- [x] 功能测试通过
- [x] 已完成验收 ✅

## 7. 注意事项
- 所有错误提示用中文
- 表格转文字时第一行当表头
- chunk 时表格单独成段不放一起
- 文件损坏/不存在都返回 error 字典不闪退
