# page_settings.py — 设置页面
# 包含：API配置、隐私说明、数据库备份、关于

import os
import json
import shutil
from datetime import datetime

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
    QLabel, QLineEdit, QPushButton, QTextEdit, QMessageBox,
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont

from config import get_api_config, _config_path


class SettingsPage(QWidget):
    """设置页面：API配置、隐私说明、数据库备份、关于"""

    def __init__(self):
        super().__init__()
        self._设置字体()
        self._加载配置()
        self._搭建界面()

    # ---------- 字体 ----------

    def _设置字体(self):
        """页面默认字体：微软雅黑 12pt"""
        self.页面字体 = QFont("Microsoft YaHei", 12)
        self.setFont(self.页面字体)

    # ---------- 加载配置 ----------

    def _加载配置(self):
        """从 config.py 读取当前 API 配置，预填到输入框"""
        # 默认配置（首次使用、未配置 Key、读取异常时都用它兜底）
        默认配置 = {
            "api_key": "",
            "base_url": "https://api.deepseek.com",
            "model": "deepseek-chat",
        }
        try:
            self.配置 = get_api_config()
        except (FileNotFoundError, ValueError):
            # FileNotFoundError：配置文件还没建（首次使用）
            # ValueError：API Key 为空或还是默认值（也是首次使用的正常情况）
            # 两者都属于"还没配置"，静默用默认值即可，用户会在本页填写。
            self.配置 = 默认配置
        except json.JSONDecodeError:
            # 这才是真正的 config.json 格式损坏，需要提示用户
            QMessageBox.warning(
                self,
                "配置文件错误",
                "配置文件 config.json 格式损坏，将使用默认配置。\n"
                "请检查该文件的 JSON 格式后重新保存。"
            )
            self.配置 = 默认配置
        except Exception:
            # 其他未知错误，静默使用默认配置
            self.配置 = 默认配置

    # ---------- 搭建界面 ----------

    def _搭建界面(self):
        """垂直排列四个分组框"""
        主布局 = QVBoxLayout(self)
        主布局.setSpacing(16)

        主布局.addWidget(self._创建API配置组())
        主布局.addWidget(self._创建隐私说明组())
        主布局.addWidget(self._创建数据库备份组())
        主布局.addWidget(self._创建关于组())
        主布局.addStretch()

    # ========================================
    # 1. API 配置
    # ========================================

    def _创建API配置组(self):
        组 = QGroupBox("API 配置")
        布局 = QVBoxLayout(组)
        布局.setSpacing(10)

        # --- API Key ---
        Key行 = QHBoxLayout()
        Key标签 = QLabel("API Key：")
        Key标签.setMinimumWidth(100)
        self.Key输入框 = QLineEdit()
        self.Key输入框.setText(self.配置.get("api_key", ""))
        self.Key输入框.setEchoMode(QLineEdit.EchoMode.Password)
        self.Key输入框.setPlaceholderText("请输入 DeepSeek API Key")
        Key行.addWidget(Key标签)
        Key行.addWidget(self.Key输入框)
        布局.addLayout(Key行)

        # --- API 地址 ---
        地址行 = QHBoxLayout()
        地址标签 = QLabel("API 地址：")
        地址标签.setMinimumWidth(100)
        self.地址输入框 = QLineEdit()
        self.地址输入框.setText(self.配置.get("base_url", "https://api.deepseek.com"))
        self.地址输入框.setPlaceholderText("https://api.deepseek.com")
        地址行.addWidget(地址标签)
        地址行.addWidget(self.地址输入框)
        布局.addLayout(地址行)

        # --- 模型名称 ---
        模型行 = QHBoxLayout()
        模型标签 = QLabel("模型名称：")
        模型标签.setMinimumWidth(100)
        self.模型输入框 = QLineEdit()
        self.模型输入框.setText(self.配置.get("model", "deepseek-chat"))
        self.模型输入框.setPlaceholderText("deepseek-chat")
        模型行.addWidget(模型标签)
        模型行.addWidget(self.模型输入框)
        布局.addLayout(模型行)

        # --- 保存按钮 ---
        保存按钮 = QPushButton("保存配置")
        保存按钮.clicked.connect(self._on_save_config)
        布局.addWidget(保存按钮, alignment=Qt.AlignmentFlag.AlignRight)

        return 组

    def _on_save_config(self):
        """保存 API 配置到 config.json，保留原有其他字段"""
        try:
            路径 = _config_path()

            # 读取现有 config.json（保留其他字段）
            if os.path.exists(路径):
                with open(路径, "r", encoding="utf-8") as f:
                    现有配置 = json.load(f)
            else:
                现有配置 = {}

            # 只更新三个字段
            现有配置["deepseek_api_key"] = self.Key输入框.text().strip()
            现有配置["deepseek_base_url"] = self.地址输入框.text().strip()
            现有配置["deepseek_model"] = self.模型输入框.text().strip()

            # 写回文件
            with open(路径, "w", encoding="utf-8") as f:
                json.dump(现有配置, f, ensure_ascii=False, indent=4)

            QMessageBox.information(self, "保存成功", "API 配置已保存，重启后生效。")
        except Exception as e:
            QMessageBox.warning(self, "保存失败", f"保存配置时出错：\n{e}")

    # ========================================
    # 2. 隐私说明
    # ========================================

    def _创建隐私说明组(self):
        组 = QGroupBox("隐私说明")
        布局 = QVBoxLayout(组)

        说明文本 = QTextEdit()
        说明文本.setReadOnly(True)
        说明文本.setPlainText(
            "【数据隐私说明】\n"
            "1. 所有居民数据存储在本地 SQLite 数据库中，不会自动上传。\n"
            "2. 仅以下两种场景会发送数据到 DeepSeek：\n"
            "   · 导入文档：发送当前处理的文档片段（用于AI识别）\n"
            "   · 对话查询：发送您输入的问题和字段/标签名清单（用于理解意图）\n"
            "3. 发送前，身份证号、电话号码会自动脱敏处理。\n"
            "4. 绝不会将整个数据库或全部居民名单发送到云端。\n"
            "5. DeepSeek 隐私政策：https://platform.deepseek.com/privacy"
        )
        布局.addWidget(说明文本)

        return 组

    # ========================================
    # 3. 数据库备份
    # ========================================

    def _创建数据库备份组(self):
        组 = QGroupBox("数据库备份")
        布局 = QVBoxLayout(组)
        布局.setSpacing(8)

        # 数据库位置
        self.数据库路径标签 = QLabel(f"数据库位置：{self._数据库路径()}")
        布局.addWidget(self.数据库路径标签)

        # 备份按钮
        备份按钮 = QPushButton("手动备份")
        备份按钮.clicked.connect(self._on_manual_backup)
        布局.addWidget(备份按钮)

        # 最近备份列表
        布局.addWidget(QLabel("最近备份："))
        self.备份列表标签 = QLabel()
        self.备份列表标签.setWordWrap(True)
        self.备份列表标签.setStyleSheet("color: #555555;")
        self._刷新备份列表()
        布局.addWidget(self.备份列表标签)

        return 组

    def _项目根目录(self):
        """返回项目根目录（config.py 所在目录）"""
        return os.path.dirname(_config_path())

    def _数据库路径(self):
        """返回数据库文件的完整路径"""
        return os.path.join(self._项目根目录(), "data", "community.db")

    def _on_manual_backup(self):
        """复制数据库文件为带时间戳的备份"""
        try:
            源文件 = self._数据库路径()

            if not os.path.exists(源文件):
                QMessageBox.warning(self, "备份失败", f"数据库文件不存在：\n{源文件}")
                return

            时间戳 = datetime.now().strftime("%Y-%m-%d_%H%M%S")
            备份文件名 = f"community_{时间戳}.db"
            数据目录 = os.path.join(self._项目根目录(), "data")
            目标文件 = os.path.join(数据目录, 备份文件名)

            shutil.copy2(源文件, 目标文件)

            QMessageBox.information(self, "备份成功", f"已备份到：\n{备份文件名}")
            self._刷新备份列表()
        except Exception as e:
            QMessageBox.warning(self, "备份失败", f"备份时出错：\n{e}")

    def _刷新备份列表(self):
        """扫描 data 目录，显示最近 5 个备份文件"""
        数据目录 = os.path.join(self._项目根目录(), "data")

        if not os.path.exists(数据目录):
            self.备份列表标签.setText("（暂无备份）")
            return

        # 收集所有备份文件（community_*.db，排除原文件 community.db）
        备份文件列表 = []
        for 文件名 in os.listdir(数据目录):
            if 文件名.startswith("community_") and 文件名.endswith(".db"):
                if 文件名 == "community.db":
                    continue
                完整路径 = os.path.join(数据目录, 文件名)
                修改时间 = os.path.getmtime(完整路径)
                备份文件列表.append((文件名, 修改时间))

        if not 备份文件列表:
            self.备份列表标签.setText("（暂无备份）")
            return

        # 按修改时间倒序排列
        备份文件列表.sort(key=lambda x: x[1], reverse=True)

        # 只显示最近 5 个
        显示文本 = ""
        for 文件名, 修改时间 in 备份文件列表[:5]:
            时间文本 = datetime.fromtimestamp(修改时间).strftime("%Y-%m-%d %H:%M:%S")
            显示文本 += f"  {文件名}  ({时间文本})\n"

        self.备份列表标签.setText(显示文本.strip())

    # ========================================
    # 4. 关于
    # ========================================

    def _创建关于组(self):
        组 = QGroupBox("关于")
        布局 = QVBoxLayout(组)
        布局.setSpacing(8)

        名称标签 = QLabel("社区AI网格助手 v1.0")
        名称字体 = QFont("Microsoft YaHei", 14)
        名称字体.setBold(True)
        名称标签.setFont(名称字体)
        布局.addWidget(名称标签)

        简介标签 = QLabel(
            "社区AI网格助手是一款面向社区网格员的智能化管理工具。\n"
            "支持导入居民信息文档（Word/Excel），通过 AI 自动识别\n"
            "居民信息并录入数据库，同时提供自然语言对话查询功能，\n"
            "帮助网格员高效管理社区居民数据。"
        )
        简介标签.setWordWrap(True)
        简介标签.setStyleSheet("color: #555555;")
        布局.addWidget(简介标签)

        return 组
