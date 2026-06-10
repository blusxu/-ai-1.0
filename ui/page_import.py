# ui/page_import.py — 文档导入页面
# 提供：选择文件 → AI识别 → 预览查重 → 确认导入 的完整流程
#
# 用法：
#     from ui.page_import import ImportPage
#     页面 = ImportPage()
#     父布局.addWidget(页面)

import sys
import os
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFileDialog, QTableWidget, QTableWidgetItem, QComboBox,
    QMessageBox, QHeaderView, QFrame, QAbstractItemView,
)
from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QColor, QBrush

# 项目内部模块
_项目根 = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _项目根 not in sys.path:
    sys.path.insert(0, _项目根)

from docparser.read_word import read_docx, chunk_document
from docparser.read_excel import read_excel
from ai.import_pipeline import run_pipeline, import_residents


# ===========================================
# 后台工作线程：文档解析 + AI识别
# ===========================================

class _ImportWorker(QThread):
    """后台线程：解析文档、分块、逐块调用AI管线。避免界面卡死。"""

    progress_update = pyqtSignal(str)
    parse_done = pyqtSignal(list, list)   # (预览数据列表, 标签列表)
    parse_error = pyqtSignal(str)

    def __init__(self, 文件路径):
        super().__init__()
        self.文件路径 = 文件路径

    def run(self):
        try:
            文件名 = os.path.basename(self.文件路径)
            扩展名 = os.path.splitext(self.文件路径)[1].lower()

            # ---------- 第一步：解析文档为文本块 ----------
            self.progress_update.emit("正在解析文档…")

            if 扩展名 == ".docx":
                文本块列表 = self._解析docx()
                if 文本块列表 is None:
                    return  # 已在子方法中发出错误信号
            elif 扩展名 == ".xlsx":
                文本块列表 = self._解析xlsx()
                if 文本块列表 is None:
                    return
            else:
                self.parse_error.emit(
                    f"不支持的文件格式「{扩展名}」\n请选择 .docx 或 .xlsx 文件"
                )
                return

            if not 文本块列表:
                self.parse_error.emit("文档中没有找到可识别的文字内容，请检查文件是否为空")
                return

            # ---------- 第二步：逐块调用AI管线 ----------
            总块数 = len(文本块列表)
            所有预览 = []
            所有标签 = []

            for i, 块 in enumerate(文本块列表):
                块文本 = 块.get("text", "")
                if not 块文本 or not 块文本.strip():
                    continue

                self.progress_update.emit(f"正在AI识别…（{i + 1}/{总块数}）")

                # 处理本块之前的偏移量，用于调整标签中的 resident_index
                偏移量 = len(所有预览)

                try:
                    结果 = run_pipeline(块文本, source_file=文件名)
                except (MemoryError, KeyboardInterrupt):
                    raise
                except Exception as e:
                    self.progress_update.emit(f"⚠ 第{i + 1}块 AI 识别失败，已跳过：{e}")
                    continue

                预览列表 = 结果.get("preview", [])
                标签列表 = 结果.get("tags", [])

                if not 预览列表:
                    continue

                # 为每个预览条目添加全局序号（用于后续关联标签和操作映射）
                for p in 预览列表:
                    p["global_index"] = p.get("index", 0) + 偏移量

                # 调整标签的 resident_index，指向全局预览列表中的位置
                for t in 标签列表:
                    原始序号 = t.get("resident_index", 0)
                    t["resident_index"] = 原始序号 + 偏移量

                所有预览.extend(预览列表)
                所有标签.extend(标签列表)

            if not 所有预览:
                self.parse_error.emit(
                    "AI 未能从文档中识别出居民信息。\n"
                    "请检查文档内容是否包含姓名、地址、电话等居民数据。"
                )
                return

            self.progress_update.emit(f"识别完成，共找到 {len(所有预览)} 位居民")
            self.parse_done.emit(所有预览, 所有标签)

        except (MemoryError, KeyboardInterrupt):
            raise
        except Exception as e:
            self.parse_error.emit(f"处理文档时发生未知错误：{str(e)}")

    def _解析docx(self):
        """解析 .docx 文件，返回文本块列表。出错返回 None 并发信号。"""
        try:
            doc = read_docx(self.文件路径)
        except (MemoryError, KeyboardInterrupt):
            raise
        except Exception as e:
            self.parse_error.emit(f"读取 Word 文件失败：{str(e)}")
            return None

        if "error" in doc:
            self.parse_error.emit(doc["error"])
            return None

        文本块列表 = chunk_document(doc, chunk_size=20)
        if 文本块列表 and len(文本块列表) > 0 and 文本块列表[0].get("type") == "error":
            self.parse_error.emit(文本块列表[0]["text"])
            return None

        return 文本块列表

    def _解析xlsx(self):
        """解析 .xlsx 文件，每行拼接为一个文本块。出错返回 None 并发信号。"""
        try:
            data = read_excel(self.文件路径)
        except (MemoryError, KeyboardInterrupt):
            raise
        except Exception as e:
            self.parse_error.emit(f"读取 Excel 文件失败：{str(e)}")
            return None

        if "error" in data:
            self.parse_error.emit(data["error"])
            return None

        文本块列表 = []
        for sheet in data.get("sheets", []):
            表头 = sheet.get("headers", [])
            行列表 = sheet.get("rows", [])
            if not 表头 or not 行列表:
                continue
            for 行 in 行列表:
                片段列表 = []
                for i, 值 in enumerate(行):
                    列名 = 表头[i] if i < len(表头) else f"列{i + 1}"
                    片段列表.append(f"{列名}={值}")
                if 片段列表:
                    文本块列表.append({
                        "type": "excel_row",
                        "index": len(文本块列表),
                        "text": "，".join(片段列表),
                    })

        return 文本块列表


