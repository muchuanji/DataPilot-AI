from __future__ import annotations
import io
import re
import math
import sqlite3
import time
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

MAX_CSV_BYTES = 2_000_000
MAX_ROWS = 50_000
MAX_COLUMNS = 80
MAX_RESULT_ROWS = 100
SAMPLE = Path(__file__).resolve().parents[1] / "data" / "orders.csv"

def clean_value(value: Any) -> Any:
    if isinstance(value, np.generic):
        value = value.item()
    if value is None or (isinstance(value, float) and not math.isfinite(value)):
        return None
    return value

def records(frame: pd.DataFrame) -> list[dict]:
    return [{str(k): clean_value(v) for k,v in r.items()} for r in frame.to_dict(orient="records")]

def load_data(csv_text: str | None = None) -> pd.DataFrame:
    if csv_text is not None and len(csv_text.encode("utf-8")) > MAX_CSV_BYTES:
        raise ValueError("CSV 超过 2 MB 限制。")
    source = io.StringIO(csv_text.lstrip("\ufeff")) if csv_text is not None else SAMPLE
    try:
        df = pd.read_csv(source, nrows=MAX_ROWS + 1)
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeError) as exc:
        raise ValueError(f"无法读取 CSV：{exc}") from exc
    if df.empty or len(df) > MAX_ROWS or len(df.columns) > MAX_COLUMNS:
        raise ValueError("CSV 必须包含 1–50,000 行，且不超过 80 列。")
    names, seen = [], set()
    for i, original in enumerate(df.columns):
        name = re.sub(r"[^\w]+", "_", str(original).strip(), flags=re.UNICODE).strip("_").lower() or f"column_{i+1}"
        if name[0].isdigit():
            name = "col_" + name
        base = name
        j = 2
        while name in seen:
            name = f"{base}_{j}"
            j += 1
        seen.add(name)
        names.append(name)
    df.columns = names
    return df

def profile(df: pd.DataFrame) -> dict:
    columns = []
    for col in df:
        series = df[col]
        entry = {"name": col, "type": str(series.dtype), "missing": int(series.isna().sum()),
                 "unique": int(series.nunique())}
        if pd.api.types.is_numeric_dtype(series):
            entry.update({"min": clean_value(series.min()), "max": clean_value(series.max()),
                          "mean": clean_value(series.mean())})
        columns.append(entry)
    return {"rows": len(df), "columns": columns, "duplicates": int(df.duplicated().sum()),
            "missing_cells": int(df.isna().sum().sum()), "preview": records(df.head(6).fillna(np.nan))}

# SQLite enforces read-only access independently of the model's instructions.
SAFE_FUNCTIONS = {
    "abs","avg","count","sum","total","min","max","round","lower","upper","length",
    "trim","ltrim","rtrim","substr","substring","replace","instr","coalesce","ifnull",
    "nullif","iif","date","datetime","strftime","julianday","unixepoch","cast","typeof",
    "printf","format","group_concat","row_number","rank","dense_rank","lag","lead",
    "first_value","last_value","nth_value","ntile","percent_rank","cume_dist","glob","like",
    "floor","ceil","ceiling","sqrt","pow","power","log","ln","exp","mod","sign"
}

