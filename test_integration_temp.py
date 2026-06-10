# -*- coding: utf-8 -*-
"""
无GUI集成测试（不联网）：实跑核心数据链路，验证功能能跑通。
用临时数据库，不碰真实数据。运行：python test_integration_temp.py
"""
import os
import sys
import tempfile
import traceback

# 强制 stdout 用 utf-8，避免 Windows GBK 终端乱码
try:
    sys.stdout.reconfigure(encoding="utf-8")
except Exception:
    pass

import db.database as database
from db import db_operations as ops
from ui.export_excel import export_to_excel, _打码身份证, _打码电话

通过 = 0
失败 = 0
失败项 = []


def check(条件, 说明):
    global 通过, 失败
    if 条件:
        通过 += 1
        print(f"  [PASS] {说明}")
    else:
        失败 += 1
        失败项.append(说明)
        print(f"  [FAIL] {说明}")


def main():
    # 用临时数据库文件
    临时目录 = tempfile.mkdtemp()
    临时库 = os.path.join(临时目录, "it.db")
    # 把全局 DB_PATH 指向临时库，让所有 ops 函数都用它
    database.DB_PATH = 临时库
    ops.DB_PATH = 临时库  # ops 里若有引用

    print("=" * 56)
    print("集成测试开始（临时库）:", 临时库)
    print("=" * 56)

    # 1. 建库
    print("\n[1] 初始化数据库")
    conn = database.init_db(临时库)
    conn.close()
    check(os.path.exists(临时库), "数据库文件已创建")

    # 2. 预置标签
    names = [t["tag_name"] for t in ops.get_all_tag_names()]
    check("党员" in names and "低保户" in names, f"预置标签已灌入（{len(names)}个）")

    # 3. 新增居民
    print("\n[2] 新增居民 + 身份证加密")
    id1 = ops.add_resident(
        name="张三", gender="男", age=68, id_card="11010119570101001X",
        phone="13800138000", address="幸福小区3栋201", grid_name="幸福网格",
        source_file="测试.xlsx", source_row=2,
    )
    check(id1 > 0, f"新增张三成功 id={id1}")

    # 4. 查询 + 解密
    r1 = ops.get_resident(id1)
    check(r1 is not None, "能按id查到张三")
    check(r1 and r1["id_card"] == "11010119570101001X", "身份证解密正确（读回明文一致）")

    # 4b. 数据库里存的是密文（不是明文）
    raw = database.get_connection()
    db_idcard = raw.execute("SELECT id_card FROM resident WHERE id=?", (id1,)).fetchone()[0]
    raw.close()
    check(db_idcard != "11010119570101001X", "数据库里存的是密文（已加密）")

    # 5. 非法手机号被拦
    print("\n[3] 参数校验")
    try:
        ops.add_resident(name="错号", phone="123")
        check(False, "非法手机号应被拒绝")
    except ValueError:
        check(True, "非法手机号被正确拒绝")

    # 空名字被拦
    try:
        ops.add_resident(name="  ")
        check(False, "空姓名应被拒绝")
    except ValueError:
        check(True, "空姓名被正确拒绝")

    # 6. 更新
    print("\n[4] 更新居民")
    ok = ops.update_resident(id1, address="新地址5栋")
    r1b = ops.get_resident(id1)
    check(r1b and r1b["address"] == "新地址5栋", "更新地址生效")

    # 7. 再加几个人用于搜索/标签
    id2 = ops.add_resident(name="李四", gender="女", age=82, address="幸福小区1栋")
    id3 = ops.add_resident(name="王五", gender="男", age=35, address="和平路9号")
    check(id2 > 0 and id3 > 0, "再新增李四、王五成功")

    # 8. 标签
    print("\n[5] 打标签 + 查标签")
    t1 = ops.add_tag(id2, "高龄老人", source_type="ai_guess", confidence=0.9, evidence="82岁")
    check(t1 > 0, "给李四打『高龄老人』标签成功")
    tags2 = ops.get_tags(id2)
    check(len(tags2) == 1 and tags2[0]["tag_name"] == "高龄老人", "查到李四的标签")
    # 确认标签
    ops.confirm_tag(t1)
    tags2b = ops.get_tags(id2, confirmed=1)
    check(len(tags2b) == 1, "确认标签后能按confirmed筛到")
    ops.add_tag(id1, "党员", source_type="manual")

    # 9. 搜索
    print("\n[6] 搜索 + 计数")
    males = ops.search_residents(gender="男")
    check(len(males) == 2, f"按性别搜索：男=2（实际{len(males)}）")
    olds = ops.search_residents(min_age=60)
    check(len(olds) == 2, f"按年龄≥60搜索：2人（实际{len(olds)}）")
    cnt = ops.count_residents(gender="男")
    check(cnt == 2, f"计数男性=2（实际{cnt}）")

    # 10. 多标签查询（如果有这个函数）
    if hasattr(ops, "multi_tag_search_ids"):
        ids = ops.multi_tag_search_ids(tags=["党员"])
        check(id1 in ids, "多标签查询：党员含张三")

    # 11. 批量查询（N+1优化函数）
    print("\n[7] 批量查询")
    if hasattr(ops, "get_residents_by_ids"):
        batch = ops.get_residents_by_ids([id1, id2, id3])
        check(len(batch) == 3, "批量取3人成功")
    if hasattr(ops, "get_tags_batch"):
        tb = ops.get_tags_batch([id1, id2, id3])
        check(isinstance(tb, dict), "批量取标签返回字典")

    # 12. 软删除
    print("\n[8] 软删除")
    ops.delete_resident(id3)
    check(ops.get_resident(id3) is None, "软删除后查不到王五")
    males2 = ops.search_residents(gender="男")
    check(len(males2) == 1, f"软删除后男性搜索=1（实际{len(males2)}）")

    # 13. 扩展字段
    print("\n[9] 扩展字段")
    e1 = ops.add_extra_field(id1, "残疾等级", "三级", category="健康")
    check(e1 > 0, "添加扩展字段成功")
    extras = ops.get_extra_fields(id1)
    check(len(extras) == 1 and extras[0]["field_value"] == "三级", "查到扩展字段")

    # 14. 打码函数
    print("\n[10] 脱敏打码")
    m1 = _打码身份证("11010119570101001X")
    check(m1 == "110101********001X", f"身份证打码正确：{m1}")
    m2 = _打码电话("13800138000")
    check(m2 == "138****8000", f"电话打码正确：{m2}")

    # 15. 导出 Excel（含打码）
    print("\n[11] 导出 Excel")
    导出文件 = os.path.join(临时目录, "导出.xlsx")
    rows = [
        {"name": "张三", "id_card": "11010119570101001X", "phone": "13800138000"},
        {"name": "李四", "id_card": "", "phone": ""},
    ]
    cols = [("name", "姓名"), ("id_card", "身份证"), ("phone", "电话")]
    export_to_excel(rows, 导出文件, cols)
    check(os.path.exists(导出文件), "Excel 导出成功")
    # 读回确认导出的身份证是打码的
    from openpyxl import load_workbook
    wb = load_workbook(导出文件)
    ws = wb.active
    导出身份证 = ws.cell(row=2, column=2).value
    check("*" in str(导出身份证), f"导出的身份证已打码：{导出身份证}")
    wb.close()

    # 总结
    print("\n" + "=" * 56)
    print(f"集成测试结果：通过 {通过} / 失败 {失败}")
    if 失败项:
        print("失败项：")
        for s in 失败项:
            print("   -", s)
    print("=" * 56)
    return 失败 == 0


if __name__ == "__main__":
    try:
        ok = main()
        sys.exit(0 if ok else 1)
    except Exception:
        print("\n[集成测试崩溃]")
        traceback.print_exc()
        sys.exit(2)
