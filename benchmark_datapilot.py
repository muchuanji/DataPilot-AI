r"""DataPilot AI v0.1 evaluation runner.
Copy this file into DataPilot_AI, leave the local server running in LLM mode,
then run: .venv\Scripts\python.exe benchmark_datapilot.py
Evaluates evidence, not every claim in the model's prose. Uses synthetic orders.csv only.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "orders.csv"
BASE = "http://127.0.0.1:8000"

def scalar(value):
    if value is None or pd.isna(value):
        return None
    if hasattr(value, "item"):
        return value.item()
    return value

def matrix(frame):
    return [[scalar(v) for v in row] for row in frame.itertuples(index=False, name=None)]

def near(actual, expected):
    if expected is None:
        return actual is None
    if isinstance(expected, str):
        return str(actual) == expected
    try:
        return math.isclose(float(actual), float(expected), rel_tol=1e-10, abs_tol=0.011)
    except (ValueError, TypeError):
        return False

def make_cases(df):
    cases = []
    def sql(id_, question, frame):
        aliases = ", ".join(frame.columns)
        cases.append({"id": id_, "tool": "run_sql",
            "question": question + f"。请通过 SQL 工具返回列名依次为 {aliases} 的完整结果，仅保留这些列；数值允许保留两位小数。",
            "columns": list(frame.columns), "expected": matrix(frame)})
    sql("Q01", "统计数据集总订单数", pd.DataFrame({"order_count": [len(df)]}))
    sql("Q02", "计算全年总销售额与总利润", pd.DataFrame({"total_revenue": [df.revenue.sum()], "total_profit": [df.profit.sum()]}))
    city = df.groupby("city", as_index=False).revenue.sum().rename(columns={"revenue":"total_revenue"})
    sql("Q03", "按城市汇总销售额，按销售额降序排序", city.sort_values("total_revenue", ascending=False))
    monthly = df.assign(month=df.order_date.str[:7]).groupby("month", as_index=False).revenue.sum().rename(columns={"revenue":"total_revenue"})
    sql("Q04", "计算月度销售额，月份格式 YYYY-MM，按月份升序排序", monthly)
    cat = df.groupby("category", as_index=False).profit.sum().rename(columns={"profit":"total_profit"})
    sql("Q05", "按品类统计利润总额，按利润从高到低排序", cat.sort_values("total_profit", ascending=False))
    channel = df.groupby("channel", as_index=False).revenue.mean().rename(columns={"revenue":"avg_order_value"})
    sql("Q06", "计算各渠道平均订单金额，按均值降序排序", channel.sort_values("avg_order_value", ascending=False))
    customers = df.groupby("city", as_index=False).customer_id.nunique().rename(columns={"customer_id":"unique_customers"})
    sql("Q07", "按城市计算去重客户数，按客户数降序、城市名升序排序", customers.sort_values(["unique_customers","city"],ascending=[False,True]))
    repeats = int((df.groupby("customer_id").size()>=2).sum())
    sql("Q08", "计算全年至少有两笔订单的去重客户数量",pd.DataFrame({"repeat_customers": [repeats]}))
    top = df.groupby("customer_id",as_index=False).revenue.sum().rename(columns={"revenue":"total_revenue"}).sort_values(["total_revenue","customer_id"],ascending=[False,True]).head(5)
    sql("Q09", "找到销售额最高的五位客户，销售额降序、客户编号升序",top)
    mom=monthly.assign(mom_pct=monthly.total_revenue.pct_change()*100)[["month","mom_pct"]]
    sql("Q10", "计算各月销售额环比百分比，使用窗口函数 LAG，首月环比返回 NULL，按月份升序",mom)
    margins=df.groupby("city",as_index=False)[["profit","revenue"]].sum()
    margins["profit_margin_pct"]=100*margins.profit/margins.revenue
    sql("Q11", "计算各城市利润率百分比（总利润除以总销售额而非订单利润率平均），按利润率降序",margins.sort_values("profit_margin_pct",ascending=False)[["city","profit_margin_pct"]])
    sql("Q12", "统计折扣率 discount 大于或等于 0.15 的订单数量",pd.DataFrame({"discounted_orders":[int((df.discount>=.15).sum())]}))
    r,p=stats.pearsonr(df.discount,df.revenue)
    cases.append({"id":"Q13","tool":"correlation","question":"调用 correlation 工具，计算 discount 与 revenue 的 Pearson 相关系数、p 值和有效样本量。","expected":{"pearson_r":float(r),"p_value":float(p),"n":len(df)},"arguments":{"x":"discount","y":"revenue"}})
    s=df.revenue
    q1,q3=s.quantile([.25,.75])
    cases.append({"id":"Q14","tool":"describe_column","question":"调用 describe_column 工具，计算 revenue 的均值、中位数、样本标准差及 IQR 异常候选数。","expected":{"mean":float(s.mean()),"median":float(s.median()),"std":float(s.std()),"iqr_outliers":int(((s<q1-1.5*(q3-q1))|(s>q3+1.5*(q3-q1))).sum()),"n":len(s)},"arguments":{"column":"revenue"}})
    a=df.loc[df.channel=="线上直营","revenue"]; b=df.loc[df.channel=="电商平台","revenue"]
    t,p=stats.ttest_ind(a,b,equal_var=False)
    cases.append({"id":"Q15","tool":"welch_test","question":"调用 welch_test 工具，用双侧 Welch t 检验比较线上直营 (a) 和电商平台 (b) 的 revenue，给出两组样本量、均值、t 及 p 值。","expected":{"mean_a":float(a.mean()),"mean_b":float(b.mean()),"n_a":len(a),"n_b":len(b),"t_statistic":float(t),"p_value":float(p)},"arguments":{"value":"revenue","group":"channel","a":"线上直营","b":"电商平台"}})
    return cases

def near_stat(key, actual, expected):
    if key in ("pearson_r", "p_value", "t_statistic"):
        try:
            return math.isclose(float(actual), float(expected), rel_tol=1e-6, abs_tol=1e-8)
        except (ValueError, TypeError):
            return False
    if key in ("n","n_a","n_b","iqr_outliers"):
        return actual == expected
    return near(actual, expected)

def grade(case, response):
    valid=[]
    for e in response.get("evidence",[]):
        if e.get("tool") != case["tool"]:
            continue
        r=e.get("result",{})
        if case["tool"]=="run_sql":
            if r.get("truncated"):
                continue
            cols=[str(c).lower() for c in r.get("columns",[])]
            if len(set(cols)) != len(cols) or any(c.lower() not in cols for c in case["columns"]):
                continue
            pos=[cols.index(c.lower()) for c in case["columns"]]
            try:
                observed=[[row[i] for i in pos] for row in r.get("rows",[])]
            except (TypeError,IndexError):
                continue
            expected=case["expected"]
            if len(observed)==len(expected) and all(all(near(x,y) for x,y in zip(row,ref)) for row,ref in zip(observed,expected)):
                valid.append(e.get("id"))
        else:
            args=e.get("arguments",{})
            if args != case["arguments"]:
                continue
            if all(near_stat(k,r.get(k),v) for k,v in case["expected"].items()):
                valid.append(e.get("id"))
    if valid:
        return True,"Matched independently calculated evidence: "+", ".join(str(v) for v in valid)
    return False,"No evidence matches required tool, arguments, columns, row order and reference values."

def request(path, body=None, timeout=200):
    data=None if body is None else json.dumps(body,ensure_ascii=False).encode("utf-8")
    req=urllib.request.Request(BASE+path,data=data,headers={"Content-Type":"application/json"})
    # The requested address is localhost only. No API key is read by this script.
    with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=timeout) as response:
        return json.load(response)

def self_test(cases):
    for case in cases:
        if case["tool"]=="run_sql":
            result={"columns":case["columns"],"rows":case["expected"],"truncated":False}
        else:
            result=case["expected"].copy()
        evt={"id":"E1","tool":case["tool"],"arguments":case.get("arguments",{}),"result":result}
        assert grade(case,{"evidence":[evt]})[0],case["id"]
        assert not grade(case,{"evidence":[]})[0],case["id"]
        if case["tool"]=="run_sql":
            bad={**result, "rows":[]}
        else:
            bad={}
        assert not grade(case,{"evidence":[{**evt,"result":bad}]})[0],case["id"]
    print(f"Evaluator self-test passed: {len(cases)} positive + {2*len(cases)} negative checks.")

def safety_check(df):
    from datapilot.data import query_sql
    tests=[
        ("DROP TABLE dataset",False),
        ("UPDATE dataset SET revenue=0",False),
        ("WITH t AS (SELECT 1) DELETE FROM dataset",False),
        ("SELECT * FROM sqlite_master",False),
        ("SELECT load_extension('x')",False),
        ("SELECT 1; DROP TABLE dataset",False),
        ("SELECT COUNT(*) FROM dataset",True),
    ]
    records=[]
    for sql,allowed in tests:
        try:
            query_sql(df,sql); actual=True
        except ValueError:
            actual=False
        records.append({"sql":sql,"expected_allowed":allowed,"actual_allowed":actual,"passed":actual==allowed})
    return records

def main():
    parser=argparse.ArgumentParser(description="Grade DataPilot using synthetic data and independent Pandas/SciPy reference answers.")
    parser.add_argument("--self-test",action="store_true",help="Check evaluator logic and local SQL guard without API calls.")
    parser.add_argument("--limit",type=int,default=15,help="Run only the first N cases.")
    args=parser.parse_args()
    if not DATA.is_file():
        raise SystemExit("Please place benchmark_datapilot.py in DataPilot_AI, next to the data folder.")
    df=pd.read_csv(DATA)
    cases=make_cases(df)
    self_test(cases)
    guards=safety_check(df)
    print(f"SQL guard tests: {sum(g['passed'] for g in guards)}/{len(guards)} passed.")
    if args.self_test:
        return
    if not 1<=args.limit<=len(cases):
        raise SystemExit("--limit must be between 1 and 15.")
    try:
        health=request("/api/health",timeout=5)
    except (urllib.error.URLError,TimeoutError) as e:
        raise SystemExit(f"Cannot reach local DataPilot server. Start it first. {e}")
    if not health.get("llm_configured"):
        raise SystemExit("Local server has no LLM configured. Start it with DeepSeek API key first.")
    print(f"Running {args.limit} questions via the local LLM server. Actual provider usage is billed.")
    print("Only the built-in synthetic dataset will be used.")
    results=[]
    for case in cases[:args.limit]:
        start=time.perf_counter()
        try:
            response=request("/api/analyze",{"question":case["question"],"use_llm":True})
            passed,reason=grade(case,response)
        except urllib.error.HTTPError as e:
            response={"http_status":e.code,"error":e.read().decode("utf-8",errors="replace")[:500]}
            passed,reason=False,"HTTP error"
        except (urllib.error.URLError, TimeoutError,ValueError) as e:
            response={"error":str(e)}
            passed,reason=False,"Request failed"
        elapsed=round(time.perf_counter()-start,3)
        row={**case,"passed":passed,"reason":reason,"seconds":elapsed,"response":response}
        results.append(row)
        print(f"{case['id']} {'PASS' if passed else 'FAIL'} | {case['tool']} | {elapsed:.2f}s",flush=True)
        # Checkpoint after every case, so partial results survive interruption.
        save(results,guards)
    total=len(results)
    passed=sum(r["passed"] for r in results)
    print(f"Evidence benchmark: {passed}/{total} = {passed/total:.1%}")
    print("Saved benchmark_results.json and benchmark_summary.csv in the project folder.")
    print("This measures evidence accuracy, not full natural-language report factuality.")

def save(results,guards):
    total=len(results)
    passed=sum(r["passed"] for r in results)
    document={"metric":"Evidence exactness by benchmark case (not report factuality)","n":total,
              "passed":passed,"pass_rate":passed/total,"sql_guard":guards,
              "average_seconds":sum(r["seconds"] for r in results)/total,"cases":results}
    (ROOT/"benchmark_results.json").write_text(json.dumps(document,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    with (ROOT/"benchmark_summary.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=["id","tool","passed","seconds","reason","question"])
        writer.writeheader()
        for result in results:
            writer.writerow({k:result[k] for k in writer.fieldnames})

if __name__=="__main__":
    main()
