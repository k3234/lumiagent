# tests/test_aigc_label.py —— Task 10（AIGC 标识预留 + 台账）测试
# 纯本地，零网络；台账走 tmp_path，不污染 output/。

import farquest.gateway.aigc_label as al


def test_internal_prototype_boundary():
    """服务边界硬要求：内部原型，不承诺公众服务，显式标识默认不启用。"""
    assert al.SERVICE_SCOPE == "internal-prototype"
    assert al.PUBLIC_SERVICE is False
    # 默认不加标；显式 enabled=True 才加
    assert al.append_explicit_label("答案") == "答案"
    assert al.EXPLICIT_LABEL in al.append_explicit_label("答案", enabled=True)


def test_explicit_label_formats():
    """加标格式：正文 + 空行 + 标签；空正文只返回标签本身。"""
    out = al.append_explicit_label("答案", enabled=True)
    assert out == f"答案\n\n{al.EXPLICIT_LABEL}"
    assert al.append_explicit_label("", enabled=True) == al.EXPLICIT_LABEL


def test_implicit_label_fields():
    """隐式标识：元数据块携带来源（model/trace_id/版本/边界），不改正文。"""
    meta = al.implicit_label("glm", trace_id="abc123")
    assert meta["aigc"] is True
    assert meta["model"] == "glm"
    assert meta["trace_id"] == "abc123"
    assert meta["service_scope"] == "internal-prototype"
    assert meta["label_version"] == al.LABEL_VERSION
    assert meta["ts"]  # 时间戳就位


def test_registry_roundtrip(tmp_path):
    """台账：登记可写、可读回、字段完整（含 note 附加信息）。"""
    path = tmp_path / "aigc_registry.jsonl"
    rec = al.register_record("glm", trace_id="t1", note="首次启用演示", path=path)
    loaded = al.load_records(path=path)
    assert len(loaded) == 1
    assert loaded[0]["trace_id"] == "t1"
    assert loaded[0]["note"] == "首次启用演示"
    assert loaded[0]["aigc"] is True
    assert rec == loaded[0]


def test_load_records_missing_file(tmp_path):
    """台账文件不存在 → 空列表（不报错，能力就位即可查）。"""
    assert al.load_records(path=tmp_path / "nope.jsonl") == []
