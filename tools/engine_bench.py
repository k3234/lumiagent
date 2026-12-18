"""本地推理引擎调优台：一次只变一个参数，结果落 CSV

为什么要有这个文件：
    "老设备该调什么"不能靠猜。num_ctx 决定 KV cache 占多少内存，
    num_thread 决定能用多少核；两者都直接影响墙钟与吞吐。
    本工具同时支持 Ollama 协议与 OpenAI 兼容协议（mistral.rs / llama.cpp server），
    同一脚本即可做引擎 A/B，先把可调项量化。

用法：
    python tools/engine_bench.py --axis ctx      # 512 / 2048 / 4096
    python tools/engine_bench.py --axis threads  # 2 / 4 / 8（固定 ctx=2048）
    python tools/engine_bench.py --model local-rust --style openai
    python tools/engine_bench.py --model qwen2.5:7b --predict 48

纪律：
    1. 一次只跑一个轴，两个轴分开跑（单变量）
    2. 结果写 experiments/engine_bench.csv，不只打印
    3. 引擎换成 Rust/C++ 后可用同一脚本复测，口径不变
"""

import argparse
import csv
import json
import time
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
CSV_PATH = ROOT / "experiments" / "engine_bench.csv"
FIELDS = ["ts", "model", "axis", "num_ctx", "num_thread", "wall_s",
          "prompt_tokens", "eval_tokens", "tok_per_s", "ok", "error"]


def local_model(model_name):
    """从 models.json 找一个本地模型，返回 (name, url, api_style)"""
    config = json.loads((ROOT / "models.json").read_text(encoding="utf-8"))
    for model in config.get("models", []):
        if model.get("type") != "local":
            continue
        if model_name and model.get("name") != model_name:
            continue
        style = model.get("api_style", "ollama")
        url = model.get("api_url", "")
        if style == "ollama":
            url = url.replace("/api/generate", "/api/chat")
        return model.get("name"), url, style
    raise SystemExit(f"models.json 里没有可用的本地模型：{model_name or '任意'}")


def run_once(url, model, prompt, predict, num_ctx=None, num_thread=None, style="ollama"):
    """发一次非流式请求，返回一行观测；Ollama 与 OpenAI 兼容引擎共用同一口径"""
    if style == "openai":
        payload = {"model": model, "messages": [{"role": "user", "content": prompt}],
                   "stream": False, "max_tokens": predict}
    else:
        options = {"num_predict": predict}
        if num_ctx is not None:
            options["num_ctx"] = num_ctx
        if num_thread is not None:
            options["num_thread"] = num_thread
        payload = {"model": model, "messages": [{"role": "user", "content": prompt}],
                   "stream": False, "keep_alive": "10m", "options": options}
    started = time.perf_counter()
    try:
        response = requests.post(url, json=payload, timeout=300)
        wall = time.perf_counter() - started
        if response.status_code != 200:
            return wall, 0, 0, 0.0, False, f"HTTP {response.status_code}"
        data = response.json()
        if style == "openai":
            usage = data.get("usage", {}) or {}
            prompt_tokens = int(usage.get("prompt_tokens", 0) or 0)
            eval_tokens = int(usage.get("completion_tokens", 0) or 0)
            eval_ns = 0
        else:
            prompt_tokens = int(data.get("prompt_eval_count", 0) or 0)
            eval_tokens = int(data.get("eval_count", 0) or 0)
            eval_ns = int(data.get("eval_duration", 0) or 0)
        tok_per_s = eval_tokens / (eval_ns / 1e9) if eval_ns else 0.0
        return wall, prompt_tokens, eval_tokens, tok_per_s, True, ""
    except Exception as exc:  # 连接失败/超时都记一行，别让整批中断
        return time.perf_counter() - started, 0, 0, 0.0, False, str(exc)[:80]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="", help="本地模型名；空则取第一个")
    parser.add_argument("--axis", choices=["ctx", "threads"], required=True)
    parser.add_argument("--values", default="", help="逗号分隔；空则用默认网格")
    parser.add_argument("--style", choices=["", "ollama", "openai"], default="",
                        help="空=按 models.json 的 api_style；本地 Rust/C++ 引擎选 openai")
    parser.add_argument("--predict", type=int, default=48)
    parser.add_argument("--prompt", default="用一句话说明缓存的作用。")
    args = parser.parse_args()

    model, url, style = local_model(args.model)
    style = args.style or style
    if args.values:
        values = [int(value) for value in args.values.split(",") if value.strip()]
    elif args.axis == "ctx":
        values = [512, 2048, 4096]
    else:
        values = [2, 4, 8]

    # 先热身一次：把模型加载进来，后续只测参数差异（热身单独记一行）
    warm = run_once(url, model, args.prompt, args.predict, style=style)
    rows = [[time.strftime("%Y-%m-%dT%H:%M:%S"), model, "warmup", "", "",
             round(warm[0], 2), warm[1], warm[2], round(warm[3], 2),
             warm[4], warm[5]]]

    for value in values:
        num_ctx = value if args.axis == "ctx" else 2048
        num_thread = value if args.axis == "threads" else None
        wall, pin, pout, speed, ok, error = run_once(
            url, model, args.prompt, args.predict, num_ctx, num_thread, style)
        row = [time.strftime("%Y-%m-%dT%H:%M:%S"), model, args.axis,
               num_ctx, num_thread if num_thread is not None else "",
               round(wall, 2), pin, pout, round(speed, 2), ok, error]
        rows.append(row)
        print(f"{args.axis}={value:>5} 墙钟 {wall:6.2f}s  "
              f"进{pin:>4}/出{pout:>4}  {speed:5.1f} tok/s  {'ok' if ok else error}")

    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    write_header = not CSV_PATH.exists()
    with CSV_PATH.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        if write_header:
            writer.writerow(FIELDS)
        writer.writerows(rows)
    print(f"已追加 {len(rows)} 行 → {CSV_PATH}")


if __name__ == "__main__":
    main()
