"""Inspect icons in utils/icons.py"""
with open("utils/icons.py") as f:
    text = f.read()
import re
keys = re.findall(r'"([a-z0-9_]+)":\s*\(', text)
print("Keys in utils/icons.py:", keys)
