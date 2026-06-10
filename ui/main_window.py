# ui/main_window.py — 主窗口
# 包含左侧导航栏、右侧页面切换、底部状态栏
#
# 用法：
#     from ui.main_window import MainWindow
#     window = MainWindow()
#     window.show()

import os
import sys
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QLabel, QPushButton, QStackedWidget, QStatusBar,
    QApplication,
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont

# 确保项目根目录在 sys.path 中
_项目根 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _项目根 not in sys.path:
    sys.path.insert(0, _项目根)

from config import get_api_key
from db.database import DB_PATH

# 导入四个页面
from ui.page_import import ImportPage
from ui.page_chat import ChatPage
from ui.page_list import ListPage
from ui.page_settings import SettingsPage


class MainWindow(QMainWindow):
    """社区AI网格助手的主窗口。"""

    def __init__(self):
        super().__init__()
        self.setWindowTitle("社区AI网格助手")
        self.resize(1024, 768)
        self.setMinimumSize(900, 600)

        # 四个导航按钮的引用，用于切换选中样式
        self._导航按钮列表 = []

        self._居中显示窗口()
        self._搭建界面()
        self._检查配置文件()

    # ========================================
    # 窗口居中
    # ========================================

    def _居中显示窗口(self):
        """把窗口移动到屏幕正中央。"""
        屏幕 = QApplication.primaryScreen()
        if 屏幕 is None:
            return
        可用区域 = 屏幕.availableGeometry()
        x = (可用区域.width() - self.width()) // 2
        y = (可用区域.height() - self.height()) // 2
        self.move(x, y)

    # ========================================
    # 搭建界面
    # ========================================

    def _搭建界面(self):
        """创建所有界面控件并排列。"""
        # 中央容器
        中央容器 = QWidget()
        self.setCentralWidget(中央容器)

        # 整体水平布局
        整体布局 = QVBoxLayout(中央容器)
        整体布局.setContentsMargins(0, 0, 0, 0)
        整体布局.setSpacing(0)

        # ===== 顶部标题栏 =====
        标题栏 = QWidget()
        标题栏.setFixedHeight(60)
        标题栏.setStyleSheet("background-color: #f0f4ff; border-bottom: 1px solid #d0d7e8;")
        标题栏布局 = QHBoxLayout(标题栏)
        标题栏布局.setContentsMargins(20, 0, 20, 0)

        标题 = QLabel("社区AI网格助手")
        标题字体 = QFont("Microsoft YaHei", 18)
        标题字体.setBold(True)
        标题.setFont(标题字体)
        标题栏布局.addWidget(标题)
        标题栏布局.addStretch()

        整体布局.addWidget(标题栏)

        # ===== 主体区域：左侧导航 + 右侧页面 =====
        主体布局 = QHBoxLayout()
        主体布局.setContentsMargins(0, 0, 0, 0)
        主体布局.setSpacing(0)

        # 左侧导航栏
        左侧导航 = self._创建左侧导航()
        主体布局.addWidget(左侧导航)

        # 右侧页面栈
        self.页面栈 = QStackedWidget()
        self.页面栈.addWidget(ImportPage())       # 索引 0
        self.页面栈.addWidget(ChatPage())          # 索引 1
        self.页面栈.addWidget(ListPage())          # 索引 2
        self.页面栈.addWidget(SettingsPage())      # 索引 3
        主体布局.addWidget(self.页面栈, 1)

        整体布局.addLayout(主体布局, 1)

        # ===== 底部状态栏 =====
        self.状态栏 = QStatusBar()
        self.setStatusBar(self.状态栏)

        # 创建数据库标签（只创建一次，避免内存泄漏）
        self._数据库标签 = QLabel()
        self._数据库标签.setFont(QFont("Microsoft YaHei", 11))
        self._数据库标签.setStyleSheet("color: #888888;")
        self.状态栏.addPermanentWidget(self._数据库标签)

        self._更新状态栏("就绪")

    def _创建左侧导航(self):
        """创建左侧导航栏：4个大按钮垂直排列。"""
        导航容器 = QWidget()
        导航容器.setFixedWidth(220)
        导航容器.setStyleSheet("background-color: #f8f9fc; border-right: 1px solid #e0e4ed;")

        导航布局 = QVBoxLayout(导航容器)
        导航布局.setContentsMargins(10, 16, 10, 16)
        导航布局.setSpacing(8)

        # 按钮信息：(文字, 图标, 页面索引)
        按钮配置列表 = [
            ("📥 导入文档", 0),
            ("💬 对话查询", 1),
            ("📋 居民列表", 2),
            ("⚙ 设置", 3),
        ]

        for 文字, 页面索引 in 按钮配置列表:
            按钮 = QPushButton(文字)
            按钮.setMinimumHeight(60)
            按钮.setMaximumWidth(200)
            按钮.setFont(QFont("Microsoft YaHei", 14))
            按钮.setCursor(Qt.CursorShape.PointingHandCursor)

            # 按钮样式
            按钮.setStyleSheet("""
                QPushButton {
                    background-color: #e8ebf2;
                    color: #333333;
                    border: none;
                    border-radius: 12px;
                    text-align: left;
                    padding-left: 20px;
                }
                QPushButton:hover {
                    background-color: #d4e0f7;
                }
                QPushButton[selected="true"] {
                    background-color: #1a73e8;
                    color: white;
                }
            """)

            # 点击事件
            按钮.clicked.connect(
                lambda checked, idx=页面索引: self._切换页面(idx)
            )

            self._导航按钮列表.append(按钮)
            导航布局.addWidget(按钮)

        导航布局.addStretch()
        return 导航容器

    # ========================================
    # 页面切换
    # ========================================

    def _切换页面(self, 索引):
        """切换到指定索引的页面，并更新按钮选中样式。"""
        self.页面栈.setCurrentIndex(索引)

        # 更新按钮样式
        for i, 按钮 in enumerate(self._导航按钮列表):
            if i == 索引:
                按钮.setProperty("selected", "true")
            else:
                按钮.setProperty("selected", "false")
            # 刷新样式
            按钮.style().unpolish(按钮)
            按钮.style().polish(按钮)

    # ========================================
    # 状态栏
    # ========================================

    def _更新状态栏(self, 状态文字):
        """更新状态栏显示文字。"""
        self.状态栏.clearMessage()
        self.状态栏.showMessage(状态文字)

        # 只更新已有标签的文字，不创建新标签（避免内存泄漏）
        self._数据库标签.setText(f"数据库：{os.path.basename(DB_PATH)}")

    def 设置状态(self, 状态文字):
        """公开方法：供页面调用，更新状态栏。"""
        self._更新状态栏(状态文字)

    # ========================================
    # 配置文件检查
    # ========================================

    def _检查配置文件(self):
        """启动时检查 config.json 是否存在且有有效 Key。没有则自动切换到设置页。"""
        try:
            get_api_key()
            # 配置有效，默认显示导入页面
            self._切换页面(0)
        except (FileNotFoundError, ValueError):
            # 配置有问题，自动切换到设置页
            self._切换页面(3)
            self._更新状态栏("请先在【设置】页面配置 API Key")