# ===========================================
# 后台工作线程：执行导入写入数据库
# ===========================================

class _ImportExecutor(QThread):
    """后台线程：调用 import_residents 写入数据库。"""

    progress_update = pyqtSignal(str)
    import_done = pyqtSignal(dict)
    import_error = pyqtSignal(str)

    def __init__(self, 确认列表, 文件名, 操作映射, 标签列表):
        super().__init__()
        self.确认列表 = 确认列表
        self.文件名 = 文件名
        self.操作映射 = 操作映射
        self.标签列表 = 标签列表

    def run(self):
        try:
            self.progress_update.emit("正在导入数据库…")
            结果 = import_residents(
                self.确认列表,
                source_file=self.文件名,
                action_map=self.操作映射,
                tags_list=self.标签列表,
            )
            self.import_done.emit(结果)
        except (MemoryError, KeyboardInterrupt):
            raise
        except Exception as e:
            self.import_error.emit(f"导入过程中发生错误：{str(e)}")


# ===========================================
# 工具函数
# ===========================================

def _打码电话(电话):
    """将电话号码打码显示，保留前3后4，如 138****5678。"""
    if not 电话 or not isinstance(电话, str):
        return 电话 or ""
    电话 = 电话.strip()
    if len(电话) >= 7:
        return 电话[:3] + "****" + 电话[-4:]
    return 电话[:1] + "****" if len(电话) > 1 else "****"


# ===========================================
# ImportPage —— 导入页面主类
# ===========================================

