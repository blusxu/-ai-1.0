"""
居民列表页面 — ListPage(QWidget)
功能：搜索居民、表格展示、分页、导出Excel、档案详情弹窗
"""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QComboBox, QPushButton, QTableWidget, QTableWidgetItem,
    QDialog, QFormLayout, QScrollArea, QGroupBox, QMessageBox,
    QFileDialog, QHeaderView, QFrame, QSizePolicy,
)
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QFont

from db.db_operations import (
    search_residents, count_residents, get_resident,
    get_tags, get_extra_fields, get_all_tag_names,
    add_tag, add_custom_tag, confirm_tag,
)

每页条数 = 50


# ============================================================
# 身份证打码函数
# ============================================================

def 打码身份证(id_card):
    """身份证号打码：保留前6位和后4位，中间用*替代。"""
    if not id_card or not isinstance(id_card, str):
        return id_card or ""
    if len(id_card) >= 8:
        return id_card[:6] + "********" + id_card[-4:]
    if len(id_card) > 3:
        return id_card[:2] + "****" + id_card[-1:]
    return "****"


# ============================================================
# 电话打码函数
# ============================================================

def 打码电话(phone):
    """电话号打码：保留前3位和后4位，中间用*替代，如 138****5678。"""
    if not phone or not isinstance(phone, str):
        return phone or ""
    phone = phone.strip()
    if len(phone) >= 8:
        return phone[:3] + "****" + phone[-4:]
    if len(phone) > 3:
        return phone[:2] + "****" + phone[-1:]
    return "****"


# ============================================================
# 创建标准字体（≥12pt，微软雅黑）
# ============================================================

def _标准字体(大小=12, 加粗=False):
    字体 = QFont("Microsoft YaHei", 大小)
    字体.setBold(加粗)
    return 字体


def _小字体(大小=11):
    return QFont("Microsoft YaHei", 大小)


# ============================================================
# 档案详情弹窗
# ============================================================

