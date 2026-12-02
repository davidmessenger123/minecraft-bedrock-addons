"""
Evaluate the generated Molang animation expressions over time.

This is a sanity check that the walk cycle really does swing, and by how
much: it samples the leg rotation the generator produced and reports the
peak-to-peak amplitude and the cycle rate.

Usage: python3 tools/check_motion.py
"""
from __future__ import annotations

import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

RP = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                  "build", "resource_pack")


def evaluate(expr: str, life_time: float, move_speed: float) -> float:
    """
    Evaluate the subset of Molang the generator emits.

    A strict recursive-descent parser, not eval(): any modified animation
    JSON under build/ is untrusted input and must not execute Python.
    Allowed: numbers, + - * / %, parentheses, unary minus,
    math.cos/sin/max/min/abs/sqrt/floor/round, and the two queries the
    generator emits (query.life_time, query.modified_move_speed).
    Anything else raises.
    """

    def tokenize(s: str) -> list[str]:
        toks: list[str] = []
        i = 0
        while i < len(s):
            c = s[i]
            if c.isspace():
                i += 1
                continue
            if c in "(),+-*/%":
                toks.append(c)
                i += 1
                continue
            m = re.match(r"\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", s[i:])
            if m:
                toks.append(m.group(0))
                i += m.end()
                continue
            m = re.match(r"(?:math|query)\.[a-z_]+", s[i:])
            if m:
                toks.append(m.group(0))
                i += m.end()
                continue
            raise ValueError(f"check_motion: unexpected character {c!r} in {expr!r}")
        toks.append("$")
        return toks

    toks = tokenize(expr)
    pos = [0]

    def peek() -> str:
        return toks[pos[0]]

    def eat() -> str:
        t = toks[pos[0]]
        pos[0] += 1
        return t

    QUERIES = {"query.life_time": life_time,
               "query.modified_move_speed": move_speed}
    FUNCS = {"math.cos": math.cos, "math.sin": math.sin,
             "math.abs": abs, "math.sqrt": math.sqrt,
             "math.floor": math.floor, "math.round": round}
    BIFUNCS = {"math.max": max, "math.min": min}

    def primary() -> float:
        t = eat()
        if t == "(":
            v = addsub()
            if eat() != ")":
                raise ValueError(f"check_motion: missing ) in {expr!r}")
            return v
        if t == "-":
            return -primary()
        if t == "+":
            return primary()
        if t in QUERIES:
            return QUERIES[t]
        if t in FUNCS:
            if eat() != "(":
                raise ValueError(f"check_motion: {t} needs ( in {expr!r}")
            v = addsub()
            if eat() != ")":
                raise ValueError(f"check_motion: missing ) in {expr!r}")
            return FUNCS[t](v)
        if t in BIFUNCS:
            if eat() != "(":
                raise ValueError(f"check_motion: {t} needs ( in {expr!r}")
            a = addsub()
            if eat() != ",":
                raise ValueError(f"check_motion: {t} needs two args in {expr!r}")
            b = addsub()
            if eat() != ")":
                raise ValueError(f"check_motion: missing ) in {expr!r}")
            return BIFUNCS[t](a, b)
        m = re.fullmatch(r"\d+(?:\.\d+)?(?:[eE][-+]?\d+)?", t)
        if m:
            return float(t)
        raise ValueError(f"check_motion: unexpected token {t!r} in {expr!r}")

    def muldiv() -> float:
        v = primary()
        while peek() in ("*", "/", "%"):
            op = eat()
            r = primary()
            v = v * r if op == "*" else v / r if op == "/" else v % r
        return v

    def addsub() -> float:
        v = muldiv()
        while peek() in ("+", "-"):
            op = eat()
            r = muldiv()
            v = v + r if op == "+" else v - r
        return v

    result = addsub()
    if peek() != "$":
        raise ValueError(f"check_motion: trailing tokens in {expr!r}")
    return result


def main() -> int:
    problems: list[str] = []
    print(f"{'animation':46s} {'bone':16s} {'amp':>7s} {'cycle/s':>8s}")

    for f in sorted(os.listdir(os.path.join(RP, "animations"))):
        d = json.load(open(os.path.join(RP, "animations", f), encoding="utf-8"))
        for aid, anim in d["animations"].items():
            for bone, chans in anim.get("bones", {}).items():
                for axis, val in enumerate(chans.get("rotation", [])):
                    if not isinstance(val, str):
                        continue
                    samples = [evaluate(val, t / 60.0, 0.4) for t in range(0, 240)]
                    amp = (max(samples) - min(samples)) / 2.0
                    # count zero crossings to get the cycle rate
                    crossings = sum(
                        1 for a, b in zip(samples, samples[1:]) if a <= 0 < b)
                    rate = crossings / 4.0
                    print(f"{aid:46s} {bone:16s} {amp:7.2f} {rate:8.2f}")
                    if amp < 1.0:
                        problems.append(
                            f"{aid} / {bone} axis {axis}: amplitude {amp:.2f} deg is "
                            f"too small to see")
                    if rate > 6.0:
                        problems.append(
                            f"{aid} / {bone} axis {axis}: {rate:.1f} cycles per second "
                            f"is too fast to read")

    if problems:
        print(f"\n{len(problems)} PROBLEM(S):")
        for p in problems:
            print("  -", p)
        return 1
    print("\nEvery animated channel swings visibly, at a readable rate.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
