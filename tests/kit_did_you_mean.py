"""Shared by the modules that build on did you mean: what they take from it lives here, so no test module imports another."""

import os
import sqlite3
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _make_title_index(dir_path, name, titles):
    """Write a minimal title index matching the real schema."""
    os.makedirs(dir_path, exist_ok=True)
    db_path = os.path.join(dir_path, f"{name}.db")
    conn = sqlite3.connect(db_path)
    conn.execute(
        "CREATE TABLE titles (path TEXT PRIMARY KEY, title TEXT, title_lower TEXT)"
    )
    conn.execute("CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT)")
    rows = [(f"A/{i}", t, t.lower()) for i, t in enumerate(titles)]
    conn.executemany("INSERT INTO titles VALUES (?,?,?)", rows)
    conn.commit()
    conn.close()
    return db_path
