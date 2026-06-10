"""
社区AI网格助手 - 阶段1数据库综合测试脚本

测试覆盖：
    - 测试1：数据库初始化（建表、灌入标签、WAL模式、可重复执行）
    - 测试2：居民CRUD（增删改查、搜索、计数、软删除）
    - 测试3：动态扩展字段（增删改查）
    - 测试4：标签操作（打标签、筛选、确认、删除、自定义标签、标签字典）
"""

import sys
import os

# 确保项目根目录在 sys.path 中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import sqlite3
from datetime import datetime

# ============================================================
# 辅助工具
# ============================================================

TEST_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "test_community.db")

passed = 0
failed = 0
failures = []


def check(description, condition, extra=""):
    """简单的断言辅助：通过/失败计数并记录失败详情。"""
    global passed, failed, failures
    if condition:
        passed += 1
        print(f"  [PASS] {description}")
    else:
        failed += 1
        msg = f"  [FAIL] {description}"
        if extra:
            msg += f"  —  {extra}"
        failures.append(msg)
        print(msg)


def init_test_db():
    """删除旧测试库，确保每次测试从干净状态开始。"""
    if os.path.exists(TEST_DB_PATH):
        os.remove(TEST_DB_PATH)
    # 也删除 WAL 和 SHM 文件（如果有）
    for suffix in ("-wal", "-shm"):
        p = TEST_DB_PATH + suffix
        if os.path.exists(p):
            os.remove(p)


def get_pragma(conn, pragma):
    """获取一条 PRAGMA 的值。"""
    row = conn.execute(f"PRAGMA {pragma}").fetchone()
    if row:
        # 返回第一列的值
        return dict(row) if hasattr(row, "keys") else row[0]
    return None


# ============================================================
# 开始测试
# ============================================================

print("=" * 60)
print("社区AI网格助手 - 阶段1数据库综合测试")
print("=" * 60)

# ---- 清理旧数据 ----
init_test_db()

# 导入被测模块（测试数据库路径通过 patch 实现）
# 由于 database.py 使用固定的 DB_PATH，这里我们直接通过
# init_db(db_path=...) 来指定测试路径
from db.database import init_db, get_connection, DB_PATH

# ============================================================
# 测试1：数据库初始化
# ============================================================
print("\n" + "=" * 60)
print("测试1：数据库初始化")
print("=" * 60)

# 1a. 首次初始化
conn = init_db(db_path=TEST_DB_PATH)
check("init_db 返回连接对象", conn is not None)
check("数据库文件已创建", os.path.exists(TEST_DB_PATH))

# 1b. 验证4张表都存在
cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
table_names = [row["name"] for row in cursor.fetchall()]
expected_tables = {"resident", "resident_extra", "tag", "tag_dict"}
actual_tables = set(table_names)
for table in sorted(expected_tables):
    check(f"表 {table} 存在", table in actual_tables)

# 1c. 验证6个预置标签已灌入
cursor = conn.execute("SELECT tag_name, description, is_sensitive, is_builtin FROM tag_dict ORDER BY id")
tag_rows = cursor.fetchall()
check("预置标签数量正确（7个）", len(tag_rows) == 7, f"实际: {len(tag_rows)}")

expected_tags = {
    "独居老人": "60岁以上且单独居住的老年人",
    "党员": "中国共产党党员",
    "低保户": "享受最低生活保障的家庭或个人",
    "上访户": "有过上访经历的居民",
    "六失一偏": "失学失业失管失能失亲失养或行为偏执人员",
    "高龄老人": "年龄达到或超过80岁的老年人",
}
for row in tag_rows:
    tag_name = row["tag_name"]
    if tag_name in expected_tags:
        check(
            f"  标签 '{tag_name}' 描述正确",
            row["description"] == expected_tags[tag_name],
            f"期望: {expected_tags[tag_name][:20]}... 实际: {row['description'][:20] if row['description'] else 'None'}..."
        )
        check(
            f"  标签 '{tag_name}' is_builtin=1",
            row["is_builtin"] == 1,
            f"实际: {row['is_builtin']}"
        )

# 1d. 验证WAL模式已开启
wal_mode_row = conn.execute("PRAGMA journal_mode").fetchone()
wal_mode = wal_mode_row[0] if wal_mode_row else ""
check("WAL 模式已开启", wal_mode.upper() == "WAL", f"实际 journal_mode: {wal_mode}")

# 1e. 验证可重复执行不报错（再调一次 init_db）
try:
    conn2 = init_db(db_path=TEST_DB_PATH)
    check("重复执行 init_db 不报错", True)
    conn2.close()
except Exception as e:
    check("重复执行 init_db 不报错", False, f"抛出异常: {e}")

# 关闭首次连接
conn.close()

