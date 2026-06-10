# main.py — 社区AI网格助手 程序入口
#
# 运行方式：python main.py  或  双击运行

import sys
from PyQt6.QtWidgets import QApplication
from PyQt6.QtGui import QFont
from ui.main_window import MainWindow
from db.database import backup_database, init_db


def main():
    # 启动时先备份数据库（失败不阻塞）
    backup_database()

    # 初始化数据库表（不存在则创建）
    init_db()

    app = QApplication(sys.argv)
    # 安装全局异常钩子（在PyQt6中，slot里的未处理异常会导致应用直接退出）
    def _全局异常处理(异常类型, 异常值, 回溯):
        import traceback
        错误文本 = traceback.format_exception(异常类型, 异常值, 回溯)
        详细 = ''.join(错误文本)
        print(详细)
        # 弹窗告知用户
        from PyQt6.QtWidgets import QMessageBox
        QMessageBox.critical(None, "程序错误",
            f"程序发生了未预期的错误，请将以下信息反馈给开发者：\n\n{str(异常值)}\n\n程序将退出。")
        sys.exit(1)
    sys.excepthook = _全局异常处理
    app.setFont(QFont("Microsoft YaHei", 10))
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
