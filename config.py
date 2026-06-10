# config.py — 配置读取模块
# 用法：
#     from config import get_api_key, get_base_url, get_model, get_api_config
#     key = get_api_key()
#     cfg = get_api_config()  # 一键取全部，方便初始化 OpenAI 客户端

import json
import os
import sys


# ===========================================
# 内部：定位 config.json
# ===========================================

def _config_path():
    """返回 config.json 的完整路径。开发时与 config.py 同目录，打包后与 .exe 同目录。"""
    if getattr(sys, "frozen", False):
        # 打包模式（PyInstaller 等）
        目录 = os.path.dirname(sys.executable)
    else:
        # 开发模式（python main.py）
        目录 = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(目录, "config.json")


# ===========================================
# 内部：读取整个 config.json
# ===========================================

def _load():
    """读取 config.json，返回字典。文件不存在或格式错误时给出中文提示。"""
    路径 = _config_path()

    if not os.path.exists(路径):
        raise FileNotFoundError(
            f"找不到配置文件。\n"
            f"期望位置：{路径}\n\n"
            f"解决方法：\n"
            f"  1. 复制 config_example.json 为 config.json\n"
            f"  2. 用记事本打开 config.json\n"
            f"  3. 把 deepseek_api_key 改成你自己的 Key\n"
            f"  4. 保存后重新运行程序\n\n"
            f"还没有 Key？去 https://platform.deepseek.com 注册获取。"
        )

    try:
        with open(路径, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, PermissionError, OSError) as e:
        raise ValueError(
            f"配置文件读取失败：{路径}\n"
            f"具体原因：{e}\n"
            f"提示：请检查文件是否存在、是否有读取权限、格式是否正确。"
        )


# ===========================================
# 内部：安全 strip（防 None、数字等非字符串类型）
# ===========================================

def _safe_strip(value):
    """安全地去除字符串两端空白。非字符串（None、数字等）会转成字符串或空串。"""
    if not isinstance(value, str):
        value = str(value) if value is not None else ""
    return value.strip()


# ===========================================
# 公开函数 1：获取 API Key
# ===========================================

def get_api_key():
    """
    读取 config.json，返回 deepseek_api_key。
    读不到文件或 Key 为空/未修改时，给出中文提示。
    """
    配置 = _load()
    key = _safe_strip(配置.get("deepseek_api_key", ""))

    if not key:
        raise ValueError(
            "config.json 中的 deepseek_api_key 为空。\n"
            "请用记事本打开 config.json，填入你的 DeepSeek API Key。"
        )

    # 防止用户没改默认值
    if key == "sk-此处填你的DeepSeek-API-Key":
        raise ValueError(
            "API Key 还是默认值，没有修改。\n"
            "请用记事本打开 config.json，把 deepseek_api_key 改成你自己的 Key。\n"
            "还没有 Key？去 https://platform.deepseek.com 注册获取。"
        )

    return key


# ===========================================
# 公开函数 2：获取 API 基础地址
# ===========================================

def get_base_url():
    """返回 deepseek_base_url，默认 https://api.deepseek.com"""
    配置 = _load()
    return 配置.get("deepseek_base_url", "https://api.deepseek.com")


# ===========================================
# 公开函数 3：获取模型名称
# ===========================================

def get_model():
    """返回 deepseek_model，默认 deepseek-chat"""
    配置 = _load()
    return 配置.get("deepseek_model", "deepseek-chat")


# ===========================================
# 公开函数 4：一键获取全部 API 配置
# ===========================================

def get_api_config():
    """
    一次性返回全部 API 配置，方便初始化 OpenAI 客户端。

    返回值示例：
        {
            "api_key": "sk-abc123...",
            "base_url": "https://api.deepseek.com",
            "model": "deepseek-chat"
        }

    用法：
        from openai import OpenAI
        cfg = get_api_config()
        client = OpenAI(api_key=cfg["api_key"], base_url=cfg["base_url"])
    """
    # 先触发 API Key 校验（空值/默认值会自动抛异常）
    get_api_key()

    配置 = _load()
    return {
        "api_key": _safe_strip(配置.get("deepseek_api_key", "")),
        "base_url": 配置.get("deepseek_base_url", "https://api.deepseek.com"),
        "model":    配置.get("deepseek_model", "deepseek-chat"),
    }


# ===========================================
# 直接运行本文件时自测
# ===========================================

if __name__ == "__main__":
    print("配置读取测试")
    print(f"配置文件位置：{_config_path()}\n")

    try:
        print(f"API Key : {get_api_key()[:8]}***（已隐藏）")
        print(f"Base URL: {get_base_url()}")
        print(f"Model   : {get_model()}")
        print("\n全部配置正常，可以启动主程序。")
    except (FileNotFoundError, ValueError) as e:
        print(f"配置有问题：\n{e}")
