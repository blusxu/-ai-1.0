# 交接卡片：3-1 DeepSeek 连接打通

## 1. 本模块目标（一句话）
> 用 openai SDK 连接 DeepSeek API，封装"发消息→拿回复"函数，做好 Key 读取、超时、中文报错。所有外发数据都从这里走（隐私出口收口）。

## 2. 依赖的前置模块
- 阶段0、阶段1、阶段2（全部已完成验收 ✅）
- config.py（配置读取，`get_api_config()` 读 Key/base_url/model，`get_model()` 读模型名）
- openai 库（已在 requirements.txt，兼容 DeepSeek API 格式）

## 3. 会读/会改的文件
- 会读：`config.py`（读取 API 配置）、`DECISIONS.md`（铁律 C/D — DeepSeek API + 隐私规则）
- 会改/新建：`ai/deepseek_client.py`（本模块唯一产出文件）
- 后续模块会读：`ai/deepseek_client.py`（3-2a 抽取模块将直接调用 `chat()`）

## 4. 新窗口开局必读文件（按顺序）
1. CLAUDE.md（规则）
2. DECISIONS.md（12项铁律+关键决策）
3. PROGRESS.md（做到哪了）
4. ARCHITECTURE.md（表结构现状）
5. 本卡片
6. ai/deepseek_client.py（本模块代码）

## 5. 当前进度
- [x] 待开始  [x] 进行中  [x] 已完成验收
- 备注：本模块是后续所有 AI 功能的基础。3-2a 抽取模块将直接调用 `chat()`。所有外发请求必须经过本模块，不允许其他文件直接调 openai SDK。

## 6. 验收标准清单（全打勾才算完成）
- [x] 填好 Key 能收到真实回复（chat() 和 chat_with_retry() 均可正常调用）
- [x] Key 错/断网弹看得懂的中文错误不闪退（AuthenticationError → "API Key 错误"，APIConnectionError → "无法连接到 DeepSeek 服务器"）
- [x] 超时有中文提示（APITimeoutError → "请求超时，服务器响应太慢，请稍后重试"）
- [x] 重试机制正确：网络错重试（递增等待 2s→4s），Key 错不重试（直接返回错误）
- [x] 所有外发数据走本模块（隐私出口收口，全局唯一 AI 出口）

## 7. 关键函数签名

### chat()
```python
def chat(prompt, system_prompt=None, temperature=0.3, max_tokens=2000, timeout=30) -> str
```
- 发送一条消息给 DeepSeek，返回 AI 文字回复
- 成功返回纯文本字符串，失败返回以 "❌" 开头的错误信息
- 自动懒加载客户端（`_get_client()` 全局只初始化一次）

### chat_with_retry()
```python
def chat_with_retry(prompt, system_prompt=None, temperature=0.3, max_tokens=2000, timeout=30, max_retries=2) -> str
```
- 在 chat() 基础上封装自动重试
- 只对网络类错误（连接失败、超时）重试，Key 错误不重试
- 递增等待：第1次等2秒，第2次等4秒

### 测试连接()
```python
def 测试连接() -> str
```
- 发送简短测试消息，用于启动自检或设置页"测试连接"按钮

## 8. 注意事项
- 客户端采用懒加载+全局缓存：`_get_client()` 第一次调用时初始化，后续直接复用，避免重复创建连接
- 初始化失败也会缓存错误信息，避免反复尝试
- 所有异常都被捕获并转成中文大白话，不会让程序闪退
- 铁律 D：居民的姓名住址绝不发给云端 AI（由上层调用方负责脱敏，本模块只负责通道）
- 铁律 J：注意 token 消耗，默认 max_tokens=2000
