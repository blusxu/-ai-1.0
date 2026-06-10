"""
社区AI网格助手 - 数据库初始化脚本

功能：
    1. 创建 SQLite 数据库和4张核心表
    2. 灌入预置标签字典
    3. 提供数据库连接入口供其他模块调用

设计原则：
    - 可重复执行（IF NOT EXISTS / OR IGNORE）
    - 外键约束显式开启
    - WAL 模式提升并发性能
    - 简单直观，新手可读
"""

import sqlite3
import os
import base64
import hashlib
import shutil
import glob
from datetime import datetime


# ============================================================
# 常量
# ============================================================

# 数据库文件路径：项目根目录下的 data/community.db
# 本文件在 db/ 子目录下，向上一级就是项目根目录
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(_PROJECT_ROOT, "data", "community.db")


# ============================================================
# 身份证号加密/解密（HMAC-SHA256 + XOR，仅使用标准库）
# ============================================================

def _get_encryption_key():
    """
    获取加密密钥。

    优先从环境变量 DB_ENCRYPTION_KEY 获取。
    若未设置，使用默认密钥（仅适用于开发环境，生产环境务必设置环境变量）。
    """
    key_source = os.environ.get(
        'DB_ENCRYPTION_KEY',
        'community-grid-helper-default-key-2024'
    )
    return hashlib.sha256(key_source.encode('utf-8')).digest()


