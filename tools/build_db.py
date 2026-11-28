# -*- coding: utf-8 -*-
"""data/*.parquet 를 SQLite 파일 my_data.db 하나로 만든다 (DB Browser for SQLite 로 열어 보기용).

    python tools/build_db.py

- 테이블 · 열 · 행은 parquet 그대로 옮긴다. 키(PRIMARY KEY)와 외래 키(FOREIGN KEY)를 건다.
- 외래 키를 어기는 행도 지우지 않고 넣는다(원본 = DB). 어기는 행은 끝에 세어서 보여 준다.
- SQLite에는 DATE 형식이 없어 날짜는 'YYYY-MM-DD' 글자로 들어간다.
- 앱(app.js)은 이 파일을 쓰지 않는다. 매번 새로 만든다.
"""
import os
import sqlite3

import duckdb

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
DB = os.path.join(ROOT, "my_data.db")

DDL = {
    "employees": """CREATE TABLE employees (
        emp_id TEXT PRIMARY KEY, dept TEXT, job_family TEXT, grade TEXT, position TEXT,
        employment_type TEXT, hire_date TEXT, hire_source TEXT, career_years_at_hire INTEGER,
        leave_date TEXT, leave_reason TEXT)""",
    "attendance": """CREATE TABLE attendance (
        emp_id TEXT REFERENCES employees(emp_id), work_date TEXT, work_type TEXT,
        regular_hours REAL, overtime_hours REAL,
        PRIMARY KEY (emp_id, work_date))""",
    "payroll": """CREATE TABLE payroll (
        pay_month TEXT, emp_id TEXT REFERENCES employees(emp_id), pay_item TEXT, amount INTEGER,
        PRIMARY KEY (pay_month, emp_id, pay_item))""",
    "reviews": """CREATE TABLE reviews (
        emp_id TEXT REFERENCES employees(emp_id), review_year INTEGER, rating TEXT,
        PRIMARY KEY (emp_id, review_year))""",
    "job_openings": """CREATE TABLE job_openings (
        opening_id TEXT PRIMARY KEY, dept TEXT, job_family TEXT, opening_type TEXT,
        open_date TEXT, close_date TEXT, status TEXT,
        replaced_emp_id TEXT REFERENCES employees(emp_id))""",
    "applicants": """CREATE TABLE applicants (
        applicant_id TEXT PRIMARY KEY, opening_id TEXT REFERENCES job_openings(opening_id),
        apply_date TEXT, source TEXT, last_stage TEXT,
        hired_emp_id TEXT REFERENCES employees(emp_id))""",
}


PK = {
    "employees": ["emp_id"],
    "attendance": ["emp_id", "work_date"],
    "payroll": ["pay_month", "emp_id", "pay_item"],
    "reviews": ["emp_id", "review_year"],
    "job_openings": ["opening_id"],
    "applicants": ["applicant_id"],
}
FK = [  # (자식 테이블, 열, 부모 테이블, 열)
    ("attendance", "emp_id", "employees", "emp_id"),
    ("payroll", "emp_id", "employees", "emp_id"),
    ("reviews", "emp_id", "employees", "emp_id"),
    ("job_openings", "replaced_emp_id", "employees", "emp_id"),
    ("applicants", "opening_id", "job_openings", "opening_id"),
    ("applicants", "hired_emp_id", "employees", "emp_id"),
]


def precheck(src):
    """만들기 전에 parquet 원본에서 키 중복과 가리키는 값이 있는지 센다."""
    p = lambda t: "'" + os.path.join(DATA, f"{t}.parquet").replace("\\", "/") + "'"
    print("만들기 전 확인 (parquet 원본)")
    for t, cols in PK.items():
        k = ", ".join(cols)
        dup = src.execute(f"SELECT COUNT(*) FROM (SELECT {k} FROM {p(t)} GROUP BY ALL HAVING COUNT(*) > 1)").fetchone()[0]
        nul = src.execute(f"SELECT COUNT(*) FROM {p(t)} WHERE " + " OR ".join(f"{c} IS NULL" for c in cols)).fetchone()[0]
        print(f"  기본 키 {t}({k}): 중복 {dup} · 빈 값 {nul}")
    for ct, cc, pt, pc in FK:
        miss = src.execute(f"SELECT COUNT(*) FROM {p(ct)} WHERE {cc} IS NOT NULL AND {cc} NOT IN (SELECT {pc} FROM {p(pt)})").fetchone()[0]
        print(f"  외래 키 {ct}.{cc} → {pt}.{pc}: 상대 테이블에 없는 행 {miss}")
    print()


def main():
    precheck(duckdb.connect())
    if os.path.exists(DB):
        os.remove(DB)
    src = duckdb.connect()
    db = sqlite3.connect(DB)
    db.execute("PRAGMA foreign_keys = OFF")  # 어기는 행도 그대로 넣는다
    counts = {}
    for t, ddl in DDL.items():
        db.execute(ddl)
        path = os.path.join(DATA, f"{t}.parquet").replace("\\", "/")
        cols = [r[0] for r in src.execute(f"DESCRIBE SELECT * FROM '{path}'").fetchall()]
        # 날짜는 ISO 글자로
        sel = ", ".join(
            f"strftime({c}, '%Y-%m-%d') AS {c}" if typ == "DATE" else c
            for c, typ, *_ in src.execute(f"DESCRIBE SELECT * FROM '{path}'").fetchall())
        rows = src.execute(f"SELECT {sel} FROM '{path}'").fetchall()
        db.executemany(f"INSERT INTO {t} ({', '.join(cols)}) VALUES ({', '.join('?' * len(cols))})", rows)
        counts[t] = (src.execute(f"SELECT COUNT(*) FROM '{path}'").fetchone()[0],
                     db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
    db.commit()

    print("만든 뒤 수")
    print(f"{'테이블':<14}{'원본':>10}{'DB':>10}  같음")
    for t, (a, b) in counts.items():
        print(f"{t:<14}{a:>10,}{b:>10,}  {'예' if a == b else '아니오'}")

    print("\n외래 키를 어기는 행 수 (PRAGMA foreign_key_check)")
    bad = {}
    for table, _rowid, parent, fkid in db.execute("PRAGMA foreign_key_check").fetchall():
        col = [r for r in db.execute(f"PRAGMA foreign_key_list({table})").fetchall() if r[0] == fkid][0][3]
        bad[(table, col, parent)] = bad.get((table, col, parent), 0) + 1
    for t in DDL:
        for r in db.execute(f"PRAGMA foreign_key_list({t})").fetchall():
            key = (t, r[3], r[2])
            print(f"{t}.{r[3]} → {r[2]}.{r[4]}: {bad.get(key, 0)}")
    db.close()
    print(f"\n저장: {DB}")


if __name__ == "__main__":
    main()
