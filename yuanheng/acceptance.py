"""Output contracts in Python: contains / numeric tolerance / max_chars, same rules as the Rust side."""

import re

NUM = re.compile(r"-?\d+(?:\.\d+)?")


def check(answer, contract):
    """Returns (passed, failures): every rule in the contract must hold."""
    failures = []
    text = answer or ""
    for needle in contract.get("contains") or []:
        if needle.lower() not in text.lower():
            failures.append(f"missing:{needle}")
    wanted = contract.get("numeric")
    if wanted is not None:
        numbers = [float(item) for item in NUM.findall(text)]
        tolerance = float(contract.get("tolerance", 0.01))
        if not any(abs(value - float(wanted)) <= tolerance for value in numbers):
            failures.append(f"numeric:{wanted}")
    limit = contract.get("max_chars")
    if limit is not None and len(text.strip()) > int(limit):
        failures.append(f"too_long:{len(text.strip())}>{limit}")
    return (not failures), failures
