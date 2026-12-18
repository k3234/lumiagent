"""Experience store: reuse verified answers before calling a model, and keep a reusable record."""

import json
import pathlib
import re
import time


def normalize(text):
    """Lowercases and strips punctuation so near-duplicate asks share a fingerprint."""
    lowered = text.lower()
    return re.sub(r"[\s\u3000,，。.!！?？:：;；\"'`()（）\[\]【】]+", " ", lowered).strip()


def tokens(text):
    """Splits normalized text into token set for Jaccard similarity."""
    return {token for token in normalize(text).split(" ") if token}


def similarity(left, right):
    """Jaccard overlap in [0, 1]."""
    a, b = tokens(left), tokens(right)
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class ExperienceStore:
    """Append-only JSONL store keyed by normalized prompt, with reuse statistics."""

    def __init__(self, path="experiments/model/experience.jsonl", threshold=0.9, ttl_days=30):
        self.path = pathlib.Path(path)
        self.threshold = threshold
        self.ttl_days = float(ttl_days)
        self.hits = 0
        self.misses = 0
        self.saved_calls = 0
        self._cache = None
        self._cache_mtime = 0.0

    def load(self):
        """Reads entries with an mtime-based cache so lookups stay cheap."""
        if not self.path.exists():
            return []
        mtime = self.path.stat().st_mtime
        if self._cache is not None and mtime == self._cache_mtime:
            return self._cache
        entries = []
        for line in self.path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        self._cache = entries
        self._cache_mtime = mtime
        return entries

    def record(self, prompt, answer, verdict, contract=None, model="", cost=0.0):
        """Stores one verified result; refused verdicts are not recorded."""
        if not verdict:
            return False
        entry = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "key": normalize(prompt),
            "answer": answer,
            "contract": contract or {},
            "model": model,
            "cost": round(float(cost), 6),
        }
        self.path.parent.mkdir(parents=True, exist_ok=True)
        existing = self.load()
        key = entry["key"]
        if any(item.get("key") == key for item in existing):
            kept = [item for item in existing if item.get("key") != key]
            kept.append(entry)
            with self.path.open("w", encoding="utf-8") as handle:
                for item in kept:
                    handle.write(json.dumps(item, ensure_ascii=False) + "\n")
        else:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return True

    def lookup(self, prompt, model=None):
        """Returns the closest verified entry above threshold, skipping stale or other-model ones."""
        best = None
        best_score = 0.0
        for entry in self.load():
            if model is not None and entry.get("model") != model:
                continue
            if self.is_stale(entry):
                continue
            score = similarity(prompt, entry.get("key", ""))
            if score > best_score:
                best, best_score = entry, score
        if best is not None and best_score >= self.threshold:
            self.hits += 1
            self.saved_calls += 1
            return best
        self.misses += 1
        return None

    def is_stale(self, entry):
        """True when the entry is older than ttl_days; entries without a timestamp are kept."""
        stamp = entry.get("ts")
        if not stamp or self.ttl_days <= 0:
            return False
        try:
            age_s = time.time() - time.mktime(time.strptime(stamp, "%Y-%m-%dT%H:%M:%S"))
        except ValueError:
            return False
        return age_s > self.ttl_days * 86400

    def stats(self):
        total = self.hits + self.misses
        return {
            "hits": self.hits,
            "misses": self.misses,
            "saved_calls": self.saved_calls,
            "hit_rate": round(self.hits / total, 3) if total else 0.0,
        }
