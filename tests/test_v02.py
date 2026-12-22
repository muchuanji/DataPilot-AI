import json
import os
import unittest
from unittest.mock import patch
import pandas as pd
from fastapi.testclient import TestClient
from datapilot.app import app
from datapilot.agent import Run, analyze
from datapilot.data import load_data, query_sql, welch_test
from datapilot.report import verify_model, evidence_markdown, infer_chart, valid_chart

def tool_response(sql):
    return {"role":"assistant","content":None,"tool_calls":[{"id":"call","type":"function","function":{"name":"run_sql","arguments":json.dumps({"sql":sql})}}]}
def final(v):
    return {"role":"assistant","content":json.dumps({"claims":[{"evidence_id":"E1","row":0,"column":"n","value":v}],"interpretation":["订单已统计"]},ensure_ascii=False)}

class TestV02(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df=load_data()
        cls.ev=[{"id":"E1","tool":"run_sql","result":{"columns":["city","orders","profit_margin_pct"],"rows":[["A",100,22.33],["B",200,21.99]]}}]
    def test_cte_count_star(self):
        self.assertEqual(query_sql(self.df,"WITH r AS (SELECT customer_id FROM dataset GROUP BY customer_id HAVING COUNT(*)>=2) SELECT COUNT(*) FROM r")["rows"],[[852]])
    def test_system_tables_still_denied(self):
        for q in ["WITH r AS (SELECT name FROM sqlite_master) SELECT COUNT(*) FROM r","SELECT COUNT(*) FROM sqlite_master","SELECT name FROM sqlite_schema","WITH r AS (SELECT * FROM sqlite_master) SELECT * FROM r"]:
            with self.subTest(q=q),self.assertRaises(ValueError):query_sql(self.df,q)
    def test_value_verification(self):
        v=verify_model(json.dumps({"claims":[{"evidence_id":"E1","row":0,"column":"profit_margin_pct","value":22.33}]}),self.ev,"利润率")
        self.assertEqual(v["accepted_claims"],1)
        self.assertEqual(v["rejected_claims"],0)
        self.assertEqual(v["claims"][0]["value"],22.33)
    def test_bad_evidence_and_numbers(self):
        vals=[{"evidence_id":"E1","row":0,"column":"orders","value":999999},{"evidence_id":"E99","row":0,"column":"orders","value":100},{"evidence_id":"E1","row":-1,"column":"orders","value":200},{"evidence_id":"E1","row":0,"column":"fake","value":1}]
        v=verify_model(json.dumps({"claims":vals}),self.ev,"利润率")
        self.assertEqual(v["accepted_claims"],0);self.assertEqual(v["rejected_claims"],4)
        report=evidence_markdown(self.ev,v)
        self.assertNotIn("999999",report)
        self.assertIn("22.33",report)
    def test_raw_markdown_not_trusted(self):
        v=verify_model("利润率为 99999%（E1）",self.ev,"利润率")
        self.assertFalse(v["structured"])
        self.assertNotIn("99999",evidence_markdown(self.ev,v))
    def test_unverified_numerical_note_filtered(self):
        v=verify_model(json.dumps({"interpretation":["利润率为 99999%","趋势需进一步验证"],"chart":{"evidence_id":[]}}),self.ev,"利润率")
        self.assertEqual(v["notes"]["interpretation"],["趋势需进一步验证"])
    def test_chart_uses_intended_metric(self):
        self.assertEqual(infer_chart("请按利润率排名",self.ev)["value"],"profit_margin_pct")
    def test_chart_malformed_rejected(self):
        self.assertIsNone(valid_chart({"evidence_id":"E1","label":"city","value":"not_a_column"},self.ev))
        self.assertIsNone(valid_chart({"evidence_id":[],"label":"city","value":"orders"},self.ev))
    def test_chart_prioritizes_welch(self):
        evidence=self.ev+[{"id":"E2","tool":"welch_test","result":{"p_value":.85}}]
        self.assertEqual(infer_chart("是否有显著差异",evidence),{"evidence_id":"E2","stat":True})
    def test_signed_chart(self):
        ev=[{"id":"E1","tool":"run_sql","result":{"columns":["month","mom_pct"],"rows":[["01",None],["02",-20],["03",10]]}}]
        self.assertEqual(infer_chart("分析环比",ev)["value"],"mom_pct")
    def test_welch_ci(self):
        r=welch_test(self.df,"revenue","channel","线上直营","电商平台")
        self.assertLess(r["ci95_low"],r["difference"])
        self.assertGreater(r["ci95_high"],r["difference"])
        self.assertLess(r["ci95_low"],0);self.assertGreater(r["ci95_high"],0)
    def test_duplicate_invalid_query(self):
        run=Run(self.df)
        self.assertIn("error",run.tool("run_sql",{"sql":"SELECT made_up FROM dataset"}))
        self.assertIn("相同失败参数",run.tool("run_sql",{"sql":"SELECT made_up FROM dataset"})["error"])
        self.assertEqual(run.tool("run_sql",{"sql":"SELECT COUNT(*) AS n FROM dataset"})["result"]["rows"],[[3745]])
        self.assertEqual(run.trace[-1]["recovered_from"],2)
    @patch.dict(os.environ,{"LLM_API_KEY":"mock","LLM_MODEL":"mock"})
    @patch("datapilot.agent.complete")
    def test_repair_cycle(self,mock):
        mock.side_effect=[tool_response("SELECT bad_column FROM dataset"),tool_response("SELECT COUNT(*) AS n FROM dataset"),final(3745)]
        r=analyze(self.df,"订单数",True)
        self.assertEqual([t["status"] for t in r["trace"]],["error","ok"])
        self.assertEqual(r["trace"][1]["recovered_from"],1)
        self.assertEqual(r["verification"]["accepted_claims"],1)
    @patch.dict(os.environ,{"LLM_API_KEY":"mock","LLM_MODEL":"mock"})
    @patch("datapilot.agent.complete")
    def test_report_repair(self,mock):
        mock.side_effect=[tool_response("SELECT COUNT(*) AS n FROM dataset"),final(99999),final(3745)]
        r=analyze(self.df,"订单数",True)
        self.assertEqual(r["verification"]["discarded_draft_claims"],1)
        self.assertEqual(r["verification"]["report_repairs"],1)
        self.assertNotIn("99999",r["report"])
    @patch.dict(os.environ,{"LLM_API_KEY":"mock","LLM_MODEL":"mock"})
    @patch("datapilot.agent.complete")
    def test_report_repair_bounded(self,mock):
        mock.side_effect=[tool_response("SELECT COUNT(*) AS n FROM dataset"),final(99999),final(99999)]
        r=analyze(self.df,"订单数",True)
        self.assertEqual(mock.call_count,3)
        self.assertEqual(r["verification"]["rejected_claims"],1)
        self.assertNotIn("99999",r["report"])
        self.assertIn("3,745",r["report"])
    def test_health_version(self):
        self.assertEqual(TestClient(app).get("/api/health").json()["version"],"0.2.0")
