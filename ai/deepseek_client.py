# ai/deepseek_client.py — DeepSeek AI 对话客户端
# 这是整个程序与外网AI交互的唯一出口（隐私收口）
# 所有发往云端的请求都必须经过本模块
#
# 用法：
#     from ai.deepseek_client import chat, chat_with_retry
#     回复 = chat("你好")
#     if 回复.startswith("❌"):
#         print("出错了：", 回复)
#     else:
#         print("AI回复：", 回复)

import sys
import os

# 确保项目根目录在 sys.path 中（支持直接运行本文件测试）
_项目根 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _项目根 not in sys.path:
    sys.path.insert(0, _项目根)

from openai import (
    OpenAI,
    AuthenticationError,
    APIConnectionError,
    APITimeoutError,
    APIError,
)

import time
import config


# ===========================================
# 模块级变量：全局只初始化一次（懒加载）
# 注意：未加锁，多线程场景下需外加 threading.Lock 保护
# ===========================================

_client = None          # 缓存 OpenAI 客户端实例
_model = None           # 缓存模型名称（避免重复读取 config.json）
_init_error = None      # 初始化失败时存错误信息


def _get_client():
    """
    获取 OpenAI 客户端实例（懒加载，全局只初始化一次）。
    第一次调用时会尝试连接 DeepSeek，后续调用直接返回缓存。

    返回值：
        成功 → (client, model_name, None)
        失败 → (None, None, error_string)
    """
    global _client, _model, _init_error

    # 已经初始化成功 → 直接返回
    if _client is not None:
        return _client, _model, None

    # 之前初始化失败过 → 返回缓存的错误
    if _init_error is not None:
        return None, None, _init_error

    # 尝试初始化
    try:
        cfg = config.get_api_config()
        _client = OpenAI(
            api_key=cfg["api_key"],
            base_url=cfg["base_url"],
        )
        _model = cfg["model"]
        return _client, _model, None

    except (FileNotFoundError, ValueError):
        # config 模块给出的错误可能包含完整文件路径（含用户名），不透传原文
        _init_error = "❌ 配置文件读取失败，请检查程序目录下是否有 config.json 且格式正确"
        return None, None, _init_error

    except Exception:
        # 兜底捕获，不暴露任何原始异常信息（防止意外泄露 Key、路径等）
        _init_error = "❌ 初始化 AI 客户端失败，请稍后重试或联系开发者"
        return None, None, _init_error


def reset_client():
    """
    清除缓存的客户端和错误状态。
    调用后，下次 _get_client() 会重新读取 config.json 并初始化。
    可用于用户在设置页面修改配置后无需重启程序。
    """
    global _client, _model, _init_error
    _client = None
    _model = None
    _init_error = None


# ===========================================
# chat() — 基础对话
# ===========================================

def chat(prompt, system_prompt=None, temperature=0.3, max_tokens=2000, timeout=30):
    """
    发送一条消息给 DeepSeek，返回 AI 的文字回复。

    参数：
        prompt        — 用户消息（必填，字符串）
        system_prompt — 系统提示词（可选，字符串）
        temperature   — 随机程度，0=稳定 1=创意，默认 0.3
        max_tokens    — 最大回复长度，默认 2000
        timeout       — 等待超时秒数，默认 30

    返回值：
        成功 → AI 回复的纯文本字符串
        失败 → 以 "❌" 开头的错误信息字符串（都是中文大白话）
    """
    # ---- 第零步：校验输入 ----
    if not prompt or not prompt.strip():
        return "❌ 消息内容不能为空，请输入你要问的问题"

    # ---- 第一步：获取客户端 ----
    client, model_name, err = _get_client()
    if err is not None:
        return err

    # ---- 第二步：构造消息列表 ----
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})

    # ---- 第三步：调用 API ----
    try:
        response = client.chat.completions.create(
            model=model_name,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
        )

        # 提取回复内容，并防止 None 导致调用方崩溃
        content = response.choices[0].message.content
        if content is None:
            return "❌ AI 返回了空内容，可能是请求被安全审查拦截了，请修改提问内容后重试"
        return content

    # ---- 第四步：把英文异常翻译成中文大白话 ----
    # 重要：APITimeoutError 是 APIConnectionError 的子类，必须放在前面捕获！

    except AuthenticationError:
        return "❌ API Key 错误，请检查 config.json 中的 deepseek_api_key 是否正确"

    except APITimeoutError:
        return "❌ [网络错误] 请求超时，服务器响应太慢，请稍后重试"

    except APIConnectionError:
        return "❌ [网络错误] 无法连接到 DeepSeek 服务器，请检查网络连接是否正常"

    except APIError as e:
        # 常见 API 错误翻译成大白话，让社区工作者能看懂
        error_str = str(e).lower()
        if "insufficient" in error_str or "balance" in error_str:
            return "❌ DeepSeek 账户余额不足，请去 platform.deepseek.com 充值"
        if "rate" in error_str or "too many" in error_str:
            return "❌ 请求太频繁，DeepSeek 限流了，请稍后重试"
        if "invalid" in error_str:
            return "❌ 请求格式有误，请检查输入内容"
        # 其他未识别错误，保留原文但加说明
        return f"❌ DeepSeek 返回错误：{e}"

    except Exception:
        # 兜底捕获，不暴露原始异常信息（防止意外泄露 Key、路径等）
        return "❌ 发生未知错误，请稍后重试或联系开发者"


