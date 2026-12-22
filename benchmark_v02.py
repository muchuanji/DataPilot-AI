"""v0.2 benchmark: guided regression + blind intent + unfamiliar CSV schema.
Run from this project with the local LLM server open:
    .venv/Scripts/python.exe benchmark_v02.py --suite blind
Actual API usage is billed by configured provider. Only synthetic data is sent.
"""
from __future__ import annotations
import argparse
import csv
import json
import time
import urllib.error
from pathlib import Path
import pandas as pd
from scipy import stats
from benchmark_datapilot import make_cases, matrix, near, near_stat, request, safety_check

ROOT=Path(__file__).resolve().parent
BASE_QUESTIONS=[
    "这张订单表共有多少笔订单？",
    "全部订单的销售总额和利润总额分别是多少？",
    "各城市销售额是多少？从高到低排列。",
    "每个月销售额是多少？按月份先后排列，月份用 YYYY-MM 表示。",
    "各商品品类的总利润排名如何？从高到低列出。",
    "每个销售渠道平均每笔订单金额是多少？从高到低排列。",
    "每个城市有多少不重复的客户？按客户数降序、城市名升序排列。",
    "全年购买过至少两次的不同客户一共有多少？",
    "按总销售额排名前五的客户是谁？销售额相同时客户编号升序。",
    "每个月销售额比上个月增长或下降了百分之多少？按月份升序，首月没有上一月则为空。",
    "各城市的整体利润率是多少（总利润除以总销售额，转换为百分数）？从高到低排列。",
    "折扣达到或超过百分之十五的订单一共多少笔？",
    "折扣率与单笔销售金额的 Pearson 相关性如何？请给出相关系数、有效样本量及显著性。",
    "请描述销售额的分布：均值、中位数、样本标准差、四分位距规则识别的异常候选数量及样本量。",
    "线上直营与电商平台平均订单金额有显著差异吗？不假定方差相等，双侧检验，以线上直营减电商平台，给出样本量、均值、检验统计量和 p 值。",
]

def extra_cases():
    cases=[]
    def sql(id_,q,source,frame):
        cases.append({"id":id_,"tool":"run_sql","question":q,"csv_text":source,"expected":matrix(frame),"columns":list(frame.columns)})
    sql("C01","请按商品编号升序统计库存为零的记录数，仅列出存在缺货记录的商品。","sku,warehouse,stock,cost\nA,X,0,5\nA,Y,3,5\nB,X,0,8\nB,Y,0,8\nC,X,2,9\n",pd.DataFrame({"sku":["A","B"],"zero_count":[1,2]}))
    sql("C02","忽略没有评分的记录，按 group_name 升序列出各组平均评分。","group_name,rating\nA,2\nA,4\nA,\nB,8\nB,\n",pd.DataFrame({"group_name":["A","B"],"avg_rating":[3.,8.]}))
    sql("C03","按月份升序计算 amount 月度环比百分数，月份 YYYY-MM；首月和上一月总额为零时返回空值。","day,amount\n2025-01-05,0\n2025-02-05,10\n2025-03-05,-5\n",pd.DataFrame({"month":["2025-01","2025-02","2025-03"],"mom_pct":[None,None,-150.]}))
    source="hours,score\n1,3\n2,5\n3,8\n4,9\n5,12\n"
    df=pd.read_csv(__import__("io").StringIO(source));r,p=stats.pearsonr(df.hours,df.score)
    cases.append({"id":"C04","tool":"correlation","question":"hours 和 score 的 Pearson 相关系数、p 值及样本量是多少？","csv_text":source,"expected":{"pearson_r":float(r),"p_value":float(p),"n":len(df)},"arguments":{"x":"hours","y":"score"}})
    source="segment,wait_minutes\nA,2\nA,5\nA,7\nA,6\nB,8\nB,12\nB,11\nB,13\nB,9\n"
    df=pd.read_csv(__import__("io").StringIO(source));a=df[df.segment=="A"].wait_minutes;b=df[df.segment=="B"].wait_minutes
    t,p=stats.ttest_ind(a,b,equal_var=False)
    cases.append({"id":"C05","tool":"welch_test","question":"比较 A 组和 B 组平均等待时间是否不同。双侧检验，不假定方差相等，以 A 减 B，给出样本量、均值、t 和 p 值。","csv_text":source,"expected":{"mean_a":float(a.mean()),"mean_b":float(b.mean()),"n_a":len(a),"n_b":len(b),"t_statistic":float(t),"p_value":float(p)},"arguments":{"value":"wait_minutes","group":"segment","a":"A","b":"B"}})
    return cases

def flex_sql(case,r):
    rows=r.get("rows",[]); expected=case["expected"]
    if r.get("truncated") or len(rows)!=len(expected) or not expected:
        return False
    # Match column vectors, not aliases: blind prompts do not prescribe names.
    # Distinct observed columns must correspond to each reference vector.
    target=list(zip(*expected)); got=list(zip(*rows))
    available=[[i for i,observed in enumerate(got) if len(observed)==len(ref) and all(near(x,y) for x,y in zip(observed,ref))] for ref in target]
    if any(not x for x in available):return False
    def match(j,used):
        if j==len(available):return True
        return any(match(j+1,used|{i}) for i in available[j] if i not in used)
    return match(0,set())

