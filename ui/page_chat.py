# ui/page_chat.py — AI对话查询页面
# 用法：from ui.page_chat import ChatPage
#       page = ChatPage()  # 创建页面 widget

import sys
import os

# 确保项目根目录在 sys.path 中
_项目根 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _项目根 not in sys.path:
    sys.path.insert(0, _项目根)

from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QPushButton,
    QGroupBox, QTableWidget, QTableWidgetItem,
    QHeaderView, QMessageBox, QFileDialog,
    QAbstractItemView,
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QColor, QBrush


# ============================================================
# QThread 子类：后台执行意图理解（避免UI卡顿）
# ============================================================

class _IntentWorker(QThread):
    """在后台调用AI理解查询，done后通过信号返回结果"""
    done = pyqtSignal(object)  # 发送 dict 或 None
    error_occurred = pyqtSignal(str)      # 发送错误信息

    def __init__(self, 用户输入):
        super().__init__()
        self.用户输入 = 用户输入

    def run(self):
        try:
            from ai.query_understand import understand_query
            意图 = understand_query(self.用户输入)
            self.done.emit(意图)
        except Exception as e:
            self.error_occurred.emit(str(e))


class _QueryWorker(QThread):
    """在后台执行数据库查询，done后通过信号返回结果"""
    done = pyqtSignal(dict)
    error_occurred = pyqtSignal(str)

    def __init__(self, 意图):
        super().__init__()
        self.意图 = 意图

    def run(self):
        try:
            from ai.query_execute import execute_query
            结果 = execute_query(self.意图)
            self.done.emit(结果)
        except Exception as e:
            self.error_occurred.emit(str(e))


# ============================================================
# ChatPage — 对话查询页面主类
# ============================================================