# ===========================================
# chat_with_retry() — 带自动重试的对话
# ===========================================

def chat_with_retry(
    prompt,
    system_prompt=None,
    temperature=0.3,
    max_tokens=2000,
    timeout=30,
    max_retries=2,
):
    """
    发送消息给 DeepSeek，失败时自动重试。

    重试规则：
        - 只有网络类错误才重试（连接失败、超时）
        - Key 错误不重试（重试也没用）
        - 每次重试前等待递增时间（2秒 → 4秒 → ...）
        - 总共最多尝试 max_retries + 1 次

    参数：
        prompt        — 用户消息（必填）
        system_prompt — 系统提示词（可选）
        temperature   — 随机程度，默认 0.3
        max_tokens    — 最大回复长度，默认 2000
        timeout       — 每次请求的超时秒数，默认 30
        max_retries   — 最大重试次数，默认 2（总共最多 3 次尝试）

    返回值：
        成功 → AI 回复的纯文本字符串
        全部失败 → 以 "❌" 开头的错误信息字符串
    """
    最后一次错误 = ""

    for 尝试次数 in range(max_retries + 1):
        result = chat(
            prompt=prompt,
            system_prompt=system_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=timeout,
        )

        # 成功 → 直接返回
        if not result.startswith("❌"):
            return result

        最后一次错误 = result

        # 判断是否需要重试（通过 [网络错误] 标记识别，不依赖具体文字）
        可重试 = "[网络错误]" in result

        if not 可重试:
            # Key 错误、配置问题等 → 不重试，直接返回
            return result

        # 还有剩余重试次数 → 等待后重试
        if 尝试次数 < max_retries:
            等待秒数 = (尝试次数 + 1) * 2  # 第1次等2秒，第2次等4秒
            time.sleep(等待秒数)

    # 全部重试都失败了
    if max_retries > 0:
        return f"❌ 已重试 {max_retries} 次，仍然失败。最后一次错误：{最后一次错误}"
    else:
        return f"❌ 请求失败：{最后一次错误}"


# ===========================================
# 测试连接（用于启动检查 / 设置页面）
# ===========================================

def 测试连接():
    """
    发送一条简短消息测试 DeepSeek 连接是否正常。

    返回值：
        成功 → AI 的回复（字符串）
        失败 → 以 "❌" 开头的错误信息

    可用于：
        - 程序启动时自检
        - 设置页面的"测试连接"按钮
    """
    return chat(prompt="你好，请用一句话介绍你自己。", max_tokens=100, timeout=15)


# ===========================================
# __main__ — 直接运行本文件时的自测
# ===========================================

if __name__ == "__main__":
    print("=" * 50)
    print("  DeepSeek AI 客户端 — 连接测试")
    print("=" * 50)
    print()

    # 先看配置是否正常
    try:
        cfg = config.get_api_config()
        模型 = cfg["model"]
        base_url = cfg["base_url"]
        print(f"模型：{模型}")
        print(f"地址：{base_url}")
        print(f"Key ：{cfg['api_key'][:8]}***（已隐藏）")
    except Exception as e:
        print(f"配置读取失败：{e}")
        print("请先配置好 config.json 再运行本测试。")
        exit(1)

    print()
    print("正在连接 DeepSeek，请稍候...")
    print()

    # 测试基础对话
    回复 = chat(prompt="你好，请用一句话介绍你自己。", max_tokens=100)

    if 回复.startswith("❌"):
        print(f"连接失败：{回复}")
    else:
        print(f"AI 回复：{回复}")
        print()
        print("连接测试通过！deepseek_client.py 工作正常。")
