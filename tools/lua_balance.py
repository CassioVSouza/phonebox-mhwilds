"""Crude sanity check for a Lua file: strip comments and strings, then count block openers vs 'end'.
No Lua interpreter is needed. Usage: python -I lua_balance.py file.lua"""
import re, sys

s = open(sys.argv[1], encoding="utf-8").read()
s = re.sub(r"--\[\[.*?\]\]", "", s, flags=re.S)
s = re.sub(r"--[^\n]*", "", s)
s = re.sub(r'"(?:\\.|[^"\\\n])*"', '""', s)
s = re.sub(r"'(?:\\.|[^'\\\n])*'", "''", s)
toks = re.findall(r"\b(function|if|do|end|repeat|until)\b", s)
opens = sum(1 for t in toks if t in ("function", "if", "do", "repeat"))
closes = sum(1 for t in toks if t in ("end", "until"))
print("openers", opens, "closers", closes, "OK" if opens == closes else "MISMATCH")