def query_sql(df: pd.DataFrame, sql: str) -> dict:
    sql = sql.strip()
    if not re.match(r"^(SELECT|WITH)\b", sql, re.I) or len(sql) > 15_000:
        raise ValueError("只允许 SELECT 或 WITH 查询，且长度不超过 15,000 字符。")
    conn = sqlite3.connect(":memory:")
    try:
        df.to_sql("dataset", conn, index=False, if_exists="replace")
        conn.execute("PRAGMA query_only=ON")
        def authorize(action, arg1, arg2, db, trigger):
            if action == sqlite3.SQLITE_SELECT:
                return sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_READ:
                if arg1 == "dataset" and db == "main":
                    return sqlite3.SQLITE_OK
                # SQLite emits a synthetic COUNT(*) read of a transient CTE
                # with no database and an empty column name. Underlying real
                # table reads are separately authorized. Actual system tables
                # have a database name and remain denied.
                if db is None and arg2 == "" and arg1 not in ("sqlite_master", "sqlite_schema", "sqlite_temp_master", "sqlite_temp_schema"):
                    return sqlite3.SQLITE_OK
            if action == sqlite3.SQLITE_FUNCTION and (arg2 or "").lower() in SAFE_FUNCTIONS:
                return sqlite3.SQLITE_OK
            if action == getattr(sqlite3, "SQLITE_RECURSIVE", -999):
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_DENY
        conn.set_authorizer(authorize)
        start = time.monotonic()
        steps = 0
        def limit():
            nonlocal steps
            steps += 1
            return int(steps > 3000 or time.monotonic()-start > 3)
        conn.set_progress_handler(limit, 1000)
        cursor = conn.execute(sql)
        cols = [x[0] for x in cursor.description]
        rows = cursor.fetchmany(MAX_RESULT_ROWS+1)
        return {"columns": cols, "rows": [[clean_value(v) for v in row] for row in rows[:MAX_RESULT_ROWS]],
                "truncated": len(rows)>MAX_RESULT_ROWS, "sql": sql}
    except sqlite3.Error as exc:
        raise ValueError(f"SQL 查询失败：{exc}") from exc
    finally:
        conn.close()

def numeric_stats(df: pd.DataFrame, column: str) -> dict:
    if column not in df or not pd.api.types.is_numeric_dtype(df[column]):
        raise ValueError("请选择存在的数值列。")
    s = df[column].dropna().astype(float)
    s = s[np.isfinite(s)]
    if s.empty:
        raise ValueError("没有有效数值。")
    q1,q3 = s.quantile([.25,.75])
    iqr = q3-q1
    return {k: clean_value(v) for k,v in {"column":column,"n":len(s),"mean":s.mean(),"median":s.median(),
         "std":s.std(),"min":s.min(),"max":s.max(),"q1":q1,"q3":q3,"iqr":iqr,
         "iqr_lower":q1-1.5*iqr,"iqr_upper":q3+1.5*iqr,
         "iqr_outliers":int(((s<q1-1.5*iqr)|(s>q3+1.5*iqr)).sum())}.items()}

def correlation(df: pd.DataFrame, x: str, y: str) -> dict:
    if x == y or any(c not in df or not pd.api.types.is_numeric_dtype(df[c]) for c in [x,y]):
        raise ValueError("请选择两个不同的数值列。")
    pair = df[[x,y]].replace([np.inf,-np.inf],np.nan).dropna()
    if len(pair)<3 or pair[x].nunique()<2 or pair[y].nunique()<2:
        raise ValueError("有效样本太少或变量为常量。")
    r,p = stats.pearsonr(pair[x],pair[y])
    return {"x":x,"y":y,"n":len(pair),"pearson_r":float(r),"p_value":float(p),"r_squared":float(r*r),
            "note":"相关性不是因果关系；p 值对独立性等假设敏感。"}

def welch_test(df: pd.DataFrame, value: str, group: str, a: str, b: str) -> dict:
    if value not in df or group not in df or not pd.api.types.is_numeric_dtype(df[value]) or a==b:
        raise ValueError("需要数值列、分组列及两个不同的分组值。")
    groups = [df.loc[df[group].astype(str)==g,value].replace([np.inf,-np.inf],np.nan).dropna().astype(float) for g in (a,b)]
    if min(map(len,groups))<2 or all(x.nunique()<2 for x in groups):
        raise ValueError("每组至少两个有效样本，且不能同时为常量。")
    aa,bb=groups
    result=stats.ttest_ind(aa,bb,equal_var=False)
    ci=result.confidence_interval(confidence_level=0.95)
    return {"value":value,"group":group,"a":a,"b":b,"n_a":len(aa),"n_b":len(bb),
            "mean_a":float(aa.mean()),"mean_b":float(bb.mean()),"difference":float(aa.mean()-bb.mean()),
            "t_statistic":clean_value(float(result.statistic)),"p_value":clean_value(float(result.pvalue)),
            "df":clean_value(float(result.df)),"ci95_low":clean_value(float(ci.low)),"ci95_high":clean_value(float(ci.high)),
            "note":"Welch 独立样本 t 检验；需检查独立性、抽样偏差与分布，显著性不等于实际影响。"}