class 档案详情弹窗(QDialog):
    """居民档案详情弹窗，显示全部信息、标签、扩展字段。"""

    def __init__(self, 居民id, 父窗口=None):
        super().__init__(父窗口)
        self.居民id = 居民id
        self.居民数据 = {}
        self.标签列表 = []
        self.扩展字段列表 = []
        self.身份证已显示完整 = False
        self.电话已显示完整 = False
        self._加载数据()
        self._搭建界面()

    # ---------- 数据加载 ----------

    def _加载数据(self):
        """从数据库加载居民数据、标签、扩展字段。"""
        try:
            self.居民数据 = get_resident(self.居民id) or {}
        except Exception:
            self.居民数据 = {}
        try:
            self.标签列表 = get_tags(self.居民id)
        except Exception:
            self.标签列表 = []
        try:
            self.扩展字段列表 = get_extra_fields(self.居民id)
        except Exception:
            self.扩展字段列表 = []

    # ---------- 界面搭建 ----------

    def _搭建界面(self):
        """搭建弹窗的全部控件。"""
        姓名 = self.居民数据.get("name", "未知")
        self.setWindowTitle(f"居民档案 - {姓名}")
        self.resize(560, 680)
        self.setFont(_标准字体(12))

        根布局 = QVBoxLayout(self)
        根布局.setSpacing(10)

        # 滚动区域
        滚动区 = QScrollArea()
        滚动区.setWidgetResizable(True)
        滚动区.setFrameShape(QFrame.Shape.NoFrame)

        滚动内容 = QWidget()
        内容布局 = QVBoxLayout(滚动内容)
        内容布局.setSpacing(12)

        # ---- 基本信息 ----
        基本信息组 = QGroupBox("基本信息")
        基本信息组.setFont(_标准字体(13, 加粗=True))
        基本信息布局 = QFormLayout(基本信息组)
        基本信息布局.setSpacing(8)

        self._添加信息行(基本信息布局, "姓名", self.居民数据.get("name", ""))
        self._添加信息行(基本信息布局, "性别", self.居民数据.get("gender", ""))
        self._添加信息行(基本信息布局, "出生日期", str(self.居民数据.get("birth_date", "")))
        self._添加信息行(基本信息布局, "年龄", str(self.居民数据.get("age", "")))

        # 身份证（可点击切换打码/完整）
        self.身份证完整值 = self.居民数据.get("id_card", "") or ""
        身份证容器 = QWidget()
        身份证布局 = QHBoxLayout(身份证容器)
        身份证布局.setContentsMargins(0, 0, 0, 0)
        身份证布局.setSpacing(6)

        self.身份证标签 = QLabel(打码身份证(self.身份证完整值))
        self.身份证标签.setFont(_标准字体(12))
        身份证布局.addWidget(self.身份证标签)

        self.身份证眼睛按钮 = QPushButton("👁")
        self.身份证眼睛按钮.setFixedSize(30, 30)
        self.身份证眼睛按钮.setToolTip("点击查看完整身份证号")
        self.身份证眼睛按钮.clicked.connect(self._on_toggle_idcard)
        身份证布局.addWidget(self.身份证眼睛按钮)
        身份证布局.addStretch()

        基本信息布局.addRow("身份证", 身份证容器)
        内容布局.addWidget(基本信息组)

        # ---- 联系方式 ----
        联系方式组 = QGroupBox("联系方式")
        联系方式组.setFont(_标准字体(13, 加粗=True))
        联系方式布局 = QFormLayout(联系方式组)
        联系方式布局.setSpacing(8)

        # 电话（可点击切换打码/完整，同身份证处理方式）
        self.电话完整值 = str(self.居民数据.get("phone", ""))
        电话容器 = QWidget()
        电话布局 = QHBoxLayout(电话容器)
        电话布局.setContentsMargins(0, 0, 0, 0)
        电话布局.setSpacing(6)

        self.电话标签 = QLabel(打码电话(self.电话完整值))
        self.电话标签.setFont(_标准字体(12))
        电话布局.addWidget(self.电话标签)

        self.电话眼睛按钮 = QPushButton("👁")
        self.电话眼睛按钮.setFixedSize(30, 30)
        self.电话眼睛按钮.setToolTip("点击查看完整电话")
        self.电话眼睛按钮.clicked.connect(self._on_toggle_phone)
        电话布局.addWidget(self.电话眼睛按钮)
        电话布局.addStretch()

        联系方式布局.addRow("电话", 电话容器)

        self._添加信息行(联系方式布局, "住址", str(self.居民数据.get("address", "")))
        self._添加信息行(联系方式布局, "户籍地", str(self.居民数据.get("household", "")))
        self._添加信息行(联系方式布局, "网格", str(self.居民数据.get("grid_name", "")))

        内容布局.addWidget(联系方式组)

        # ---- 标签列表 ----
        标签组 = QGroupBox("标签列表")
        标签组.setFont(_标准字体(13, 加粗=True))
        标签组布局 = QVBoxLayout(标签组)
        标签组布局.setSpacing(6)

        if not self.标签列表:
            无标签提示 = QLabel("（暂无标签）")
            无标签提示.setStyleSheet("color: #999;")
            标签组布局.addWidget(无标签提示)
        else:
            for 标签 in self.标签列表:
                标签行 = self._创建标签行(标签)
                标签组布局.addLayout(标签行)

        内容布局.addWidget(标签组)

        # ---- 添加标签区域 ----
        添加标签容器 = QWidget()
        添加标签布局 = QHBoxLayout(添加标签容器)
        添加标签布局.setContentsMargins(0, 0, 0, 0)
        添加标签布局.setSpacing(6)

        self.新标签输入框 = QComboBox()
        self.新标签输入框.setEditable(True)
        self.新标签输入框.setMinimumWidth(180)
        self.新标签输入框.setFont(_标准字体(12))
        self._加载已有标签到下拉框()
        添加标签布局.addWidget(self.新标签输入框, 1)

        添加标签按钮 = QPushButton("+ 添加标签")
        添加标签按钮.setFont(_标准字体(12))
        添加标签按钮.clicked.connect(self._on_add_tag)
        添加标签布局.addWidget(添加标签按钮)

        添加标签布局.addStretch()
        内容布局.addWidget(添加标签容器)

        # ---- 扩展字段 ----
        if self.扩展字段列表:
            扩展组 = QGroupBox("扩展字段")
            扩展组.setFont(_标准字体(13, 加粗=True))
            扩展布局 = QFormLayout(扩展组)
            扩展布局.setSpacing(8)

            for 字段 in self.扩展字段列表:
                键 = 字段.get("field_key", "")
                值 = 字段.get("field_value", "")
                来源 = 字段.get("source_type", "")
                显示文本 = str(值) if 值 else ""
                if 来源 == "ai_guess":
                    显示文本 += "  ⚠"
                字段标签 = QLabel(显示文本)
                字段标签.setFont(_标准字体(12))
                字段标签.setWordWrap(True)
                扩展布局.addRow(f"{键}：", 字段标签)

            内容布局.addWidget(扩展组)

        内容布局.addStretch()
        滚动区.setWidget(滚动内容)
        根布局.addWidget(滚动区, 1)

        # ---- 关闭按钮 ----
        底部容器 = QWidget()
        底部布局 = QHBoxLayout(底部容器)
        底部布局.setContentsMargins(0, 5, 0, 0)
        底部布局.addStretch()

        关闭按钮 = QPushButton("关闭")
        关闭按钮.setFont(_标准字体(13))
        关闭按钮.setFixedWidth(100)
        关闭按钮.clicked.connect(self.close)
        底部布局.addWidget(关闭按钮)

        根布局.addWidget(底部容器)

    # ---------- 辅助方法 ----------

    def _添加信息行(self, 表单布局, 标签文本, 值文本):
        """向表单布局中添加一行只读信息。"""
        值标签 = QLabel(str(值文本) if 值文本 else "")
        值标签.setFont(_标准字体(12))
        值标签.setWordWrap(True)
        值标签.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        表单布局.addRow(f"{标签文本}：", 值标签)

    def _创建标签行(self, 标签):
        """创建单个标签的显示行，含来源标记和确认按钮。"""
        标签行 = QHBoxLayout()
        标签行.setSpacing(6)

        标签名 = 标签.get("tag_name", "")
        来源 = 标签.get("source_type", "")
        已确认 = 标签.get("confirmed", 0)
        置信度 = 标签.get("confidence", 1.0)
        依据 = 标签.get("evidence", "")

        # 来源 → 颜色
        if 来源 == "document":
            来源色 = "#2a7d2a"
            来源图标 = "📄"
            来源名 = "文档"
        elif 来源 == "ai_guess":
            来源色 = "#e67e22"
            来源图标 = "🤖"
            来源名 = "AI推测"
        else:
            来源色 = "#2980b9"
            来源图标 = "✋"
            来源名 = "手动"

        标签文本控件 = QLabel(f"{来源图标} {标签名}")
        标签文本控件.setFont(_标准字体(12, 加粗=True))
        标签文本控件.setStyleSheet(f"color: {来源色};")
        标签行.addWidget(标签文本控件)

        # 来源标记
        来源标记 = QLabel(f"[{来源名}]")
        来源标记.setFont(_小字体(9))
        来源标记.setStyleSheet(f"color: {来源色};")
        标签行.addWidget(来源标记)

        # AI未确认标签：显示警告和确认按钮
        if 来源 == "ai_guess" and not 已确认:
            警告标记 = QLabel("⚠ AI推测（未确认）")
            警告标记.setFont(_小字体(10))
            警告标记.setStyleSheet("color: #e67e22;")
            提示文本 = f"置信度: {置信度}"
            if 依据:
                提示文本 += f"\n依据: {依据}"
            警告标记.setToolTip(提示文本)
            标签行.addWidget(警告标记)

            确认按钮 = QPushButton("确认")
            确认按钮.setFont(_小字体(11))
            确认按钮.setFixedWidth(50)
            标签id = 标签.get("id")
            确认按钮.clicked.connect(
                lambda checked, tid=标签id: self._确认标签(tid)
            )
            标签行.addWidget(确认按钮)

        标签行.addStretch()
        return 标签行

    def _加载已有标签到下拉框(self):
        """加载标签字典到下拉框供选择。"""
        try:
            已有标签 = get_all_tag_names()
            self.新标签输入框.clear()
            self.新标签输入框.addItem("")  # 空项，提示用户输入
            for item in 已有标签:
                标签名 = item.get("tag_name", "")
                if 标签名 and self.新标签输入框.findText(标签名) == -1:
                    self.新标签输入框.addItem(标签名)
        except Exception:
            import traceback
            traceback.print_exc()

    # ---------- 事件处理 ----------

    def _on_toggle_idcard(self):
        """点击眼睛按钮切换身份证打码/完整显示。"""
        self.身份证已显示完整 = not self.身份证已显示完整
        if self.身份证已显示完整:
            self.身份证标签.setText(self.身份证完整值)
            self.身份证眼睛按钮.setText("🙈")
            self.身份证眼睛按钮.setToolTip("点击隐藏完整身份证号")
        else:
            self.身份证标签.setText(打码身份证(self.身份证完整值))
            self.身份证眼睛按钮.setText("👁")
            self.身份证眼睛按钮.setToolTip("点击查看完整身份证号")

    def _on_toggle_phone(self):
        """点击眼睛按钮切换电话打码/完整显示。"""
        self.电话已显示完整 = not self.电话已显示完整
        if self.电话已显示完整:
            self.电话标签.setText(self.电话完整值)
            self.电话眼睛按钮.setText("🙈")
            self.电话眼睛按钮.setToolTip("点击隐藏完整电话")
        else:
            self.电话标签.setText(打码电话(self.电话完整值))
            self.电话眼睛按钮.setText("👁")
            self.电话眼睛按钮.setToolTip("点击查看完整电话")

    def _确认标签(self, 标签id):
        """确认一个AI推测的标签。"""
        try:
            成功 = confirm_tag(标签id)
            if 成功:
                QMessageBox.information(self, "完成", "标签已确认为可信。")
                self._重新加载界面()
            else:
                QMessageBox.information(self, "提示", "该标签已经确认过了。")
        except Exception as e:
            QMessageBox.warning(self, "错误", f"确认标签失败：\n{e}")

    def _on_add_tag(self):
        """为当前居民添加一个手动标签。"""
        标签名 = self.新标签输入框.currentText().strip()
        if not 标签名:
            QMessageBox.warning(self, "提示", "请输入或选择一个标签名。")
            return

        try:
            # 先确保标签在标签字典中存在
            add_custom_tag(标签名)
            # 再为居民打上手动标签
            结果 = add_tag(self.居民id, 标签名, source_type="manual", confidence=1.0)
            if 结果 and 结果 > 0:
                QMessageBox.information(self, "完成", f"已添加标签「{标签名}」。")
                self._重新加载界面()
            else:
                QMessageBox.warning(self, "失败", "添加标签失败，请检查居民是否存在。")
        except Exception as e:
            QMessageBox.warning(self, "错误", f"添加标签失败：\n{e}")

    def _重新加载界面(self):
        """刷新弹窗内容（重新加载数据并重建界面）。"""
        # 清除旧内容
        旧布局 = self.layout()
        if 旧布局 is not None:
            self._清空布局(旧布局)
        # 重新加载
        self._加载数据()
        self._搭建界面()

    def _清空布局(self, 布局):
        """递归清空布局中的所有控件。"""
        while 布局.count():
            子项 = 布局.takeAt(0)
            子控件 = 子项.widget()
            if 子控件 is not None:
                子控件.deleteLater()
            子布局 = 子项.layout()
            if 子布局 is not None:
                self._清空布局(子布局)