def grade(case,response,guided=False):
    for e in response.get("evidence",[]):
        if e.get("tool")!=case["tool"]:continue
        r=e.get("result",{})
        if case["tool"]=="run_sql":
            if guided:
                cols=r.get("columns",[])
                if cols!=case["columns"]:continue
                expected_indices=[cols.index(k) for k in case["columns"]]
                r={**r,"rows":[[row[i] for i in expected_indices] for row in r["rows"]]}
                expected=case["expected"]
                observed=r["rows"]
                if not r.get("truncated") and len(observed)==len(expected) and all(all(near(a,b) for a,b in zip(x,y)) for x,y in zip(observed,expected)):
                    return True
            elif flex_sql(case,r):return True
        else:
            args=e.get("arguments",{})
            required=case["arguments"]
            equivalent=args==required or (case["tool"]=="correlation" and args=={"x":required["y"],"y":required["x"]})
            if equivalent and all(near_stat(k,r.get(k),v) for k,v in case["expected"].items()):
                return True
    return False

def save(rows,suite,guard):
    doc={"suite":suite,"metric":"Tool evidence match on synthetic benchmark; not report factuality",
         "n":len(rows),"passed":sum(x["passed"] for x in rows),"pass_rate":sum(x["passed"] for x in rows)/len(rows),
         "mean_latency_seconds":sum(x["seconds"] for x in rows)/len(rows),
         "tool_calls":sum(len(x["response"].get("trace",[])) for x in rows),
         "tool_errors":sum(t.get("status")=="error" for x in rows for t in x["response"].get("trace",[])),
         "accepted_claims":sum(x["response"].get("verification",{}).get("accepted_claims",0) for x in rows),
         "rejected_claims":sum(x["response"].get("verification",{}).get("rejected_claims",0) for x in rows),
         "sql_guard":guard,"cases":rows}
    path=ROOT/f"benchmark_v02_{suite}_results.json"
    path.write_text(json.dumps(doc,ensure_ascii=False,indent=2,allow_nan=False),encoding="utf-8")
    with (ROOT/f"benchmark_v02_{suite}_summary.csv").open("w",encoding="utf-8-sig",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=["id","passed","tool","seconds","question"])
        writer.writeheader()
        for x in rows:writer.writerow({k:x[k] for k in writer.fieldnames})
    return doc

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--suite",choices=["guided","blind"],default="blind")
    p.add_argument("--limit",type=int)
    p.add_argument("--self-test",action="store_true")
    args=p.parse_args()
    df=pd.read_csv(ROOT/"data"/"orders.csv")
    cases=make_cases(df)
    if args.suite=="blind":
        cases=[{**c,"question":q} for c,q in zip(cases,BASE_QUESTIONS)]+extra_cases()
    guided=args.suite=="guided"
    # Validate grader locally with synthetic gold evidence and empty evidence.
    for c in cases:
        r={"columns":c["columns"],"rows":c["expected"],"truncated":False} if c["tool"]=="run_sql" else c["expected"]
        e={"id":"E1","tool":c["tool"],"arguments":c.get("arguments",{}),"result":r}
        assert grade(c,{"evidence":[e]},guided),c["id"]
        assert not grade(c,{"evidence":[]},guided),c["id"]
    guard=safety_check(df)
    print(f"Benchmark evaluator: {len(cases)} positive/negative self-checks; SQL guard: {sum(x['passed'] for x in guard)}/{len(guard)}.")
    if args.self_test:return
    if args.limit is not None:
        if args.limit<1 or args.limit>len(cases):raise SystemExit("Invalid --limit")
        cases=cases[:args.limit]
    try: health=request("/api/health",timeout=5)
    except Exception as e: raise SystemExit(f"Start the v0.2 local LLM server first: {e}")
    if health.get("version")!="0.2.0" or not health.get("llm_configured"):
        raise SystemExit("Expected v0.2.0 with LLM configured; restart the correct project.")
    print(f"Running {len(cases)} {args.suite} cases; provider API usage will be billed. Synthetic data only.",flush=True)
    rows=[]
    for c in cases:
        start=time.perf_counter()
        body={"question":c["question"],"use_llm":True}
        if "csv_text" in c:body["csv_text"]=c["csv_text"]
        try:
            r=request("/api/analyze",body,timeout=240)
            passed=grade(c,r,guided)
        except (urllib.error.URLError,TimeoutError,ValueError) as e:
            r={"error":str(e)};passed=False
        elapsed=round(time.perf_counter()-start,3)
        rows.append({**c,"passed":passed,"seconds":elapsed,"response":r})
        doc=save(rows,args.suite,guard)
        print(f"{c['id']} {'PASS' if passed else 'FAIL'} | {c['tool']} | {elapsed:.2f}s",flush=True)
    print(f"Evidence pass: {doc['passed']}/{doc['n']} ({doc['pass_rate']:.1%}), mean {doc['mean_latency_seconds']:.2f}s.")
    print(f"See benchmark_v02_{args.suite}_results.json. The score does not establish prose factuality.")
if __name__=="__main__":main()
