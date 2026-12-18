# tests/test_cli_smoke.py — CLI 全量命令冒烟：本地配置类命令不触网、不睡、可回归

import json

import yuanheng.cli as cli


MODELS = {"models": [
    {"name": "qwen2.5:7b", "api_url": "http://127.0.0.1:11434/api/generate",
     "type": "local", "description": "本地测试模型"},
    {"name": "deepseek-chat", "api_url": "https://api.deepseek.com/chat/completions",
     "type": "cloud", "description": "云端测试模型"},
], "default_model": "qwen2.5:7b"}

COMMANDS = [
    "/help",
    "/models",
    "/import",
    "/import kimi",
    "/status",
    "/mode 省资源",
    "/mode",
    "/pool",
    "/pool local",
    "/cost",
    "/index",
    "/find",
    "/find 模型池",
    "/trace",
    "/trace last",
    "/device",
    "/device apply",
    "/guard",
    "/guard strict",
    "/guard weird",
    "/guard balanced",
    "/history",
    "/new",
    "/workers",
    "/do sys_info",
    "/do list_dir .",
    "/do echo_worker hello",
    "/lang",
    "/lang xx_YY",
    "/note",
    "/insight",
    "/switch deepseek-chat",
    "/switch qwen2.5:7b",
    "/add", "test-local", "http://127.0.0.1:11434/api/generate", "测试模型",
    "/route",
    "exit",
]


def test_cli_full_command_sweep(tmp_path, monkeypatch, capsys):
    (tmp_path / "models.json").write_text(json.dumps(MODELS, ensure_ascii=False),
                                          encoding="utf-8")
    monkeypatch.chdir(tmp_path)

    seq = list(COMMANDS)

    def fake_input(_prompt=""):
        if not seq:
            raise EOFError
        return seq.pop(0)

    monkeypatch.setattr("builtins.input", fake_input)
    cli.main()
    out = capsys.readouterr().out

    # 每条命令的关键证据（硬编码中文输出，不受语言包影响）
    for marker in (
        "可用模型列表", "可导入的国内模型", "已导入", "元衡状态快照",
        "设备档位已切换", "模型池漏斗结果", "费用整合", "当前保留条数",
        "资源索引已刷新", "资源索引 0 条", "检索「模型池」命中 0 条",
        "最近完成任务 0 条", "没有任务记录",
        "设备档位建议", "调优参数已保存",
        "网关失败策略：", "已切换：strict", "未知策略：weird", "已切换：balanced",
        "对话历史已清空", "执行器注册表", "系统：", "hello",
        "xx_YY", "用法：/note", "三库条数", "已切换到模型：",
        "已添加并保存", "暂无路由记录",
    ):
        assert marker in out, f"缺少输出标记：{marker}"

    # 导入写进了临时 models.json，没有污染仓库配置
    saved = json.loads((tmp_path / "models.json").read_text(encoding="utf-8"))
    names = [m["name"] for m in saved["models"]]
    assert "kimi-k2" in names and "test-local" in names