# ============================================================
# 居民列表页面
# ============================================================

class ListPage(QWidget):
    """居民列表页面：搜索栏 + 表格 + 分页 + 导出。"""

    def __init__(self, 父窗口=None):
        super().__init__(父窗口)
        self.setFont(_标准字体(12))

        # 分页状态
        self.当前页 = 1
        self.总人数 = 0
        self.搜索结果 = []

        # 排序状态
        self.排序列 = -1
        self.排序升序 = True

        # 当前搜索条件缓存（用于排序后保持条件一致）
        self.当前搜索条件 = {}

        self._搭建界面()
        self._刷新数据()

    # ================================================================
    # 界面搭建
    # ================================================================

    def _搭建界面(self):
        """搭建整个页面的布局。"""
        主布局 = QVBoxLayout(self)
        主布局.setSpacing(10)
        主布局.setContentsMargins(16, 16, 16, 16)

        # ---- 搜索栏 ----
        搜索栏 = QHBoxLayout()
        搜索栏.setSpacing(8)

        # 姓名
        姓名标签 = QLabel("姓名：")
        姓名标签.setFont(_标准字体(12))
        搜索栏.addWidget(姓名标签)

        self.姓名输入框 = QLineEdit()
        self.姓名输入框.setPlaceholderText("输入姓名…")
        self.姓名输入框.setFont(_标准字体(12))
        self.姓名输入框.setFixedWidth(130)
        self.姓名输入框.returnPressed.connect(self._on_do_search)
        搜索栏.addWidget(self.姓名输入框)

        # 性别
        性别标签 = QLabel("性别：")
        性别标签.setFont(_标准字体(12))
        搜索栏.addWidget(性别标签)

        self.性别下拉框 = QComboBox()
        self.性别下拉框.setFont(_标准字体(12))
        self.性别下拉框.addItems(["全部", "男", "女"])
        self.性别下拉框.setFixedWidth(70)
        搜索栏.addWidget(self.性别下拉框)

        # 年龄范围
        年龄标签 = QLabel("年龄：")
        年龄标签.setFont(_标准字体(12))
        搜索栏.addWidget(年龄标签)

        self.年龄从输入框 = QLineEdit()
        self.年龄从输入框.setPlaceholderText("从")
        self.年龄从输入框.setFont(_标准字体(12))
        self.年龄从输入框.setFixedWidth(50)
        搜索栏.addWidget(self.年龄从输入框)

        年龄分隔符 = QLabel("—")
        年龄分隔符.setFont(_标准字体(12))
        搜索栏.addWidget(年龄分隔符)

        self.年龄到输入框 = QLineEdit()
        self.年龄到输入框.setPlaceholderText("到")
        self.年龄到输入框.setFont(_标准字体(12))
        self.年龄到输入框.setFixedWidth(50)
        搜索栏.addWidget(self.年龄到输入框)

        # 标签筛选
        标签筛选标签 = QLabel("标签：")
        标签筛选标签.setFont(_标准字体(12))
        搜索栏.addWidget(标签筛选标签)

        self.标签筛选下拉框 = QComboBox()
        self.标签筛选下拉框.setFont(_标准字体(12))
        self.标签筛选下拉框.addItem("全部标签")
        self.标签筛选下拉框.setFixedWidth(130)
        搜索栏.addWidget(self.标签筛选下拉框)

        # 搜索按钮
        self.搜索按钮 = QPushButton("搜索")
        self.搜索按钮.setFont(_标准字体(12))
        self.搜索按钮.clicked.connect(self._on_do_search)
        搜索栏.addWidget(self.搜索按钮)

        # 显示全部按钮
        self.显示全部按钮 = QPushButton("显示全部")
        self.显示全部按钮.setFont(_标准字体(12))
        self.显示全部按钮.clicked.connect(self._on_show_all)
        搜索栏.addWidget(self.显示全部按钮)

        搜索栏.addStretch()
        主布局.addLayout(搜索栏)

        # ---- 搜索结果标签 ----
        self.搜索结果标签 = QLabel("共找到 0 人")
        self.搜索结果标签.setFont(_标准字体(12))
        self.搜索结果标签.setStyleSheet("color: #555;")
        主布局.addWidget(self.搜索结果标签)

        # ---- 居民表格 ----
        self.表格 = QTableWidget()
        self.表格.setFont(_标准字体(12))
        self.表格.setColumnCount(8)
        self.表格.setHorizontalHeaderLabels([
            "姓名", "性别", "年龄", "住址", "电话", "身份证", "标签", "来源文件"
        ])
        self.表格.horizontalHeader().setFont(_标准字体(12, 加粗=True))
        self.表格.horizontalHeader().setStretchLastSection(True)
        self.表格.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.表格.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.表格.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.表格.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.表格.setAlternatingRowColors(True)
        self.表格.verticalHeader().setVisible(False)
        self.表格.setSortingEnabled(False)  # 用自己的排序逻辑

        # 双击打开档案详情
        self.表格.doubleClicked.connect(self._on_open_profile)
        # 点击表头排序
        self.表格.horizontalHeader().sectionClicked.connect(self._on_header_sort)

        # 设置列宽
        self.表格.setColumnWidth(0, 80)   # 姓名
        self.表格.setColumnWidth(1, 50)   # 性别
        self.表格.setColumnWidth(2, 55)   # 年龄
        self.表格.setColumnWidth(3, 200)  # 住址
        self.表格.setColumnWidth(4, 130)  # 电话
        self.表格.setColumnWidth(5, 180)  # 身份证
        self.表格.setColumnWidth(6, 160)  # 标签

        主布局.addWidget(self.表格, 1)

        # ---- 分页栏 ----
        分页栏 = QHBoxLayout()
        分页栏.setSpacing(12)
        分页栏.addStretch()

        self.上一页按钮 = QPushButton("上一页")
        self.上一页按钮.setFont(_标准字体(12))
        self.上一页按钮.clicked.connect(self._on_prev_page)
        self.上一页按钮.setFixedWidth(80)
        分页栏.addWidget(self.上一页按钮)

        self.分页标签 = QLabel("第1页 / 共1页")
        self.分页标签.setFont(_标准字体(12))
        self.分页标签.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.分页标签.setFixedWidth(150)
        分页栏.addWidget(self.分页标签)

        self.下一页按钮 = QPushButton("下一页")
        self.下一页按钮.setFont(_标准字体(12))
        self.下一页按钮.clicked.connect(self._on_next_page)
        self.下一页按钮.setFixedWidth(80)
        分页栏.addWidget(self.下一页按钮)

        分页栏.addStretch()
        主布局.addLayout(分页栏)

        # ---- 底部操作栏 ----
        操作栏 = QHBoxLayout()
        操作栏.setSpacing(10)
        操作栏.addStretch()

        self.导出按钮 = QPushButton("导出Excel")
        self.导出按钮.setFont(_标准字体(12))
        self.导出按钮.clicked.connect(self._on_export_excel)
        操作栏.addWidget(self.导出按钮)

        self.打开详情按钮 = QPushButton("打开档案详情")
        self.打开详情按钮.setFont(_标准字体(12))
        self.打开详情按钮.clicked.connect(self._on_open_selected)
        操作栏.addWidget(self.打开详情按钮)

        主布局.addLayout(操作栏)

        # 初始化标签筛选下拉框
        self._加载标签筛选()

    # ================================================================
    # 数据加载
    # ================================================================

    def _加载标签筛选(self):
        """从数据库加载标签字典到筛选下拉框。"""
        try:
            标签列表 = get_all_tag_names()
            for item in 标签列表:
                标签名 = item.get("tag_name", "")
                if 标签名 and self.标签筛选下拉框.findText(标签名) == -1:
                    self.标签筛选下拉框.addItem(标签名)
        except Exception:
            import traceback
            traceback.print_exc()

    def _获取搜索条件(self):
        """从搜索栏控件读取搜索条件。返回字典。"""
        条件 = {}

        姓名 = self.姓名输入框.text().strip()
        if 姓名:
            条件["name"] = 姓名

        性别 = self.性别下拉框.currentText()
        if 性别 != "全部":
            条件["gender"] = 性别

        年龄从文本 = self.年龄从输入框.text().strip()
        if 年龄从文本:
            try:
                条件["min_age"] = int(年龄从文本)
            except ValueError:
                pass

        年龄到文本 = self.年龄到输入框.text().strip()
        if 年龄到文本:
            try:
                条件["max_age"] = int(年龄到文本)
            except ValueError:
                pass

        标签 = self.标签筛选下拉框.currentText()
        if 标签 and 标签 != "全部标签":
            条件["tag_name"] = 标签

        return 条件

    def _刷新数据(self):
        """从数据库查询数据并刷新表格和分页。"""
        try:
            条件 = self._获取搜索条件()
            self.当前搜索条件 = 条件

            # 查总数
            self.总人数 = count_residents(**条件)

            # 查当前页数据
            总页数 = max(1, (self.总人数 + 每页条数 - 1) // 每页条数)
            if self.当前页 > 总页数:
                self.当前页 = 总页数

            offset = (self.当前页 - 1) * 每页条数
            查询条件 = dict(条件)
            查询条件["limit"] = 每页条数
            查询条件["offset"] = offset
            self.搜索结果 = search_residents(**查询条件)

            # 填充表格
            self._填充表格()

            # 更新UI
            self.搜索结果标签.setText(f"共找到 {self.总人数} 人")
            self.分页标签.setText(f"第{self.当前页}页 / 共{总页数}页")
            self.上一页按钮.setEnabled(self.当前页 > 1)
            self.下一页按钮.setEnabled(self.当前页 < 总页数)

        except Exception as e:
            QMessageBox.warning(self, "数据库错误", f"查询居民数据时出错：\n{e}")

    def _批量获取标签(self, 居民id列表):
        """批量查询所有居民的标签，避免N+1查询问题。

        用一条 SQL（WHERE resident_id IN (...)）查询所有标签，
        在内存中按 resident_id 分组后返回。
        """
        if not 居民id列表:
            return {}
        try:
            from db.database import get_connection
            placeholders = ",".join(["?" for _ in 居民id列表])
            conn = get_connection()
            try:
                sql = (
                    "SELECT * FROM tag WHERE resident_id IN ({placeholders}) "
                    "ORDER BY created_at DESC"
                ).replace("{placeholders}", placeholders)
                rows = conn.execute(sql, 居民id列表).fetchall()
                result = {}
                for row in rows:
                    d = dict(row)
                    rid = d.get("resident_id")
                    if rid not in result:
                        result[rid] = []
                    result[rid].append(d)
                return result
            finally:
                conn.close()
        except Exception:
            import traceback
            traceback.print_exc()
            return {}

    def _填充表格(self):
        """将 self.搜索结果 填充到表格控件中。"""
        self.表格.setRowCount(0)
        行数 = len(self.搜索结果)
        if 行数 == 0:
            return

        self.表格.setRowCount(行数)

        # ---- 批量预加载所有标签（避免N+1查询） ----
        居民id列表 = [
            居民.get("id")
            for 居民 in self.搜索结果
            if 居民.get("id") is not None
        ]
        标签字典 = self._批量获取标签(居民id列表)

        for 行号, 居民 in enumerate(self.搜索结果):
            居民id = 居民.get("id")

            # 列0: 姓名（存储居民id到UserRole）
            姓名 = str(居民.get("name", ""))
            姓名项 = QTableWidgetItem(姓名)
            姓名项.setData(Qt.ItemDataRole.UserRole, 居民id)
            姓名项.setFont(_标准字体(12))
            self.表格.setItem(行号, 0, 姓名项)

            # 列1: 性别
            性别项 = QTableWidgetItem(str(居民.get("gender", "")))
            性别项.setFont(_标准字体(12))
            self.表格.setItem(行号, 1, 性别项)

            # 列2: 年龄
            年龄 = 居民.get("age")
            年龄文本 = str(年龄) if 年龄 is not None else ""
            年龄项 = QTableWidgetItem(年龄文本)
            年龄项.setFont(_标准字体(12))
            self.表格.setItem(行号, 2, 年龄项)

            # 列3: 住址
            住址项 = QTableWidgetItem(str(居民.get("address", "")))
            住址项.setFont(_标准字体(12))
            self.表格.setItem(行号, 3, 住址项)

            # 列4: 电话（默认打码 + 眼睛按钮切换）
            电话完整值 = str(居民.get("phone", ""))
            self._设置电话单元格(行号, 4, 电话完整值)

            # 列5: 身份证（打码 + 眼睛按钮）
            身份证完整 = 居民.get("id_card", "") or ""
            self._设置身份证单元格(行号, 5, 身份证完整)

            # 列6: 标签（从批量查询结果中获取）
            try:
                if 居民id is not None and 居民id in 标签字典:
                    标签列表 = 标签字典[居民id]
                else:
                    标签列表 = []
                if 标签列表:
                    标签名列表 = [t.get("tag_name", "") for t in 标签列表[:5]]
                    标签文本 = "、".join(标签名列表)
                    if len(标签列表) > 5:
                        标签文本 += f" …共{len(标签列表)}个"
                else:
                    标签文本 = ""
            except Exception:
                import traceback
                traceback.print_exc()
                标签文本 = ""
            标签项 = QTableWidgetItem(标签文本)
            标签项.setFont(_标准字体(12))
            self.表格.setItem(行号, 6, 标签项)

            # 列7: 来源文件
            来源文件项 = QTableWidgetItem(str(居民.get("source_file", "")))
            来源文件项.setFont(_标准字体(12))
            self.表格.setItem(行号, 7, 来源文件项)

            # 设置行高
            self.表格.setRowHeight(行号, 36)

    def _设置身份证单元格(self, 行号, 列号, 身份证完整值):
        """在单元格内放置打码标签 + 眼睛切换按钮。"""
        单元格容器 = QWidget()
        单元格布局 = QHBoxLayout(单元格容器)
        单元格布局.setContentsMargins(4, 2, 4, 2)
        单元格布局.setSpacing(4)

        身份证标签 = QLabel(打码身份证(身份证完整值))
        身份证标签.setFont(_标准字体(12))
        身份证标签.setMinimumWidth(140)
        身份证标签.setStyleSheet("color: #333;")
        单元格布局.addWidget(身份证标签)

        眼睛按钮 = QPushButton("👁")
        眼睛按钮.setFixedSize(28, 28)
        眼睛按钮.setToolTip("点击查看完整身份证号")
        眼睛按钮.setFont(_小字体(14))
        # 用闭包保存按钮和标签的引用，实现点击切换
        眼睛按钮.clicked.connect(
            lambda checked, btn=眼睛按钮, lbl=身份证标签, full=身份证完整值:
            self._切换单元格身份证(btn, lbl, full)
        )
        单元格布局.addWidget(眼睛按钮)

        self.表格.setCellWidget(行号, 列号, 单元格容器)

    def _切换单元格身份证(self, 按钮, 标签, 完整值):
        """切换表格单元格中身份证的打码/完整显示。"""
        if not hasattr(按钮, "_已显示完整"):
            按钮._已显示完整 = False

        按钮._已显示完整 = not 按钮._已显示完整

        if 按钮._已显示完整:
            标签.setText(完整值)
            按钮.setText("🙈")
            按钮.setToolTip("点击隐藏")
        else:
            标签.setText(打码身份证(完整值))
            按钮.setText("👁")
            按钮.setToolTip("点击查看完整身份证号")

    def _设置电话单元格(self, 行号, 列号, 电话完整值):
        """在单元格内放置打码电话标签 + 眼睛切换按钮。"""
        单元格容器 = QWidget()
        单元格布局 = QHBoxLayout(单元格容器)
        单元格布局.setContentsMargins(4, 2, 4, 2)
        单元格布局.setSpacing(4)

        电话标签 = QLabel(打码电话(电话完整值))
        电话标签.setFont(_标准字体(12))
        电话标签.setMinimumWidth(95)
        电话标签.setStyleSheet("color: #333;")
        单元格布局.addWidget(电话标签)

        眼睛按钮 = QPushButton("👁")
        眼睛按钮.setFixedSize(28, 28)
        眼睛按钮.setToolTip("点击查看完整电话")
        眼睛按钮.setFont(_小字体(14))
        眼睛按钮.clicked.connect(
            lambda checked, btn=眼睛按钮, lbl=电话标签, full=电话完整值:
            self._切换单元格电话(btn, lbl, full)
        )
        单元格布局.addWidget(眼睛按钮)

        self.表格.setCellWidget(行号, 列号, 单元格容器)

    def _切换单元格电话(self, 按钮, 标签, 完整值):
        """切换表格单元格中电话的打码/完整显示。"""
        if not hasattr(按钮, "_已显示完整"):
            按钮._已显示完整 = False

        按钮._已显示完整 = not 按钮._已显示完整

        if 按钮._已显示完整:
            标签.setText(完整值)
            按钮.setText("🙈")
            按钮.setToolTip("点击隐藏")
        else:
            标签.setText(打码电话(完整值))
            按钮.setText("👁")
            按钮.setToolTip("点击查看完整电话")

    # ================================================================
    # 搜索与翻页
    # ================================================================

    def _on_do_search(self):
        """点击搜索按钮，重置到第1页并查询。"""
        self.当前页 = 1
        self.排序列 = -1
        self._刷新数据()

    def _on_show_all(self):
        """清空所有搜索条件，显示全部居民。"""
        self.姓名输入框.clear()
        self.性别下拉框.setCurrentIndex(0)
        self.年龄从输入框.clear()
        self.年龄到输入框.clear()
        self.标签筛选下拉框.setCurrentIndex(0)
        self.当前页 = 1
        self.排序列 = -1
        self._刷新数据()

    def _on_prev_page(self):
        """翻到上一页。"""
        if self.当前页 > 1:
            self.当前页 -= 1
            self._刷新数据()

    def _on_next_page(self):
        """翻到下一页。"""
        总页数 = max(1, (self.总人数 + 每页条数 - 1) // 每页条数)
        if self.当前页 < 总页数:
            self.当前页 += 1
            self._刷新数据()

    # ================================================================
    # 排序
    # ================================================================

    def _on_header_sort(self, 列索引):
        """点击表头时对当前页数据进行客户端排序。"""
        if self.排序列 == 列索引:
            self.排序升序 = not self.排序升序
        else:
            self.排序列 = 列索引
            self.排序升序 = True

        # 列索引 → 数据键名
        键映射 = {
            0: "name",
            1: "gender",
            2: "age",
            3: "address",
            4: "phone",
            7: "source_file",
        }

        if 列索引 == 5:  # 身份证列：按原始值排序
            排序键 = "id_card"
        elif 列索引 == 6:  # 标签列：不排序（标签数据未缓存在搜索结果中）
            return
        elif 列索引 in 键映射:
            排序键 = 键映射[列索引]
        else:
            return

        # 排序（None值排到最后）
        def 提取排序值(居民):
            值 = 居民.get(排序键)
            if 值 is None:
                return ""
            return str(值)

        self.搜索结果.sort(key=提取排序值, reverse=not self.排序升序)
        self._填充表格()

    # ================================================================
    # 档案详情
    # ================================================================

    def _获取选中居民id(self):
        """返回表格当前选中行的居民id，无选中返回None。"""
        当前行 = self.表格.currentRow()
        if 当前行 < 0:
            return None
        姓名项 = self.表格.item(当前行, 0)
        if 姓名项 is None:
            return None
        return 姓名项.data(Qt.ItemDataRole.UserRole)

    def _on_open_profile(self, _索引):
        """双击表格行打开档案详情弹窗。"""
        居民id = self._获取选中居民id()
        if 居民id is not None:
            self._显示档案弹窗(居民id)

    def _on_open_selected(self):
        """底部按钮：打开当前选中行的档案详情。"""
        居民id = self._获取选中居民id()
        if 居民id is None:
            QMessageBox.warning(self, "提示", "请先在表格中选择一位居民。")
            return
        self._显示档案弹窗(居民id)

    def _显示档案弹窗(self, 居民id):
        """创建并显示档案详情弹窗，关闭后刷新表格。"""
        try:
            弹窗 = 档案详情弹窗(居民id, self)
            弹窗.exec()
            # 弹窗关闭后刷新（标签等可能被修改）
            self._刷新数据()
        except Exception as e:
            QMessageBox.warning(self, "错误", f"无法打开档案详情：\n{e}")

    # ================================================================
    # 导出Excel
    # ================================================================

    def _on_export_excel(self):
        """导出当前搜索结果到Excel文件。"""
        if not self.搜索结果:
            QMessageBox.information(self, "提示", "当前没有数据可以导出。")
            return

        # 敏感信息警告
        用户确认 = QMessageBox.question(
            self,
            "敏感信息警告",
            "即将导出的Excel文件包含居民个人信息\n"
            "（姓名、电话、住址、身份证号等）。\n\n"
            "请注意：\n"
            "  1. 文件保存在安全位置\n"
            "  2. 不随意分享给无关人员\n"
            "  3. 使用完毕后及时删除\n\n"
            "确定要继续导出吗？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )

        if 用户确认 != QMessageBox.StandardButton.Yes:
            return

        文件路径, _ = QFileDialog.getSaveFileName(
            self,
            "导出Excel",
            "居民列表.xlsx",
            "Excel文件 (*.xlsx)",
        )

        if not 文件路径:
            return

        try:
            # 尝试使用专用导出模块
            try:
                from ui.export_excel import export_to_excel
                export_to_excel(self.搜索结果, 文件路径)
            except ImportError:
                # 备选：CSV导出
                self._导出为CSV(文件路径)

            QMessageBox.information(self, "导出完成", f"已成功导出到：\n{文件路径}")

        except Exception as e:
            QMessageBox.warning(self, "导出失败", f"导出时出错：\n{e}")

    def _导出为CSV(self, 文件路径):
        """简易CSV导出（当Excel模块不可用时的备选方案）。

        对身份证和电话列进行脱敏处理，避免敏感信息明文泄露。
        """
        import csv

        # 如果用户指定了.xlsx后缀但模块不可用，自动改为.csv
        if 文件路径.endswith(".xlsx"):
            文件路径 = 文件路径[:-5] + ".csv"

        with open(文件路径, "w", encoding="utf-8-sig", newline="") as f:
            写入器 = csv.writer(f)
            写入器.writerow([
                "姓名", "性别", "年龄", "出生日期", "住址",
                "电话", "身份证", "来源文件",
            ])
            for r in self.搜索结果:
                电话原始 = r.get("phone", "")
                身份证原始 = r.get("id_card", "")
                写入器.writerow([
                    r.get("name", ""),
                    r.get("gender", ""),
                    r.get("age", ""),
                    r.get("birth_date", ""),
                    r.get("address", ""),
                    打码电话(str(电话原始)) if 电话原始 else "",
                    打码身份证(str(身份证原始)) if 身份证原始 else "",
                    r.get("source_file", ""),
                ])
