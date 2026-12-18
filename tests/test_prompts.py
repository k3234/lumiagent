# tests/test_prompts.py — 仅英文系统提示与输出清理

from yuanheng.prompts import DEFAULT_SYSTEM_PROMPT, clean_output, system_prompt


def test_default_prompt_is_english(monkeypatch):
    monkeypatch.delenv("YUANHENG_SYSTEM_PROMPT", raising=False)
    prompt = system_prompt()
    assert prompt == DEFAULT_SYSTEM_PROMPT
    for keyword in ["Answer directly", "Do not repeat", "Do not show",
                    "English only", "correct grammar"]:
        assert keyword in prompt
    # 提示词里不能残留中文，避免被外部平台按中文特征识别
    assert not any("\u4e00" <= char <= "\u9fff" for char in prompt)


def test_prompt_override_and_disable(monkeypatch):
    monkeypatch.setenv("YUANHENG_SYSTEM_PROMPT", "  Answer in one line.  ")
    assert system_prompt() == "Answer in one line."

    monkeypatch.setenv("YUANHENG_SYSTEM_PROMPT", "")
    assert system_prompt() == ""  # 空值表示关闭


def test_clean_output_removes_think_and_special_tokens():
    raw = "<think>先想三步</think>答案是 42。<|im_end|>"
    assert clean_output(raw) == "答案是 42。"


def test_clean_output_keeps_normal_wording():
    raw = "好的，结论是 42。"
    assert clean_output(raw) == raw


def test_clean_output_trims_trailing_spaces_but_keeps_indent():
    raw = "    x = 1   \n    y = 2\t\n"
    assert clean_output(raw) == "    x = 1\n    y = 2"
