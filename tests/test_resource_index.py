# tests/test_resource_index.py — 资源扫描、名称/描述检索、类型过滤、存盘

from yuanheng.resource_index import ResourceIndex


def _make_tree(tmp_path):
    docs = tmp_path / "docs"
    docs.mkdir()
    (docs / "router.md").write_text("# 路由插件说明\n\n按任务选模型。\n", encoding="utf-8")
    code = tmp_path / "code"
    code.mkdir()
    (code / "indexer.py").write_text('"""资源索引与检索"""\n\nVALUE = 1\n', encoding="utf-8")
    (code / "data.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    return tmp_path


def test_scan_collects_descriptions_and_kinds(tmp_path):
    root = _make_tree(tmp_path)
    entries = ResourceIndex([root]).scan()
    by_name = {entry["name"]: entry for entry in entries}

    assert by_name["router.md"]["kind"] == "doc"
    assert by_name["router.md"]["description"] == "路由插件说明"
    assert by_name["indexer.py"]["description"] == "资源索引与检索"
    assert by_name["data.csv"]["kind"] == "data"


def test_search_by_description(tmp_path):
    root = _make_tree(tmp_path)
    entries = ResourceIndex([root]).scan()

    result = ResourceIndex.search(entries, "资源索引")

    assert result and result[0]["name"] == "indexer.py"


def test_search_by_name_scores_higher(tmp_path):
    root = _make_tree(tmp_path)
    entries = ResourceIndex([root]).scan()

    result = ResourceIndex.search(entries, "router")

    assert result[0]["name"] == "router.md"


def test_kind_filter(tmp_path):
    root = _make_tree(tmp_path)
    entries = ResourceIndex([root]).scan()

    result = ResourceIndex.search(entries, "索引", kind="code")

    assert [entry["name"] for entry in result] == ["indexer.py"]


def test_missing_root_is_ignored_and_save_load_roundtrip(tmp_path):
    index = ResourceIndex([tmp_path / "nope"])
    entries = index.scan()
    assert entries == []

    saved = index.save([{"id": "doc:x", "kind": "doc", "name": "x.md",
                         "description": "示例", "path": "doc/x.md",
                         "mtime": 0, "size": 1}], tmp_path / "idx.json")
    assert ResourceIndex.load(saved)[0]["name"] == "x.md"


def test_skill_frontmatter_description(tmp_path):
    skill = tmp_path / "skills" / "html-deck"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: html-deck\ndescription: 生成演示文稿与幻灯片\n---\n\n# 用法\n",
        encoding="utf-8")

    entries = ResourceIndex([tmp_path]).scan()
    by_name = {entry["name"]: entry for entry in entries}

    assert by_name["SKILL.md"]["description"] == "生成演示文稿与幻灯片"
    assert by_name["SKILL.md"]["kind"] == "skill"
    assert ResourceIndex.search(entries, "演示文稿")[0]["name"] == "SKILL.md"


def test_root_inside_dot_directory_is_scanned(tmp_path):
    """外部技能库常放在 .trae-cn 下：点目录在根之上时不能整棵跳过"""
    root = tmp_path / ".cache" / "skills"
    root.mkdir(parents=True)
    (root / "demo.md").write_text("# 演示技能\n", encoding="utf-8")
    (root / "__pycache__").mkdir()
    (root / "__pycache__" / "junk.md").write_text("# 不该被收录\n", encoding="utf-8")

    names = [entry["name"] for entry in ResourceIndex([root]).scan()]

    assert names == ["demo.md"]