class ImportPage(QWidget):
    """文档导入页面。提供从文件到入库的完整流程。"""

    def __init__(self, parent=None):
        super().__init__(parent)

        # ---- 内部状态 ----
        self.当前文件路径 = ""
        self.预览数据列表 = []   # list[dict]，run_pipeline 返回的 preview
        self.标签列表 = []       # list[dict]，run_pipeline 返回的 tags
        self.工作线程 = None     # _ImportWorker 实例
        self.导入线程 = None     # _ImportExecutor 实例
        self._正在编辑电话行 = set()  # 记录正在编辑的电话行号，用于打码还原

        # ---- 搭建界面 ----
        self._搭建界面()

    # ==============================
    # 界面搭建
    # ==============================

    def _搭建界面(self):
        """创建所有控件并布局。"""
        主布局 = QVBoxLayout(self)
        主布局.setSpacing(12)
        主布局.setContentsMargins(20, 16, 20, 16)

        # 字体预设
        标题字体 = QFont("Microsoft YaHei", 12)
        小字字体 = QFont("Microsoft YaHei", 10)

        # ===== 1. 文件选择区 =====
        self.文件选择标签 = QLabel("选择要导入的文档（Word .docx 或 Excel .xlsx）")
        self.文件选择标签.setFont(标题字体)
        主布局.addWidget(self.文件选择标签)

        文件选择行 = QHBoxLayout()
        self.选择按钮 = QPushButton("选择文件…")
        self.选择按钮.setFont(QFont("Microsoft YaHei", 12))
        self.选择按钮.setMinimumHeight(36)
        self.选择按钮.clicked.connect(self._on_select_file)
        文件选择行.addWidget(self.选择按钮)
        文件选择行.addStretch()
        主布局.addLayout(文件选择行)

        self.路径显示标签 = QLabel("尚未选择文件")
        self.路径显示标签.setFont(QFont("Microsoft YaHei", 11))
        self.路径显示标签.setStyleSheet("color: #666666;")
        主布局.addWidget(self.路径显示标签)

        self.格式提示标签 = QLabel(
            "提示：.xls 文件请先在 Excel 中「另存为」.xlsx 格式后再导入"
        )
        self.格式提示标签.setFont(小字字体)
        self.格式提示标签.setStyleSheet("color: #999999;")
        主布局.addWidget(self.格式提示标签)

        分割线1 = QFrame()
        分割线1.setFrameShape(QFrame.Shape.HLine)
        分割线1.setFrameShadow(QFrame.Shadow.Sunken)
        主布局.addWidget(分割线1)

        # ===== 2. 操作按钮区 =====
        操作按钮行 = QHBoxLayout()

        self.开始导入按钮 = QPushButton("开始导入")
        self.开始导入按钮.setFont(QFont("Microsoft YaHei", 14, QFont.Weight.Bold))
        self.开始导入按钮.setMinimumHeight(44)
        self.开始导入按钮.setMinimumWidth(160)
        self.开始导入按钮.setStyleSheet("""
            QPushButton {
                background-color: #1976D2;
                color: white;
                border: none;
                border-radius: 6px;
                padding: 8px 24px;
            }
            QPushButton:hover {
                background-color: #1565C0;
            }
            QPushButton:pressed {
                background-color: #0D47A1;
            }
            QPushButton:disabled {
                background-color: #BDBDBD;
                color: #757575;
            }
        """)
        self.开始导入按钮.clicked.connect(self._on_start_import)
        操作按钮行.addWidget(self.开始导入按钮)
        操作按钮行.addStretch()
        主布局.addLayout(操作按钮行)

        # ===== 3. 进度显示区 =====
        self.进度标签 = QLabel("等待操作…")
        self.进度标签.setFont(QFont("Microsoft YaHei", 11))
        self.进度标签.setStyleSheet("color: #555555;")
        主布局.addWidget(self.进度标签)

        分割线2 = QFrame()
        分割线2.setFrameShape(QFrame.Shape.HLine)
        分割线2.setFrameShadow(QFrame.Shadow.Sunken)
        主布局.addWidget(分割线2)

        # ===== 4. 预览表格 =====
        self.表格 = QTableWidget()
        self.表格.setFont(QFont("Microsoft YaHei", 11))
        self.表格.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.表格.setEditTriggers(QAbstractItemView.EditTrigger.DoubleClicked)
        self.表格.setAlternatingRowColors(False)
        self.表格.cellDoubleClicked.connect(self._on_cell_double_click)
        self.表格.cellChanged.connect(self._on_cell_changed)
        主布局.addWidget(self.表格, stretch=1)

        # ===== 5. 确认操作区（初始隐藏）=====
        确认区布局 = QHBoxLayout()

        self.统计标签 = QLabel("")
        self.统计标签.setFont(QFont("Microsoft YaHei", 12))
        self.统计标签.setStyleSheet("color: #333333;")
        确认区布局.addWidget(self.统计标签)
        确认区布局.addStretch()

        # 【全部导入】按钮
        self.全部导入按钮 = QPushButton("全部导入")
        self.全部导入按钮.setFont(QFont("Microsoft YaHei", 12))
        self.全部导入按钮.setMinimumHeight(36)
        self.全部导入按钮.setStyleSheet("""
            QPushButton {
                background-color: #2E7D32;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 6px 20px;
            }
            QPushButton:hover {
                background-color: #1B5E20;
            }
            QPushButton:disabled {
                background-color: #BDBDBD;
                color: #757575;
            }
        """)
        self.全部导入按钮.clicked.connect(lambda: self._执行导入("add"))
        确认区布局.addWidget(self.全部导入按钮)

        # 【跳过重复导入】按钮
        self.跳过重复导入按钮 = QPushButton("跳过重复导入")
        self.跳过重复导入按钮.setFont(QFont("Microsoft YaHei", 12))
        self.跳过重复导入按钮.setMinimumHeight(36)
        self.跳过重复导入按钮.setStyleSheet("""
            QPushButton {
                background-color: #F57C00;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 6px 20px;
            }
            QPushButton:hover {
                background-color: #E65100;
            }
            QPushButton:disabled {
                background-color: #BDBDBD;
                color: #757575;
            }
        """)
        self.跳过重复导入按钮.clicked.connect(lambda: self._执行导入("skip_duplicate"))
        确认区布局.addWidget(self.跳过重复导入按钮)

        # 【取消】按钮
        self.取消按钮 = QPushButton("取消")
        self.取消按钮.setFont(QFont("Microsoft YaHei", 12))
        self.取消按钮.setMinimumHeight(36)
        self.取消按钮.clicked.connect(self._on_clear_preview)
        确认区布局.addWidget(self.取消按钮)

        主布局.addLayout(确认区布局)

        # 初始隐藏确认区
        self._设置确认区可见(False)

    # ==============================
    # 控件可见性
    # ==============================

    def _设置确认区可见(self, 可见):
        """显示或隐藏底部确认操作区。"""
        self.统计标签.setVisible(可见)
        self.全部导入按钮.setVisible(可见)
        self.跳过重复导入按钮.setVisible(可见)
        self.取消按钮.setVisible(可见)

    def _设置所有按钮启用(self, 启用):
        """批量控制所有按钮的启用状态。"""
        self.开始导入按钮.setEnabled(启用)
        self.选择按钮.setEnabled(启用)
        self.全部导入按钮.setEnabled(启用)
        self.跳过重复导入按钮.setEnabled(启用)

    # ==============================
    # 文件选择
    # ==============================

    def _on_select_file(self):
        """弹出文件选择对话框，筛选 .docx 和 .xlsx。"""
        文件路径, _ = QFileDialog.getOpenFileName(
            self,
            "选择要导入的文档",
            "",
            "文档文件 (*.docx *.xlsx);;Word 文档 (*.docx);;Excel 文档 (*.xlsx);;所有文件 (*)",
        )
        if 文件路径:
            self.当前文件路径 = 文件路径
            self.路径显示标签.setText(文件路径)
            self.路径显示标签.setStyleSheet("color: #1976D2;")
            self.开始导入按钮.setEnabled(True)

    # ==============================
    # 开始导入（AI 识别阶段）
    # ==============================

    def _on_start_import(self):
        """点击「开始导入」按钮：启动后台线程进行文档解析和 AI 识别。"""
        try:
            if not self.当前文件路径:
                QMessageBox.warning(self, "提示", "请先选择一个文档文件")
                return

            if not os.path.exists(self.当前文件路径):
                QMessageBox.warning(self, "提示", "文件不存在，请重新选择")
                return

            # 清空旧数据并更新界面状态
            self._on_clear_preview()
            self.开始导入按钮.setEnabled(False)
            self.开始导入按钮.setText("处理中…")
            self.选择按钮.setEnabled(False)

            # 启动工作线程
            self.工作线程 = _ImportWorker(self.当前文件路径)
            self.工作线程.progress_update.connect(self._on_progress_update)
            self.工作线程.parse_done.connect(self._on_parse_done)
            self.工作线程.parse_error.connect(self._on_parse_error)
            self.工作线程.finished.connect(self._on_work_thread_done)
            self.工作线程.start()
        except Exception as e:
            import traceback
            traceback.print_exc()
            self._设置所有按钮启用(True)
            self.开始导入按钮.setText("开始导入")
            QMessageBox.warning(self, "处理错误", f"启动导入时发生异常：{e}")

    def _on_progress_update(self, 文字):
        """更新进度标签。"""
        try:
            self.进度标签.setText(文字)
        except Exception:
            pass

    def _on_parse_done(self, 预览数据, 标签数据):
        """AI 识别完成：将结果填入预览表格。"""
        try:
            self.预览数据列表 = 预览数据
            self.标签列表 = 标签数据

            if not 预览数据:
                self.进度标签.setText("AI 未识别到居民信息")
                return

            self._填充预览表格()

            重复数 = sum(1 for p in 预览数据 if p.get("has_duplicate"))
            self.统计标签.setText(
                f"共识别到 {len(预览数据)} 条居民记录，其中 {重复数} 条疑似重复"
            )
            self._设置确认区可见(True)
        except Exception as e:
            import traceback
            traceback.print_exc()
            self._设置所有按钮启用(True)
            self.开始导入按钮.setText("开始导入")
            QMessageBox.warning(self, "处理错误", f"显示预览时发生异常：{e}")

    def _on_parse_error(self, 错误信息):
        """AI 识别失败时弹窗提示。"""
        try:
            self.进度标签.setText("处理失败")
            QMessageBox.warning(self, "导入失败", 错误信息)
        except Exception:
            pass

    def _on_work_thread_done(self):
        """工作线程结束后的界面恢复。"""
        try:
            self.开始导入按钮.setEnabled(True)
            self.开始导入按钮.setText("开始导入")
            self.选择按钮.setEnabled(True)
            self.工作线程 = None
        except Exception:
            self._设置所有按钮启用(True)
            self.开始导入按钮.setText("开始导入")

    # ==============================
    # 填充预览表格
    # ==============================

    def _填充预览表格(self):
        """将预览数据填充到 QTableWidget 中显示。"""
        表头 = ["姓名", "性别", "年龄", "住址", "电话", "标签", "是否重复", "操作"]
        self.表格.setColumnCount(len(表头))
        self.表格.setHorizontalHeaderLabels(表头)
        self.表格.setRowCount(len(self.预览数据列表))

        # 表头加粗
        表头字体 = QFont("Microsoft YaHei", 11, QFont.Weight.Bold)
        self.表格.horizontalHeader().setFont(表头字体)

        # 列宽
        列宽映射 = {0: 80, 1: 50, 2: 50, 3: 180, 4: 110, 5: 120, 6: 80, 7: 90}
        for 列号, 宽度 in 列宽映射.items():
            self.表格.setColumnWidth(列号, 宽度)
        # 住址列自动拉伸
        self.表格.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)

        # 背景色预设
        黄色背景 = QBrush(QColor("#FFF9C4"))
        白色背景 = QBrush(QColor("#FFFFFF"))
        绿色字体 = QBrush(QColor("#2E7D32"))
        红色字体 = QBrush(QColor("#C62828"))

        for 行号, 条目 in enumerate(self.预览数据列表):
            数据 = 条目.get("data", {})
            有重复 = 条目.get("has_duplicate", False)
            不确定字段 = 条目.get("uncertain_fields", [])
            全局序号 = 条目.get("global_index", 行号)

            # 行背景
            行背景 = 黄色背景 if 有重复 else 白色背景

            # 获取该居民关联的标签文本
            该居民标签 = []
            for t in self.标签列表:
                if t.get("resident_index") == 全局序号:
                    标签名 = t.get("tag_name", "")
                    if 标签名:
                        该居民标签.append(标签名)

            # 防御：如果 data 字段为 None 或不是 dict，替换为空 dict
            if not isinstance(数据, dict):
                数据 = {}

            # 逐列填充
            字段映射 = {
                0: "name",
                1: "gender",
                2: "age",
                3: "address",
                4: "phone",
            }

            for 列号, 字段名 in 字段映射.items():
                值 = 数据.get(字段名)
                if 值 is None:
                    值 = ""

                if 字段名 == "phone":
                    原始电话 = str(值)
                    单元格 = QTableWidgetItem(_打码电话(原始电话))
                    单元格.setData(Qt.ItemDataRole.UserRole, 原始电话)
                else:
                    单元格 = QTableWidgetItem(str(值))

                单元格.setBackground(行背景)

                # 不确定字段用斜体 + 提示
                if 字段名 in 不确定字段 or (字段名 == "age" and "birth_date" in 不确定字段):
                    斜体 = QFont("Microsoft YaHei", 11)
                    斜体.setItalic(True)
                    单元格.setFont(斜体)
                    单元格.setToolTip("AI 不确定此字段，建议人工核对")

                self.表格.setItem(行号, 列号, 单元格)

            # 标签列（第5列）
            标签文本 = "、".join(该居民标签) if 该居民标签 else ""
            标签单元格 = QTableWidgetItem(标签文本)
            标签单元格.setBackground(行背景)
            self.表格.setItem(行号, 5, 标签单元格)

            # 是否重复列（第6列）
            if 有重复:
                重复文本 = "是（疑似）"
                字体色 = 红色字体
            else:
                重复文本 = "否"
                字体色 = 绿色字体
            重复单元格 = QTableWidgetItem(重复文本)
            重复单元格.setBackground(行背景)
            重复单元格.setForeground(字体色)
            self.表格.setItem(行号, 6, 重复单元格)

            # 操作列（第7列）—— 下拉选择框
            操作下拉 = QComboBox()
            操作下拉.setFont(QFont("Microsoft YaHei", 11))
            操作下拉.addItems(["新增", "跳过", "覆盖"])
            if 有重复:
                # 有重复的记录默认选"覆盖"
                操作下拉.setCurrentIndex(2)
            else:
                # 无重复默认选"新增"
                操作下拉.setCurrentIndex(0)
            self.表格.setCellWidget(行号, 7, 操作下拉)

    # ==============================
    # 从表格读取用户修改后的数据
    # ==============================

    def _从表格读取行数据(self, 行号):
        """读取某一行的数据，将用户在表格中的修改合并到原始数据中。"""
        条目 = self.预览数据列表[行号]
        原始数据 = 条目.get("data") or {}
        if not isinstance(原始数据, dict):
            原始数据 = {}
        数据 = dict(原始数据)  # 复制，不修改原始数据

        # 防御：确保表格列数足够
        if self.表格.columnCount() == 0:
            return 数据

        # 可编辑列的字段映射
        字段映射 = {
            0: "name",
            1: "gender",
            2: "age",
            3: "address",
            4: "phone",
        }

        for 列号, 字段名 in 字段映射.items():
            # 列号超出表格列数时跳过（表格未初始化或列数不足）
            if 列号 >= self.表格.columnCount():
                continue
            单元格 = self.表格.item(行号, 列号)
            if 单元格 is None:
                # 单元格不存在，保留原始数据中的值
                continue
            # 电话列优先从 UserRole 读取原始值（避免读到打码后的值）
            if 字段名 == "phone":
                raw = 单元格.data(Qt.ItemDataRole.UserRole)
                if raw:
                    数据[字段名] = raw
                else:
                    数据[字段名] = 单元格.text().strip()
            else:
                数据[字段名] = 单元格.text().strip()

        return 数据

    # ==============================
    # 电话打码相关
    # ==============================

    def _on_cell_double_click(self, 行号, 列号):
        """双击单元格时的处理。电话列显示完整号码供查看/编辑。"""
        if 列号 == 4:  # 电话列
            item = self.表格.item(行号, 列号)
            if item:
                raw = item.data(Qt.ItemDataRole.UserRole)
                if raw:
                    self._正在编辑电话行.add(行号)
                    self.表格.blockSignals(True)
                    item.setText(raw)
                    self.表格.blockSignals(False)

    def _on_cell_changed(self, 行号, 列号):
        """单元格内容改变时的处理。电话列编辑完成后重新打码。"""
        if 列号 == 4 and 行号 in self._正在编辑电话行:
            self._重新打码电话行(行号)

    def _重新打码电话行(self, 行号):
        """将指定行的电话列重新打码显示。"""
        self._正在编辑电话行.discard(行号)
        item = self.表格.item(行号, 4)
        if item:
            raw = item.text().strip()
            item.setData(Qt.ItemDataRole.UserRole, raw)
            masked = _打码电话(raw)
            self.表格.blockSignals(True)
            item.setText(masked)
            self.表格.blockSignals(False)

    # ==============================
    # 执行导入（写入数据库）
    # ==============================

    def _执行导入(self, 模式):
        """
        构建确认列表和操作映射，启动后台线程写入数据库。

        模式：
            "add"            — 全部强制新增（即使有重复）
            "skip_duplicate" — 重复的行设为"跳过"，非重复的行设为"新增"
            用户也可以在下拉框中手动选择"跳过"或"覆盖"
        """
        try:
            if not self.预览数据列表:
                QMessageBox.warning(self, "提示", "没有可导入的数据")
                return

            确认列表 = []
            操作映射 = {}

            for 行号, 条目 in enumerate(self.预览数据列表):
                数据 = self._从表格读取行数据(行号)
                有重复 = 条目.get("has_duplicate", False)

                # 读取用户在下拉框中的选择
                操作控件 = self.表格.cellWidget(行号, 7)
                if isinstance(操作控件, QComboBox):
                    用户选择 = 操作控件.currentText()
                else:
                    用户选择 = "新增"

                # 确定最终操作
                if 模式 == "skip_duplicate" and 有重复:
                    实际操作 = "skip"
                elif 用户选择 == "跳过":
                    实际操作 = "skip"
                elif 用户选择 == "覆盖":
                    # 覆盖需要 duplicate_id（取自查重结果的第一条）
                    重复记录列表 = 条目.get("duplicates", [])
                    if 重复记录列表 and len(重复记录列表) > 0:
                        数据["duplicate_id"] = 重复记录列表[0].get("id")
                    实际操作 = "overwrite"
                else:
                    实际操作 = "add"

                确认列表.append(数据)
                操作映射[行号] = 实际操作

            # 禁用按钮
            self._设置所有按钮启用(False)
            self.进度标签.setText("正在写入数据库…")

            文件名 = os.path.basename(self.当前文件路径)

            self.导入线程 = _ImportExecutor(确认列表, 文件名, 操作映射, self.标签列表)
            self.导入线程.progress_update.connect(self._on_progress_update)
            self.导入线程.import_done.connect(self._on_import_done)
            self.导入线程.import_error.connect(self._on_import_error)
            self.导入线程.finished.connect(self._on_import_thread_done)
            self.导入线程.start()
        except Exception as e:
            import traceback
            traceback.print_exc()
            self._设置所有按钮启用(True)
            self.开始导入按钮.setText("开始导入")
            QMessageBox.warning(self, "处理错误", f"执行导入时发生异常：{e}")

    def _on_import_done(self, 结果):
        """导入成功：显示统计结果。"""
        try:
            新增 = 结果.get("imported", 0)
            更新 = 结果.get("updated", 0)
            跳过 = 结果.get("skipped", 0)
            错误列表 = 结果.get("errors", [])

            信息 = f"导入完成！\n\n新增 {新增} 条，更新 {更新} 条，跳过 {跳过} 条"

            if 错误列表:
                QMessageBox.warning(self, "导入结果（有异常）", 信息)
                # 显示错误详情（最多5条）
                详情文本 = "\n".join(错误列表[:5])
                if len(错误列表) > 5:
                    详情文本 += f"\n… 还有 {len(错误列表) - 5} 条错误"
                QMessageBox.warning(self, "异常详情", 详情文本)
            else:
                QMessageBox.information(self, "导入结果", 信息)

            self._on_clear_preview()
        except Exception as e:
            import traceback
            traceback.print_exc()
            self._设置所有按钮启用(True)
            self.开始导入按钮.setText("开始导入")
            QMessageBox.warning(self, "处理错误", f"显示导入结果时发生异常：{e}")

    def _on_import_error(self, 错误信息):
        """导入失败：弹窗提示。"""
        try:
            QMessageBox.warning(self, "导入失败", 错误信息)
        except Exception:
            pass

    def _on_import_thread_done(self):
        """导入线程结束后的界面恢复。"""
        try:
            self._设置所有按钮启用(True)
            self.进度标签.setText("等待操作…")
            self.导入线程 = None
        except Exception:
            self._设置所有按钮启用(True)
            self.开始导入按钮.setText("开始导入")

    # ==============================
    # 清空预览
    # ==============================

    def _on_clear_preview(self):
        """清空预览表格和所有相关状态。"""
        self.预览数据列表 = []
        self.标签列表 = []
        self.表格.setRowCount(0)
        self.表格.setColumnCount(0)
        self._正在编辑电话行.clear()
        self.统计标签.setText("")
        self.进度标签.setText("等待操作…")
        self._设置确认区可见(False)
