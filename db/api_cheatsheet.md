# db_operations.py 公开函数速查表（共16个）

## 居民基础CRUD

1. `add_resident(name, gender="未知", birth_date=None, ..., conn=None)` — 新增一位居民，返回新记录id
2. `get_resident(resident_id)` — 按id查询居民，返回字典或None
3. `update_resident(resident_id, conn=None, **kwargs)` — 更新居民信息，自动更新updated_at
4. `delete_resident(resident_id)` — 软删除居民（设is_deleted=1）
5. `search_residents(name=None, gender=None, min_age=None, max_age=None, grid_name=None, tag_name=None, keyword=None, limit=200, offset=0)` — 灵活搜索居民，支持多条件筛选和标签JOIN
6. `count_residents(**conditions)` — 统计符合条件的居民人数，参数同search_residents

## 动态扩展字段（resident_extra表）

7. `add_extra_field(resident_id, field_key, field_value, category=None, source_type="document", conn=None)` — 为居民添加扩展字段，居民不存在返回-1
8. `get_extra_fields(resident_id, category=None, conn=None)` — 获取居民所有扩展字段，可按category筛选
9. `update_extra_field(extra_id, field_value, source_type=None, conn=None)` — 更新扩展字段的值和/或来源类型
10. `delete_extra_field(extra_id)` — 真删除扩展字段（物理删除）

## 标签操作（tag表）

11. `add_tag(resident_id, tag_name, source_type, confidence=1.0, evidence=None, conn=None)` — 为居民打标签，source_type不合法抛ValueError；conn参数支持事务复用
12. `get_tags(resident_id, source_type=None, confirmed=None)` — 获取居民标签，可选筛选来源类型和确认状态
13. `confirm_tag(tag_id)` — 确认标签（confirmed设为1）
14. `delete_tag(tag_id)` — 真删除标签（物理删除）

## 标签字典操作（tag_dict表）

15. `get_all_tag_names()` — 获取所有标签字典条目（含tag_name/description/is_sensitive/is_builtin）
16. `add_custom_tag(tag_name, description=None)` — 用户自定义新标签，INSERT OR IGNORE防重复，返回id

## import_pipeline.py 新增函数（非db模块，供后续开发参考）

17. `import_tags(tags_list, resident_id_map, veto_tags=None, conn=None)` — 批量写入标签，返回 `{imported, skipped, errors}`
18. `run_full_pipeline(chunk_text, source_file="")` — 端到端导入：抽取→推断→预览→全部入库