def _encrypt_id_card(plaintext):
    """
    加密身份证号（入库前调用）。

    使用 XOR + HMAC-SHA256 密钥流加密，输出 base64 编码的密文。
    空值或 None 原样返回，不做处理。

    Args:
        plaintext: 明文的身份证号字符串

    Returns:
        str: base64 编码的密文字符串
    """
    if not plaintext:
        return plaintext
    key = _get_encryption_key()
    plain_bytes = plaintext.encode('utf-8')
    # 循环扩展密钥至明文长度
    key_stream = (key * ((len(plain_bytes) // len(key)) + 1))[:len(plain_bytes)]
    cipher_bytes = bytes(a ^ b for a, b in zip(plain_bytes, key_stream))
    return base64.b64encode(cipher_bytes).decode('ascii')


def _decrypt_id_card(ciphertext):
    """
    解密身份证号（查询后调用）。

    若解密失败（例如数据库中存在旧的明文数据），返回原值。

    Args:
        ciphertext: base64 编码的密文字符串

    Returns:
        str: 解密的身份证号，或解密失败时的原值
    """
    if not ciphertext:
        return ciphertext
    try:
        key = _get_encryption_key()
        cipher_bytes = base64.b64decode(ciphertext)
        key_stream = (key * ((len(cipher_bytes) // len(key)) + 1))[:len(cipher_bytes)]
        plain_bytes = bytes(a ^ b for a, b in zip(cipher_bytes, key_stream))
        return plain_bytes.decode('utf-8')
    except Exception:
        # 解密失败（可能是旧明文数据），返回原值
        return ciphertext


# ============================================================
# 工具函数
# ============================================================

def _open_connection(path):
    """
    打开数据库连接并应用通用设置（供 init_db 和 get_connection 复用）。

    自动创建 data 目录（如果不存在），
    开启外键约束，
    设置 row_factory 让查询结果可以用列名访问。

    Args:
        path: 数据库文件路径

    Returns:
        sqlite3.Connection: 数据库连接对象
    """
    data_dir = os.path.dirname(path)
    os.makedirs(data_dir, exist_ok=True)

    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.row_factory = sqlite3.Row
    return conn


def get_connection():
    """
    获取数据库连接（供其他模块调用）。

    自动创建 data 目录（如果不存在），
    开启外键约束，
    设置 row_factory 让查询结果可以用列名访问，
    检查核心表是否存在（不存在则抛出明确错误提示）。

    Returns:
        sqlite3.Connection: 数据库连接对象

    Raises:
        RuntimeError: 数据库未初始化时抛出，提示先运行 init_db()
    """
    conn = _open_connection(DB_PATH)

    # 检查核心表是否存在
    row = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name='resident'"
    ).fetchone()
    if row is None:
        conn.close()
        raise RuntimeError(
            "数据库未初始化：resident 表不存在。"
            "请先运行 db.database.init_db() 初始化数据库。"
        )

    return conn


def create_tables(conn):
    """
    创建4张核心表（全部使用 IF NOT EXISTS，可重复执行）。

    表结构说明：
        resident      - 居民基本信息表
        resident_extra - 居民扩展字段表（键值对形式，支持动态字段）
        tag           - 居民标签关联表
        tag_dict      - 标签字典表（预置标签 + 自定义标签）
    """
    cursor = conn.cursor()

    # ---- 表1：居民基本信息 ----
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS resident (
            id                INTEGER PRIMARY KEY AUTOINCREMENT,
            name              TEXT    NOT NULL,
            gender            TEXT    DEFAULT '未知',
            birth_date        TEXT,
            birth_estimated   INTEGER DEFAULT 0,
            age               INTEGER,
            id_card           TEXT,
            phone             TEXT,
            address           TEXT,
            household         TEXT,
            grid_name         TEXT,
            source_file       TEXT,
            source_row        INTEGER,
            note              TEXT,
            created_at        TEXT    NOT NULL,
            updated_at        TEXT    NOT NULL,
            is_deleted        INTEGER DEFAULT 0
        )
    """)

    # ---- 表2：居民扩展字段（键值对，支持动态字段） ----
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS resident_extra (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            resident_id   INTEGER NOT NULL,
            field_key     TEXT    NOT NULL,
            field_value   TEXT,
            category      TEXT,
            source_type   TEXT    DEFAULT 'document',
            created_at    TEXT    NOT NULL,
            FOREIGN KEY (resident_id) REFERENCES resident(id)
        )
    """)

    # ---- 表3：居民标签关联 ----
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tag (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            resident_id   INTEGER NOT NULL,
            tag_name      TEXT    NOT NULL,
            source_type   TEXT    NOT NULL DEFAULT 'manual',
            confidence    REAL    DEFAULT 1.0,
            evidence      TEXT,
            confirmed     INTEGER DEFAULT 0,
            created_at    TEXT    NOT NULL,
            FOREIGN KEY (resident_id) REFERENCES resident(id)
        )
    """)

    # ---- 表4：标签字典 ----
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS tag_dict (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            tag_name      TEXT    NOT NULL UNIQUE,
            description   TEXT,
            is_sensitive  INTEGER DEFAULT 0,
            is_builtin    INTEGER DEFAULT 0,
            created_at    TEXT    NOT NULL
        )
    """)


def seed_tag_dict(conn):
    """
    灌入预置标签字典（使用 INSERT OR IGNORE 防重复）。
    """
    cursor = conn.cursor()
    now = datetime.now().isoformat()

    # 预置标签列表：每个元素是 (标签名, 描述, 是否敏感, 是否内置)
    builtin_tags = [
        ("独居老人", "60岁以上且单独居住的老年人", 0, 1),
        ("党员",     "中国共产党党员",             0, 1),
        ("低保户",   "享受最低生活保障的家庭或个人", 1, 1),
        ("上访户",   "有过上访经历的居民",           1, 1),
        ("六失一偏", "失学失业失管失能失亲失养或行为偏执人员", 1, 1),
        ("残疾",     "身体残疾人员",                 1, 1),
        ("高龄老人", "年龄达到或超过80岁的老年人",   0, 1),
    ]

    for tag_name, description, is_sensitive, is_builtin in builtin_tags:
        cursor.execute(
            """
            INSERT OR IGNORE INTO tag_dict (tag_name, description, is_sensitive, is_builtin, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (tag_name, description, is_sensitive, is_builtin, now)
        )


def init_db(db_path=None):
    """
    初始化数据库（公开入口函数）。

    步骤：
        1. 连接数据库
        2. 设置 WAL 模式（提升并发读写性能）
        3. 开启外键约束
        4. 创建所有表
        5. 灌入预置标签
        6. 提交事务并返回连接

    Args:
        db_path: 可选，自定义数据库路径。默认使用 DB_PATH 常量。

    Returns:
        sqlite3.Connection: 数据库连接对象
    """
    # 使用自定义路径或默认路径
    path = db_path if db_path else DB_PATH

    conn = _open_connection(path)

    # 设置 WAL 模式（写入不阻塞读取，init_db 独有）
    conn.execute("PRAGMA journal_mode = WAL")

    # 建表 + 灌入预置数据
    create_tables(conn)
    seed_tag_dict(conn)

    conn.commit()
    return conn


# ============================================================
# 数据库极简备份
# ============================================================

def backup_database():
    """
    极简数据库备份。

    规则：
        - 备份到 data/ 目录，文件名 community_YYYY-MM-DD.db
        - 同一天只保留一份（如果今天已有备份则跳过）
        - 自动保留最近 7 份备份，删除更旧的
        - 备份前检查源文件是否存在且有内容（> 0 字节）
        - 任何异常都不阻塞主流程（打印警告，不崩溃）

    该函数由 main.py 在启动时调用。
    """
    try:
        # 1. 检查源文件是否存在
        if not os.path.exists(DB_PATH):
            print(f"[备份] 源数据库不存在，跳过备份: {DB_PATH}")
            return

        # 2. 检查源文件是否有内容
        if os.path.getsize(DB_PATH) == 0:
            print(f"[备份] 源数据库为空文件，跳过备份: {DB_PATH}")
            return

        # 3. 生成今天的备份文件名
        data_dir = os.path.dirname(DB_PATH)
        今天 = datetime.now().strftime("%Y-%m-%d")
        备份路径 = os.path.join(data_dir, f"community_{今天}.db")

        # 4. 今天已有备份则跳过，否则执行备份
        if os.path.exists(备份路径):
            print(f"[备份] 今天已有备份，跳过: {备份路径}")
        else:
            shutil.copy2(DB_PATH, 备份路径)
            print(f"[备份] 已创建备份: {备份路径}")

        # 5. 清理旧备份：按文件名倒序排列，保留最新 7 份
        所有备份 = sorted(
            glob.glob(os.path.join(data_dir, "community_????-??-??.db")),
            reverse=True
        )

        # 删除第 8 份及更旧的备份
        for 旧文件 in 所有备份[7:]:
            os.remove(旧文件)
            print(f"[备份] 已删除旧备份: {旧文件}")

    except Exception as e:
        print(f"[备份] 备份过程出错（不影响主流程）: {e}")


# ============================================================
# 直接运行时的测试
# ============================================================
if __name__ == "__main__":
    print("正在初始化数据库...")
    conn = init_db()
    print("数据库初始化完成\n")

    # 列出4张表的字段名
    tables = ["resident", "resident_extra", "tag", "tag_dict"]
    for table_name in tables:
        print(f"--- 表 {table_name} 字段 ---")
        cursor = conn.execute(f"PRAGMA table_info({table_name})")
        for row in cursor:
            print(f"  {row['cid']}: {row['name']} ({row['type']})")
        print()

    # 列出预置标签
    print("--- 预置标签 ---")
    cursor = conn.execute("SELECT tag_name, description, is_sensitive FROM tag_dict")
    for row in cursor:
        sensitive_label = "敏感" if row["is_sensitive"] else "普通"
        print(f"  [{sensitive_label}] {row['tag_name']} — {row['description']}")

    conn.close()
    print("\n测试完成，连接已关闭。")
