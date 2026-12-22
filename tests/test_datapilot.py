import os
import json
import unittest
from unittest.mock import patch
import pandas as pd
from fastapi.testclient import TestClient
from datapilot.app import app
from datapilot.data import load_data, profile, query_sql, numeric_stats, correlation, welch_test
from datapilot.agent import analyze

class TestData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df=load_data()

    def test_sample(self):
        p=profile(self.df)
        self.assertEqual(p["rows"],3745)
        self.assertEqual(p["duplicates"],0)

    def test_normalize(self):
        x=load_data("First Name,first_name,3rd\nAlice,Bob,5\n")
        self.assertEqual(list(x.columns),["first_name","first_name_2","col_3rd"])

    def test_empty_csv(self):
        with self.assertRaises(ValueError):
            load_data("a,b\n")

    def test_sql_count(self):
        self.assertEqual(query_sql(self.df,"SELECT COUNT(*) AS n FROM dataset")["rows"],[[3745]])

    def test_sql_cte(self):
        self.assertEqual(query_sql(self.df,"WITH t AS (SELECT revenue FROM dataset) SELECT COUNT(*) FROM t")["rows"],[[3745]])

    def test_bounded_rows(self):
        r=query_sql(self.df,"SELECT * FROM dataset")
        self.assertEqual(len(r["rows"]),100)
        self.assertTrue(r["truncated"])

    def test_sql_write_denied(self):
        for sql in ["DROP TABLE dataset","UPDATE dataset SET revenue=0","WITH t AS (SELECT 1) DELETE FROM dataset","SELECT 1; DROP TABLE dataset"]:
            with self.subTest(sql=sql),self.assertRaises(ValueError):
                query_sql(self.df,sql)

    def test_sql_sensitive_denied(self):
        for sql in ["SELECT * FROM sqlite_master","SELECT load_extension('x')","WITH RECURSIVE t(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM t) SELECT * FROM t"]:
            with self.subTest(sql=sql),self.assertRaises(ValueError):
                query_sql(self.df,sql)

    def test_statistic_facts(self):
        x=pd.DataFrame({"a":[1,2,3,4],"b":[2,4,6,8]})
        self.assertAlmostEqual(numeric_stats(x,"a")["mean"],2.5)
        self.assertAlmostEqual(correlation(x,"a","b")["pearson_r"],1)

    def test_welch(self):
        d=pd.DataFrame({"group":["a"]*3+["b"]*3,"value":[1,2,3,3,4,5]})
        r=welch_test(d,"value","group","a","b")
        self.assertAlmostEqual(r["difference"],-2)
        self.assertTrue(0<r["p_value"]<1)

class TestAgent(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df=load_data()

    def test_monthly_revenue_matches_pandas(self):
        r=analyze(self.df,"分析月度销售额趋势")
        actual=r["evidence"][0]["result"]["rows"]
        ref=self.df.groupby(self.df.order_date.str[:7]).revenue.sum().round(2)
        self.assertEqual(len(actual),12)
        for month,revenue,_ in actual:
            self.assertAlmostEqual(revenue,ref[month],places=2)

    def test_decline_calculation(self):
        r=analyze(self.df,"2026 年 11 月销售额下降，分析品类")
        self.assertEqual(len(r["evidence"]),2)
        m=self.df.groupby(self.df.order_date.str[:7]).revenue.sum()
        expected=round((m["2026-11"]/m["2026-10"]-1)*100,2)
        nov=next(x for x in r["evidence"][0]["result"]["rows"] if x[0]=="2026-11")
        self.assertAlmostEqual(nov[3],expected,places=2)
        category_changes=r["evidence"][1]["result"]["rows"]
        self.assertAlmostEqual(sum(x[3] for x in category_changes),m["2026-11"]-m["2026-10"],places=2)

    def test_category(self):
        result=analyze(self.df,"各品类收入与利润对比")
        self.assertEqual(len(result["evidence"][0]["result"]["rows"]),4)

    def test_correlation(self):
        result=analyze(self.df,"折扣与销售额的相关性")
        actual=result["evidence"][0]["result"]["pearson_r"]
        self.assertAlmostEqual(actual,self.df.discount.corr(self.df.revenue))

    def test_unsupported_no_fabrication(self):
        result=analyze(self.df,"预测明年全球市场规模")
        self.assertEqual(result["evidence"],[])
        self.assertIn("未被识别",result["report"])

    @patch.dict(os.environ,{"LLM_API_KEY":"test_key","LLM_MODEL":"test-model"})
    @patch("datapilot.agent.complete")
    def test_llm_tool_loop_mock(self,mock):
        mock.side_effect=[
            {"role":"assistant","content":None,"tool_calls":[{"id":"call1","type":"function","function":{"name":"run_sql","arguments":'{"sql":"SELECT COUNT(*) AS n FROM dataset"}'}}]},
            {"role":"assistant","content":json.dumps({"claims":[{"evidence_id":"E1","row":0,"column":"n","value":3745}]})}
        ]
        result=analyze(self.df,"多少行?",True)
        self.assertEqual(result["mode"],"llm")
        self.assertEqual(result["evidence"][0]["result"]["rows"],[[3745]])
        self.assertEqual(mock.call_count,2)
        self.assertEqual(result["verification"]["accepted_claims"],1)

    @patch.dict(os.environ,{"LLM_API_KEY":"","LLM_MODEL":""})
    def test_unconfigured_model(self):
        with self.assertRaises(ValueError):
            analyze(self.df,"多少行?",True)

class TestAPI(unittest.TestCase):
    def setUp(self):
        self.client=TestClient(app)

    def test_index(self):
        r=self.client.get("/")
        self.assertEqual(r.status_code,200)
        self.assertIn("DataPilot",r.text)

    def test_api_csv(self):
        r=self.client.post("/api/profile",json={"csv_text":"metric,value\na,10\nb,20\n"})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["rows"],2)

    def test_api_invalid(self):
        self.assertEqual(self.client.post("/api/profile",json={"csv_text":""}).status_code,400)

    def test_api_analysis(self):
        r=self.client.post("/api/analyze",json={"question":"分析月度销售额趋势"})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json()["mode"],"offline")

if __name__=="__main__":
    unittest.main()