# ============================================================
# 测试2：居民CRUD
# ============================================================
print("\n" + "=" * 60)
print("测试2：居民CRUD")
print("=" * 60)

from db.db_operations import (
    add_resident, get_resident, update_resident, delete_resident,
    search_residents, count_residents
)

# 临时 monkey-patch: 让 db_operations 使用测试数据库
# db_operations 通过 get_connection 获取连接，get_connection 使用 DB_PATH
# 我们需要临时替换 DB_PATH
import db.database as db_module
_original_db_path = db_module.DB_PATH
db_module.DB_PATH = TEST_DB_PATH

try:
    # 2a. add_resident：添加一个测试居民
    resident_id = add_resident(
        name="张三",
        gender="男",
        birth_date="1965-03-15",
        age=59,
        phone="13800138000",
        address="幸福小区1栋101",
        household="幸福社区",
        grid_name="第一网格",
        note="测试居民"
    )
    check("add_resident 返回 id > 0", resident_id > 0, f"返回: {resident_id}")

    # 2b. get_resident：查出来验证字段正确
    resident = get_resident(resident_id)
    check("get_resident 返回非空", resident is not None)
    if resident:
        check("  name 正确", resident["name"] == "张三", f"实际: {resident['name']}")
        check("  gender 正确", resident["gender"] == "男")
        check("  phone 正确", resident["phone"] == "13800138000")
        check("  address 正确", resident["address"] == "幸福小区1栋101")
        check("  grid_name 正确", resident["grid_name"] == "第一网格")
        check("  is_deleted = 0", resident["is_deleted"] == 0, f"实际: {resident['is_deleted']}")

    # 2c. update_resident：修改姓名
    update_ok = update_resident(resident_id, name="张三丰", age=60)
    check("update_resident 返回 True", update_ok)
    updated_resident = get_resident(resident_id)
    if updated_resident:
        check("  姓名已更新为 '张三丰'", updated_resident["name"] == "张三丰", f"实际: {updated_resident['name']}")
        check("  年龄已更新为 60", updated_resident["age"] == 60, f"实际: {updated_resident['age']}")

    # 2d. delete_resident：软删除
    del_ok = delete_resident(resident_id)
    check("delete_resident 返回 True", del_ok)
    deleted_resident = get_resident(resident_id)
    check("get_resident 查已删除的返回 None", deleted_resident is None, f"实际: {deleted_resident}")

    # 2e. 验证 is_deleted 确实变 1（直接查数据库）
    raw_conn = sqlite3.connect(TEST_DB_PATH)
    raw_conn.row_factory = sqlite3.Row
    raw_row = raw_conn.execute("SELECT is_deleted FROM resident WHERE id = ?", (resident_id,)).fetchone()
    check("数据库中 is_deleted = 1", raw_row is not None and raw_row["is_deleted"] == 1,
          f"实际: {raw_row['is_deleted'] if raw_row else 'None'}")
    raw_conn.close()

    # 2f. search_residents：多条件搜索
    # 先添加几个不同特征的居民
    id_a = add_resident(name="李四", gender="女", age=45, address="阳光小区", grid_name="第一网格", note="无")
    id_b = add_resident(name="王五", gender="男", age=70, address="幸福小区2栋", grid_name="第二网格", note="退休工人")
    id_c = add_resident(name="赵六", gender="男", age=30, address="幸福小区3栋", grid_name="第二网格", phone="13912345678")

    # 按性别搜索
    results = search_residents(gender="男")
    check("search_residents 按性别='男' 找到结果", len(results) >= 2, f"找到: {len(results)} 条")

    # 按网格搜索
    results = search_residents(grid_name="第二网格")
    check("search_residents 按网格='第二网格' 找到2条", len(results) == 2, f"找到: {len(results)} 条")

    # 按关键词搜索
    results = search_residents(keyword="幸福")
    check("search_residents 关键词='幸福' 找到结果", len(results) >= 2, f"找到: {len(results)} 条")

    # 按年龄范围搜索
    results = search_residents(min_age=60, max_age=80)
    check("search_residents 年龄60-80 找到结果", len(results) == 1, f"找到: {len(results)} 条")

    # 按姓名模糊搜索
    results = search_residents(name="赵")
    check("search_residents 姓名模糊='赵' 找到1条", len(results) == 1, f"找到: {len(results)} 条")

    # 2g. count_residents：验证计数正确
    total = count_residents()
    check("count_residents 总数 = 3", total == 3, f"实际: {total}")

    male_count = count_residents(gender="男")
    check("count_residents 男性 = 2", male_count == 2, f"实际: {male_count}")

    female_count = count_residents(gender="女")
    check("count_residents 女性 = 1", female_count == 1, f"实际: {female_count}")

    grid2_count = count_residents(grid_name="第二网格")
    check("count_residents 第二网格 = 2", grid2_count == 2, f"实际: {grid2_count}")

    keyword_count = count_residents(keyword="幸福")
    check("count_residents 关键词='幸福' = 2", keyword_count == 2, f"实际: {keyword_count}")

    # ============================================================
    # 测试3：动态扩展字段
    # ============================================================
    print("\n" + "=" * 60)
    print("测试3：动态扩展字段")
    print("=" * 60)

    from db.db_operations import (
        add_extra_field, get_extra_fields, update_extra_field, delete_extra_field
    )

    # 3a. add_extra_field：添加扩展字段
    extra_id = add_extra_field(id_a, "是否独居", "是", category="居住状态", source_type="document")
    check("add_extra_field 返回 id > 0", extra_id > 0, f"返回: {extra_id}")

    extra_id2 = add_extra_field(id_a, "月度收入", "1500", category="收入信息", source_type="document")
    check("add_extra_field 第二个字段", extra_id2 > 0, f"返回: {extra_id2}")

    # 给不存在的居民添加扩展字段应返回 -1
    bad_extra = add_extra_field(99999, "key", "value")
    check("add_extra_field 不存在的居民返回 -1", bad_extra == -1, f"返回: {bad_extra}")

    # 非法的 source_type 应返回 -1
    bad_extra2 = add_extra_field(id_a, "key", "value", source_type="invalid")
    check("add_extra_field 非法 source_type 返回 -1", bad_extra2 == -1, f"返回: {bad_extra2}")

    # 3b. get_extra_fields：获取扩展字段列表
    fields = get_extra_fields(id_a)
    check("get_extra_fields 返回2条", len(fields) == 2, f"实际: {len(fields)}")
    if len(fields) >= 2:
        check("  包含 '是否独居'", any(f["field_key"] == "是否独居" for f in fields))
        check("  包含 '月度收入'", any(f["field_key"] == "月度收入" for f in fields))

    # 按category筛选
    fields_income = get_extra_fields(id_a, category="收入信息")
    check("get_extra_fields 按category='收入信息' 筛选", len(fields_income) == 1, f"实际: {len(fields_income)}")

    # 3c. update_extra_field：更新扩展字段值
    update_extra_ok = update_extra_field(extra_id, "否")
    check("update_extra_field 返回 True", update_extra_ok)
    # 验证更新
    fields_after = get_extra_fields(id_a)
    for f in fields_after:
        if f["id"] == extra_id:
            check("  值已更新为 '否'", f["field_value"] == "否", f"实际: {f['field_value']}")
            break

    # 更新不存在的记录
    update_bad = update_extra_field(99999, "xxx")
    check("update_extra_field 不存在记录返回 False", update_bad is False, f"返回: {update_bad}")

    # 3d. delete_extra_field：删除扩展字段
    del_extra_ok = delete_extra_field(extra_id2)
    check("delete_extra_field 返回 True", del_extra_ok)
    fields_after_del = get_extra_fields(id_a)
    check("删除后只剩1条", len(fields_after_del) == 1, f"实际: {len(fields_after_del)}")

    # 删除不存在的记录
    del_bad = delete_extra_field(99999)
    check("delete_extra_field 不存在记录返回 False", del_bad is False, f"返回: {del_bad}")

    # ============================================================
    # 测试4：标签操作
    # ============================================================
    print("\n" + "=" * 60)
    print("测试4：标签操作")
    print("=" * 60)

    from db.db_operations import (
        add_tag, get_tags, confirm_tag, delete_tag,
        get_all_tag_names, add_custom_tag
    )

    # 4a. add_tag：打标签（三种source_type各一个）
    tag1_id = add_tag(id_a, "独居老人", "document", evidence="台账显示独居")
    check("add_tag source_type='document' 返回 id > 0", tag1_id > 0, f"返回: {tag1_id}")

    tag2_id = add_tag(id_b, "高龄老人", "ai_guess", confidence=0.85, evidence="年龄超过80判断")
    check("add_tag source_type='ai_guess' 返回 id > 0", tag2_id > 0, f"返回: {tag2_id}")

    tag3_id = add_tag(id_c, "党员", "manual", evidence="网格员核实")
    check("add_tag source_type='manual' 返回 id > 0", tag3_id > 0, f"返回: {tag3_id}")

    # 给不存在的居民打标签应返回 -1
    bad_tag = add_tag(99999, "独居老人", "document")
    check("add_tag 不存在的居民返回 -1", bad_tag == -1, f"返回: {bad_tag}")

    # 4b. add_tag 传入非法 source_type 验证抛出 ValueError
    try:
        add_tag(id_a, "独居老人", "invalid_type")
        check("add_tag 非法 source_type 抛出 ValueError", False, "没有抛出异常")
    except ValueError as e:
        check("add_tag 非法 source_type 抛出 ValueError", True, f"异常信息: {e}")

    # 4c. get_tags：获取标签列表，按source_type筛选
    all_tags_a = get_tags(id_a)
    check("get_tags id_a 返回1条", len(all_tags_a) == 1, f"实际: {len(all_tags_a)}")

    tags_doc = get_tags(id_a, source_type="document")
    check("get_tags id_a source_type='document' 返回1条", len(tags_doc) == 1, f"实际: {len(tags_doc)}")

    tags_ai = get_tags(id_b, source_type="ai_guess")
    check("get_tags id_b source_type='ai_guess' 返回1条", len(tags_ai) == 1, f"实际: {len(tags_ai)}")

    # 4d. confirm_tag：确认标签
    confirm_ok = confirm_tag(tag1_id)
    check("confirm_tag 返回 True", confirm_ok)
    # 验证已确认
    tags_confirmed = get_tags(id_a, confirmed=1)
    check("确认后 get_tags confirmed=1 返回1条", len(tags_confirmed) == 1, f"实际: {len(tags_confirmed)}")

    # 确认不存在的标签
    confirm_bad = confirm_tag(99999)
    check("confirm_tag 不存在记录返回 False", confirm_bad is False, f"返回: {confirm_bad}")

    # 4e. delete_tag：删除标签
    del_tag_ok = delete_tag(tag2_id)
    check("delete_tag 返回 True", del_tag_ok)
    tags_b_after = get_tags(id_b)
    check("删除后 id_b 标签数 = 0", len(tags_b_after) == 0, f"实际: {len(tags_b_after)}")

    # 删除不存在的标签
    del_bad_tag = delete_tag(99999)
    check("delete_tag 不存在记录返回 False", del_bad_tag is False, f"返回: {del_bad_tag}")

    # 4f. get_all_tag_names：获取标签字典
    all_tags = get_all_tag_names()
    check("get_all_tag_names 返回 >= 6 条", len(all_tags) >= 6, f"实际: {len(all_tags)}")
    # 验证结构
    if len(all_tags) > 0:
        first = all_tags[0]
        check("  返回字典含 tag_name", "tag_name" in first)
        check("  返回字典含 description", "description" in first)
        check("  返回字典含 is_sensitive", "is_sensitive" in first)
        check("  返回字典含 is_builtin", "is_builtin" in first)

    # 4g. add_custom_tag：添加自定义标签
    custom_id = add_custom_tag("志愿者", "社区志愿者")
    check("add_custom_tag 返回 id > 0", custom_id > 0, f"返回: {custom_id}")

    # 验证 is_builtin=0
    all_tags_after = get_all_tag_names()
    found_custom = False
    for t in all_tags_after:
        if t["tag_name"] == "志愿者":
            found_custom = True
            check("  自定义标签 is_builtin=0", t["is_builtin"] == 0, f"实际: {t['is_builtin']}")
            check("  自定义标签 is_sensitive=0", t["is_sensitive"] == 0, f"实际: {t['is_sensitive']}")
            break
    check("  自定义标签出现在列表中", found_custom)

    # 重复添加相同标签（INSERT OR IGNORE 防重复）
    custom_id2 = add_custom_tag("志愿者", "重复添加")
    check("add_custom_tag 重复添加返回已有id", custom_id2 == custom_id, f"custom_id={custom_id}, custom_id2={custom_id2}")

    # 验证未产生重复记录
    tag_dict_count_raw = sqlite3.connect(TEST_DB_PATH)
    tag_dict_count_raw.row_factory = sqlite3.Row
    volunteer_rows = tag_dict_count_raw.execute(
        "SELECT COUNT(*) as cnt FROM tag_dict WHERE tag_name = '志愿者'"
    ).fetchone()
    check("  标签字典中'志愿者'只有1条", volunteer_rows["cnt"] == 1, f"实际: {volunteer_rows['cnt']}")
    tag_dict_count_raw.close()

except Exception as e:
    print(f"\n!!! 测试执行中发生未预期的异常: {e}")
    import traceback
    traceback.print_exc()
    failed += 1
    failures.append(f"未预期异常: {e}")

finally:
    # 还原原始 DB_PATH
    db_module.DB_PATH = _original_db_path

# ============================================================
# 测试结果汇总
# ============================================================
print("\n" + "=" * 60)
print("测试结果汇总")
print("=" * 60)
print(f"  通过: {passed}")
print(f"  失败: {failed}")
print(f"  总计: {passed + failed}")

if failures:
    print("\n--- 失败详情 ---")
    for i, f in enumerate(failures, 1):
        print(f"  {i}. {f}")
else:
    print("\n  全部测试通过！")

print("\n测试脚本位置: D:\\社区智能体\\test_phase1_temp.py")
print("测试数据库位置: D:\\社区智能体\\data\\test_community.db")