class ChatPage(QWidget):
    """AI对话查询页面。输入自然语言→AI理解意图→确认→执行查询→显示结果。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.当前意图 = None   # 保存最近一次理解的意图dict
        self.当前结果 = None   # 保存最近一次查询结果dict
        self.意图线程 = None   # 后台AI线程引用（防止被垃圾回收）
        self.查询线程 = None   # 后台查询线程引用

        self._创建界面()
        self._绑定事件()

    def closeEvent(self, event):
        """窗口关闭时安全停止后台线程，避免信号发送到已销毁控件导致崩溃"""
        for thread in (self.意图线程, self.查询线程):
            if thread and thread.isRunning():
                thread.quit()
                thread.wait(3000)
        super().closeEvent(event)

    # ========================================================
    # 界面创建
    # ========================================================

    def _创建界面(self):
        """创建所有界面元素并布局"""
        主布局 = QVBoxLayout(self)
        主布局.setSpacing(12)
        主布局.setContentsMargins(20, 16, 20, 16)

        # ---- 标题区 ----
        self._创建标题区(主布局)

        # ---- 输入区 ----
        self._创建输入区(主布局)

        # ---- 意图回显区 ----
        self._创建意图回显区(主布局)

        # ---- AI推测提醒 ----
        self._创建AI推测提醒(主布局)

        # ---- 结果区 ----
        self._创建结果区(主布局)

        # 弹性空间
        主布局.addStretch()

    def _创建标题区(self, 父布局):
        标题 = QLabel("AI 对话查询")
        字体 = QFont("Microsoft YaHei", 18)
        字体.setBold(True)
        标题.setFont(字体)
        标题.setAlignment(Qt.AlignmentFlag.AlignLeft)
        父布局.addWidget(标题)

    def _创建输入区(self, 父布局):
        输入行 = QHBoxLayout()
        输入行.setSpacing(10)

        # 输入框
        self.输入框 = QLineEdit()
        输入框字体 = QFont("Microsoft YaHei", 13)
        self.输入框.setFont(输入框字体)
        self.输入框.setPlaceholderText("例如：查一下3号楼的独居老人")
        self.输入框.setMinimumHeight(38)
        输入行.addWidget(self.输入框, 1)  # stretch=1，占满剩余空间

        # 查询按钮
        self.查询按钮 = QPushButton("查询")
        按钮字体 = QFont("Microsoft YaHei", 13)
        按钮字体.setBold(True)
        self.查询按钮.setFont(按钮字体)
        self.查询按钮.setMinimumHeight(38)
        self.查询按钮.setMinimumWidth(90)
        self.查询按钮.setCursor(Qt.CursorShape.PointingHandCursor)
        self.查询按钮.setStyleSheet("""
            QPushButton {
                background-color: #1a73e8;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 6px 18px;
            }
            QPushButton:hover {
                background-color: #1557b0;
            }
            QPushButton:pressed {
                background-color: #0d47a1;
            }
            QPushButton:disabled {
                background-color: #a0c4f0;
            }
        """)
        输入行.addWidget(self.查询按钮)

        父布局.addLayout(输入行)

    def _创建意图回显区(self, 父布局):
        """意图回显区：QGroupBox包住，显示AI理解结果"""
        self.意图组 = QGroupBox("我理解为：")
        意图组字体 = QFont("Microsoft YaHei", 12)
        意图组字体.setBold(True)
        self.意图组.setFont(意图组字体)
        self.意图组.setVisible(False)  # 初始隐藏

        组内布局 = QVBoxLayout(self.意图组)
        组内布局.setSpacing(8)

        # 显示 human_phrase
        self.意图文本 = QLabel("")
        意图文本字体 = QFont("Microsoft YaHei", 12)
        self.意图文本.setFont(意图文本字体)
        self.意图文本.setWordWrap(True)
        组内布局.addWidget(self.意图文本)

        # 澄清问题（需要时显示）
        self.澄清问题标签 = QLabel("")
        澄清字体 = QFont("Microsoft YaHei", 12)
        self.澄清问题标签.setFont(澄清字体)
        self.澄清问题标签.setStyleSheet("color: #c75b1a;")
        self.澄清问题标签.setWordWrap(True)
        self.澄清问题标签.setVisible(False)
        组内布局.addWidget(self.澄清问题标签)

        # 按钮行
        按钮行 = QHBoxLayout()
        按钮行.setSpacing(10)

        self.执行查询按钮 = QPushButton("执行查询")
        执行按钮字体 = QFont("Microsoft YaHei", 12)
        执行按钮字体.setBold(True)
        self.执行查询按钮.setFont(执行按钮字体)
        self.执行查询按钮.setMinimumHeight(34)
        self.执行查询按钮.setCursor(Qt.CursorShape.PointingHandCursor)
        self.执行查询按钮.setStyleSheet("""
            QPushButton {
                background-color: #1a73e8;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 5px 18px;
            }
            QPushButton:hover {
                background-color: #1557b0;
            }
            QPushButton:disabled {
                background-color: #a0c4f0;
            }
        """)
        按钮行.addWidget(self.执行查询按钮)

        self.不对按钮 = QPushButton("我说得不对")
        不对按钮字体 = QFont("Microsoft YaHei", 12)
        self.不对按钮.setFont(不对按钮字体)
        self.不对按钮.setMinimumHeight(34)
        self.不对按钮.setCursor(Qt.CursorShape.PointingHandCursor)
        self.不对按钮.setStyleSheet("""
            QPushButton {
                background-color: #f5f5f5;
                color: #333333;
                border: 1px solid #cccccc;
                border-radius: 5px;
                padding: 5px 18px;
            }
            QPushButton:hover {
                background-color: #e8e8e8;
            }
        """)
        按钮行.addWidget(self.不对按钮)

        按钮行.addStretch()
        组内布局.addLayout(按钮行)

        父布局.addWidget(self.意图组)

    def _创建AI推测提醒(self, 父布局):
        """AI推测提醒标签（橙色文字）"""
        self.AI推测提醒 = QLabel(
            "⚠️ 以下结果包含AI推测标签，建议核实"
        )
        提醒字体 = QFont("Microsoft YaHei", 12)
        self.AI推测提醒.setFont(提醒字体)
        self.AI推测提醒.setStyleSheet("color: #e67e22;")
        self.AI推测提醒.setVisible(False)
        父布局.addWidget(self.AI推测提醒)

    def _创建结果区(self, 父布局):
        """结果区：人数标签、超限提示、表格、导出按钮"""
        # 结果头部行：人数 + 导出按钮
        结果头部行 = QHBoxLayout()
        结果头部行.setSpacing(10)

        self.结果人数标签 = QLabel("")
        人数字体 = QFont("Microsoft YaHei", 16)
        人数字体.setBold(True)
        self.结果人数标签.setFont(人数字体)
        self.结果人数标签.setStyleSheet("color: #2a7d2a;")
        self.结果人数标签.setVisible(False)
        结果头部行.addWidget(self.结果人数标签)

        self.超限提示 = QLabel("结果超过500人，建议缩小查询范围以获得更精确的结果。")
        超限字体 = QFont("Microsoft YaHei", 12)
        self.超限提示.setFont(超限字体)
        self.超限提示.setStyleSheet("color: #c75b1a; font-weight: bold;")
        self.超限提示.setVisible(False)
        结果头部行.addWidget(self.超限提示)

        结果头部行.addStretch()

        self.导出按钮 = QPushButton("导出Excel")
        导出按钮字体 = QFont("Microsoft YaHei", 12)
        self.导出按钮.setFont(导出按钮字体)
        self.导出按钮.setMinimumHeight(34)
        self.导出按钮.setCursor(Qt.CursorShape.PointingHandCursor)
        self.导出按钮.setStyleSheet("""
            QPushButton {
                background-color: #1a73e8;
                color: white;
                border: none;
                border-radius: 5px;
                padding: 5px 16px;
            }
            QPushButton:hover {
                background-color: #1557b0;
            }
            QPushButton:disabled {
                background-color: #a0c4f0;
            }
        """)
        self.导出按钮.setVisible(False)
        结果头部行.addWidget(self.导出按钮)

        父布局.addLayout(结果头部行)

        # 图例标签
        self.图例标签 = QLabel("🟠 橙色=AI推测标签，请核实")
        图例字体 = QFont("Microsoft YaHei", 11)
        self.图例标签.setFont(图例字体)
        self.图例标签.setStyleSheet("color: #888888;")
        self.图例标签.setVisible(False)
        父布局.addWidget(self.图例标签)

        # 表格
        self.结果表格 = QTableWidget()
        表格字体 = QFont("Microsoft YaHei", 12)
        self.结果表格.setFont(表格字体)
        self.结果表格.setColumnCount(5)
        self.结果表格.setHorizontalHeaderLabels(["姓名", "性别", "年龄", "住址", "标签"])
        self.结果表格.setVisible(False)

        # 表格样式设置
        self.结果表格.setAlternatingRowColors(True)
        self.结果表格.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.结果表格.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.结果表格.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.结果表格.setSortingEnabled(False)

        # 表头自适应
        表头 = self.结果表格.horizontalHeader()
        表头.setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)  # 姓名
        表头.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)       # 性别
        表头.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)       # 年龄
        表头.setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)     # 住址
        表头.setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)     # 标签
        self.结果表格.setColumnWidth(0, 100)
        self.结果表格.setColumnWidth(1, 60)
        self.结果表格.setColumnWidth(2, 60)

        # 表头字体
        表头字体 = QFont("Microsoft YaHei", 12)
        表头字体.setBold(True)
        表头.setFont(表头字体)

        self.结果表格.setMinimumHeight(200)
        父布局.addWidget(self.结果表格)

    # ========================================================
    # 事件绑定
    # ========================================================

    def _绑定事件(self):
        """绑定按钮点击、输入框回车等事件"""
        self.查询按钮.clicked.connect(self._on_start_understand)
        self.输入框.returnPressed.connect(self._on_start_understand)
        self.执行查询按钮.clicked.connect(self._on_start_execute)
        self.不对按钮.clicked.connect(self._on_clear_intent)
        self.导出按钮.clicked.connect(self._on_export_excel)

    # ========================================================
    # 核心逻辑：意图理解
    # ========================================================

    def _on_start_understand(self):
        """用户点击查询或按回车后，调AI理解意图"""
        用户输入 = self.输入框.text().strip()
        if not 用户输入:
            return

        # 禁用输入，防止重复点击
        self._设置输入状态(False)

        # 清除旧结果
        self._清除结果区()
        self._on_clear_intent()

        # 断开旧线程信号，避免过期结果污染UI
        if self.意图线程:
            try:
                self.意图线程.done.disconnect()
            except Exception:
                pass
            try:
                self.意图线程.error_occurred.disconnect()
            except Exception:
                pass
            if self.意图线程.isRunning():
                self.意图线程.quit()
                self.意图线程.wait(3000)

        # 后台线程调用AI
        try:
            self.意图线程 = _IntentWorker(用户输入)
            self.意图线程.done.connect(self._on_understand_done)
            self.意图线程.error_occurred.connect(self._on_understand_error)
            self.意图线程.start()
        except Exception as e:
            self._设置输入状态(True)
            QMessageBox.critical(self, '错误', f'无法启动AI理解：{e}')

    def _on_understand_done(self, 意图):
        """AI意图理解成功返回"""
        self._设置输入状态(True)

        if 意图 is None:
            QMessageBox.warning(
                self, "AI 理解失败",
                "AI无法理解您的查询，请尝试用不同的说法重新输入。"
            )
            return

        self.当前意图 = 意图
        self._显示意图(意图)

    def _on_understand_error(self, 错误信息):
        """AI意图理解error_occurred"""
        self._设置输入状态(True)
        QMessageBox.critical(
            self, "网络错误",
            f"连接AI服务失败，请检查网络后重试。\n\n详细信息：{错误信息}"
        )

    def _显示意图(self, 意图):
        """显示意图回显区"""
        # 显示 human_phrase
        human_phrase = 意图.get("human_phrase", "AI返回的数据不完整")
        self.意图文本.setText(human_phrase)

        # 是否需要澄清
        if 意图.get("needs_clarification"):
            澄清问题 = 意图.get("clarification_question", "请提供更多信息帮助准确定位。")
            self.澄清问题标签.setText(澄清问题)
            self.澄清问题标签.setVisible(True)
            # 需要澄清时禁用执行按钮
            self.执行查询按钮.setEnabled(False)
        else:
            self.澄清问题标签.setVisible(False)
            self.执行查询按钮.setEnabled(True)

        self.意图组.setVisible(True)

    def _on_clear_intent(self):
        """隐藏意图回显区，清除当前意图"""
        self.当前意图 = None
        self.意图组.setVisible(False)
        self.意图文本.setText("")
        self.澄清问题标签.setText("")
        self.澄清问题标签.setVisible(False)
        self.执行查询按钮.setEnabled(True)

    # ========================================================
    # 核心逻辑：执行查询
    # ========================================================

    def _on_start_execute(self):
        """用户确认意图后，执行数据库查询"""
        if self.当前意图 is None:
            return

        # 禁用按钮
        self._设置输入状态(False)
        self.执行查询按钮.setEnabled(False)
        self.不对按钮.setEnabled(False)

        # 清除旧结果
        self._清除结果区()

        # 断开旧线程信号，避免过期结果污染UI
        if self.查询线程:
            try:
                self.查询线程.done.disconnect()
            except Exception:
                pass
            try:
                self.查询线程.error_occurred.disconnect()
            except Exception:
                pass
            if self.查询线程.isRunning():
                self.查询线程.quit()
                self.查询线程.wait(3000)

        # 后台线程执行查询
        try:
            self.查询线程 = _QueryWorker(self.当前意图)
            self.查询线程.done.connect(self._on_query_done)
            self.查询线程.error_occurred.connect(self._on_query_error)
            self.查询线程.start()
        except Exception as e:
            self._设置输入状态(True)
            self.执行查询按钮.setEnabled(True)
            self.不对按钮.setEnabled(True)
            QMessageBox.critical(self, '错误', f'无法启动查询：{e}')

    def _on_query_done(self, 结果):
        """查询执行done"""
        self._设置输入状态(True)
        self.执行查询按钮.setEnabled(True)
        self.不对按钮.setEnabled(True)

        self.当前结果 = 结果

        if not 结果.get("success"):
            # 查询失败（非needs_clarification时）
            错误信息 = 结果.get("error") or 结果.get("message") or "未知错误"
            QMessageBox.warning(self, "查询失败", 错误信息)
            return

        action = 结果.get("action", "list")
        总数 = 结果.get("total", 0)

        # 显示人数标签
        self.结果人数标签.setText(f"共找到 {总数} 人")
        self.结果人数标签.setVisible(True)

        # count 模式只显示人数，不显示表格
        if action == "count":
            # 超过500人提示
            if 总数 > 500:
                self.超限提示.setVisible(True)
            return

        # list/detail 模式显示表格
        if 结果.get("residents"):
            self._填充表格(结果["residents"])
            self.结果表格.setVisible(True)

            # 超过500人提示
            if 总数 > 500:
                self.超限提示.setVisible(True)

            # 显示导出按钮
            self.导出按钮.setVisible(True)

            # 显示图例
            # 只在有AI推测时才显示
            if 结果.get("ai_guess_warning"):
                self.AI推测提醒.setVisible(True)
                self.图例标签.setVisible(True)

    def _on_query_error(self, 错误信息):
        """查询执行error_occurred"""
        self._设置输入状态(True)
        self.执行查询按钮.setEnabled(True)
        self.不对按钮.setEnabled(True)

        QMessageBox.critical(
            self, "查询错误",
            f"查询执行过程中出现错误，请重试。\n\n详细信息：{错误信息}"
        )

    # ========================================================
    # 填充表格
    # ========================================================

    def _批量获取标签(self, 居民id列表):
        """批量查询标签，返回 {居民id: 标签文本} 字典。

        用一条 SQL WHERE resident_id IN (...) 批量查询，
        避免在表格填充循环中逐行调用 get_tags（真正的批量查询）。
        """
        结果字典 = {}
        if not 居民id列表:
            return 结果字典

        # 过滤掉 None 值
        有效id列表 = [rid for rid in 居民id列表 if rid is not None]
        if not 有效id列表:
            return 结果字典

        # 为 None 的 id 预设空字符串
        for rid in 居民id列表:
            if rid is None:
                结果字典[rid] = ""

        try:
            from db.database import get_connection
            conn = get_connection()
            try:
                # 构建 IN 子句的占位符，用一条 SQL 批量查询
                占位符 = ",".join(["?" for _ in 有效id列表])
                sql = f"SELECT * FROM tag WHERE resident_id IN ({占位符}) ORDER BY created_at DESC"
                rows = conn.execute(sql, 有效id列表).fetchall()

                # 按 resident_id 分组
                from collections import defaultdict
                分组 = defaultdict(list)
                for row in rows:
                    分组[row["resident_id"]].append(dict(row))

                # 为每个居民生成标签文本
                for rid in 有效id列表:
                    标签列表 = 分组.get(rid, [])
                    if not 标签列表:
                        结果字典[rid] = ""
                        continue
                    标签项列表 = []
                    for t in 标签列表:
                        标签名 = t.get("tag_name", "")
                        来源 = t.get("source_type", "")
                        已确认 = t.get("confirmed", 0)
                        if 来源 == "ai_guess" and not 已确认:
                            标签项列表.append(f"{标签名}（AI推测）")
                        else:
                            标签项列表.append(标签名)
                    结果字典[rid] = "、".join(标签项列表)
            finally:
                conn.close()
        except Exception:
            # 批量查询失败时，给所有有效id设为空字符串
            import logging
            logging.exception('批量标签查询失败')
            for rid in 有效id列表:
                if rid not in 结果字典:
                    结果字典[rid] = ""

        return 结果字典

    def _填充表格(self, 居民列表):
        """将居民列表数据填入 QTableWidget"""
        # 先批量获取所有居民的标签文本
        所有id = [居民.get("id") if isinstance(居民, dict) else None for 居民 in 居民列表]
        标签字典 = self._批量获取标签(所有id)

        self.结果表格.setRowCount(0)  # 清空
        self.结果表格.setRowCount(len(居民列表))

        for 行号, 居民 in enumerate(居民列表):
            # 姓名
            姓名 = str(居民.get("name", ""))
            self.结果表格.setItem(行号, 0, QTableWidgetItem(姓名))

            # 性别
            性别 = str(居民.get("gender", ""))
            self.结果表格.setItem(行号, 1, QTableWidgetItem(性别))

            # 年龄
            年龄 = 居民.get("age")
            年龄文本 = str(年龄) if 年龄 is not None else ""
            年龄项 = QTableWidgetItem(年龄文本)
            年龄项.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.结果表格.setItem(行号, 2, 年龄项)

            # 住址
            地址 = str(居民.get("address", ""))
            self.结果表格.setItem(行号, 3, QTableWidgetItem(地址))

            # 标签（从批量查询结果中获取）
            居民id = 居民.get("id")
            标签文本 = 标签字典.get(居民id, "")
            标签项 = QTableWidgetItem(标签文本)
            # 如果标签包含AI推测，标橙色
            if "AI推测" in 标签文本 or "ai_guess" in 标签文本.lower():
                标签项.setForeground(QBrush(QColor("#e67e22")))
            self.结果表格.setItem(行号, 4, 标签项)

        # 调整行高
        self.结果表格.resizeRowsToContents()

    # ========================================================
    # 导出Excel
    # ========================================================

    def _on_export_excel(self):
        """导出查询结果到Excel文件"""
        if self.当前结果 is None or not self.当前结果.get("residents"):
            QMessageBox.information(self, "无数据", "当前没有可导出的数据。")
            return

        # 敏感信息警告
        确认 = QMessageBox.warning(
            self,
            "敏感信息提醒",
            "即将导出居民数据到Excel文件。\n\n"
            "请注意：\n"
            "1. 导出的文件包含居民个人信息，请妥善保管。\n"
            "2. 不要将文件发送给无关人员。\n"
            "3. 使用完毕后建议删除文件。\n\n"
            "是否继续导出？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if 确认 != QMessageBox.StandardButton.Yes:
            return

        # 选择保存路径
        文件路径, _ = QFileDialog.getSaveFileName(
            self,
            "导出Excel",
            "查询结果.xlsx",
            "Excel文件 (*.xlsx)"
        )

        if not 文件路径:
            return  # 用户取消

        try:
            from ui.export_excel import export_to_excel
            # 显式指定导出列，避免导出隐藏的敏感内部字段
            导出列 = [
                ("name", "姓名"),
                ("gender", "性别"),
                ("age", "年龄"),
                ("address", "住址"),
                ("phone", "电话"),
            ]
            export_to_excel(self.当前结果["residents"], 文件路径, columns=导出列)
            QMessageBox.information(
                self, "导出成功",
                f"数据已成功导出到：\n{文件路径}"
            )
        except ImportError:
            QMessageBox.warning(
                self, "功能未done",
                "导出Excel功能尚未实现（ui.export_excel 模块未找到）。"
            )
        except Exception as e:
            QMessageBox.critical(
                self, "导出失败",
                f"导出Excel时出现错误：\n{e}"
            )

    # ========================================================
    # 辅助方法
    # ========================================================

    def _设置输入状态(self, 启用):
        """统一设置输入区的启用/禁用状态"""
        self.输入框.setEnabled(启用)
        self.查询按钮.setEnabled(启用)
        if not 启用:
            self.查询按钮.setText("查询中…")
        else:
            self.查询按钮.setText("查询")

    def _清除结果区(self):
        """清除结果区所有显示内容"""
        self.当前结果 = None
        self.结果人数标签.setText("")
        self.结果人数标签.setVisible(False)
        self.超限提示.setVisible(False)
        self.结果表格.setRowCount(0)
        self.结果表格.setVisible(False)
        self.导出按钮.setVisible(False)
        self.AI推测提醒.setVisible(False)
        self.图例标签.setVisible(False)
