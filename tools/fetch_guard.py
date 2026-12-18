"""Guarded external fetch: allowlist, size/type caps, sha256 manifest, re-check mode."""

import argparse
import hashlib
import json
import os
import pathlib
import sys
import time
import urllib.parse
import urllib.request

MANIFEST = pathlib.Path("experiments/model/external/manifest.jsonl")
ALLOW_EXT = {".md", ".txt", ".json", ".csv"}
ALLOW_TYPE = ("text/", "application/json")
MAX_BYTES = 2 * 1024 * 1024


def allow_hosts():
    raw = os.environ.get("FETCH_ALLOW_HOSTS", "")
    return {item.strip().lower() for item in raw.split(",") if item.strip()}


def check_url(url, max_bytes):
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise SystemExit("deny: scheme must be https")
    host = (parsed.hostname or "").lower()
    if host not in allow_hosts():
        raise SystemExit(f"deny: host {host!r} not in FETCH_ALLOW_HOSTS")
    ext = pathlib.Path(parsed.path).suffix.lower()
    if ext not in ALLOW_EXT:
        raise SystemExit(f"deny: extension {ext!r} not in {sorted(ALLOW_EXT)} (archives refused)")
    if max_bytes > MAX_BYTES:
        raise SystemExit("deny: max-bytes above hard cap")
    return host, ext


def fetch(url, max_bytes):
    req = urllib.request.Request(url, headers={"User-Agent": "hermes-fetch-guard/1"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if not ctype.startswith(ALLOW_TYPE):
            raise SystemExit(f"deny: content-type {ctype!r} not allowed")
        blob = resp.read(max_bytes + 1)
    if len(blob) > max_bytes:
        raise SystemExit(f"deny: body larger than {max_bytes} bytes")
    if not blob:
        raise SystemExit("deny: empty body")
    return blob, ctype


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--max-bytes", type=int, default=1024 * 1024)
    parser.add_argument("--expect-sha256", default="")
    parser.add_argument("--recheck", action="store_true")
    args = parser.parse_args()

    host, ext = check_url(args.url, args.max_bytes)
    out = pathlib.Path(args.out)
    if out.suffix.lower() not in ALLOW_EXT:
        raise SystemExit(f"deny: output extension {out.suffix!r} not allowed")

    blob, ctype = fetch(args.url, args.max_bytes)
    digest = hashlib.sha256(blob).hexdigest()

    if args.recheck:
        if not out.exists():
            raise SystemExit("recheck: local file missing")
        local = hashlib.sha256(out.read_bytes()).hexdigest()
        state = "match" if local == digest else "mismatch"
        print(f"recheck {state} remote={digest[:16]} local={local[:16]}")
        sys.exit(0 if state == "match" else 1)

    if args.expect_sha256 and args.expect_sha256 != digest:
        raise SystemExit("deny: sha256 mismatch with expected")

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(blob)
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open("a", encoding="utf-8") as handle:
        handle.write(
            json.dumps(
                {
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
                    "url": args.url,
                    "host": host,
                    "ext": ext,
                    "content_type": ctype,
                    "bytes": len(blob),
                    "sha256": digest,
                    "path": str(out).replace("\\", "/"),
                },
                ensure_ascii=False,
            )
            + "\n"
        )
    print(f"ok {out} bytes={len(blob)} sha256={digest[:16]} type={ctype}")


if __name__ == "__main__":
    main()
