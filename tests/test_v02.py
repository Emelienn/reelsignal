"""Regression and actual loopback HTTP integration tests for v0.2."""
from __future__ import annotations

import csv
import http.client
import json
import re
import threading
import unittest
from datetime import datetime, timedelta, timezone
from io import StringIO

from reelsignal.data import load_documents, FIELDS
from reelsignal.analysis import analyze
from reelsignal.longitudinal import parse_checkpoints
from reelsignal.report import history_csv, html_report
from reelsignal.studio_server import StudioServer, build_report, MAX_REQUEST_BYTES
from reelsignal.demo import demo_rows

BASE = datetime(2026, 8, 1, tzinfo=timezone.utc)

def row(post="abc", age=24, platform="instagram", **kwargs):
    return {"platform": platform, "post_id": post, "published_at": BASE.isoformat(),
            "captured_at": (BASE + timedelta(hours=age)).isoformat(), "views": 200, "reach":100, **kwargs}


def load(rows):
    return load_documents([("fixture.json", json.dumps(rows, ensure_ascii=True))])[0]


class LongitudinalTests(unittest.TestCase):
    def test_metadata_enrichment_is_not_time_varying(self):
        snaps=load([row(age=12),row(age=24,series="Test",hook="question")])
        self.assertEqual(snaps[0].dimensions["series"],"Test")
        self.assertEqual(snaps[1].dimensions["hook"],"question")
        self.assertEqual(snaps[0].as_dict()["hook"],"question")
    def test_literal_no_cta_not_unknown(self):
        snaps=load([row(post="a",cta="none"),row(post="b")])
        self.assertEqual(snaps[0].dimensions["cta"],"none")
        d=analyze(snaps,segment_by=("cta",))
        self.assertEqual(d["segments"][0]["labeled_posts"],1)
        self.assertEqual({x["label"] for x in d["segments"][0]["labels"]},{"none",""})
    def test_metadata_conflict_is_invalid(self):
        with self.assertRaisesRegex(ValueError,"label changed"):
            load([row(age=12,hook="first"),row(age=24,hook="second")])
    def test_duplicate_enrichment_keeps_single_observation(self):
        snaps=load([row(age=12),row(age=12,hook="question")])
        self.assertEqual(len(snaps),1)
        self.assertEqual(snaps[0].dimensions["hook"],"question")
    def test_skip_conflicting_labels_does_not_change_enrichment(self):
        snaps, notices=load_documents([("f.json",json.dumps([row(age=12,hook="good"),row(age=24,hook="bad")]))],
                                       skip_invalid=True)
        self.assertEqual(len(snaps),1)
        self.assertEqual(snaps[0].dimensions["hook"],"good")
        self.assertIn("SKIPPED",notices[-1])
    def test_segment_blank_stays_visible(self):
        d=analyze(load([row(post="a",hook="question",follows=4),
                        row(post="b",hook="",follows=2),
                        row(post="c",hook="question",follows=6),
                        row(post="a",platform="youtube",hook="other",follows=99)]),segment_by=("hook",))
        x=next(x for x in d["segments"] if x["platform"]=="instagram")
        self.assertEqual((x["labeled_posts"],x["total_posts"]),(2,3))
        m=next(x for x in x["labels"] if x["label"]=="question")["metrics"]["follows_per_1k_reach"]
        self.assertEqual(m["median"],50)
        self.assertEqual(len(d["segments"]),2)
    def test_fixed_cohort_does_not_mix_changing_posts(self):
        snaps=load([row(post="both",age=8,views=20),row(post="both",age=24,views=100),
                    row(post="early",age=8,views=900),row(post="late",age=24,views=5000)])
        r=analyze(snaps,timeline_hours=(8,24),tolerance_hours=0)
        g=r["timeline"]["groups"][0]
        self.assertEqual(g["complete_posts"],1)
        self.assertEqual([x["observed_posts"] for x in g["checkpoint_rows"]],[2,2])
        self.assertEqual([x["metrics"]["views"]["median"] for x in g["checkpoint_rows"]],[20,100])
    def test_fixed_metric_coverage(self):
        snaps=load([row(post="both",age=8,views=20,follows=2),row(post="both",age=24,views=100,follows=5),
                    row(post="partial",age=8,views=30,follows=50),row(post="partial",age=24,views=150)])
        g=analyze(snaps,timeline_hours=(8,24),tolerance_hours=0)["timeline"]["groups"][0]
        self.assertEqual(g["complete_posts"],2)
        self.assertEqual([x["metrics"]["follows"]["median"] for x in g["checkpoint_rows"]],[2,5])
        self.assertEqual([x["metrics"]["follows"]["n"] for x in g["checkpoint_rows"]],[1,1])
        self.assertEqual([x["metrics"]["views"]["n"] for x in g["checkpoint_rows"]],[2,2])
    def test_reused_observation_never_treated_as_two_checkpoints(self):
        g=analyze(load([row(age=10)]),timeline_hours=(8,12),tolerance_hours=2)["timeline"]["groups"][0]
        self.assertEqual(g["reused_snapshot_posts"],1)
        self.assertEqual(g["complete_posts"],0)
        self.assertEqual(g["checkpoint_rows"][1]["metrics"]["views"]["n"],0)
    def test_sample_floor_applies_at_every_checkpoint(self):
        snaps=load([row(age=8,reach=10),row(age=24,reach=200)])
        g=analyze(snaps,min_reach=100,timeline_hours=(8,24),tolerance_hours=0)["timeline"]["groups"][0]
        self.assertEqual(g["complete_posts"],0)
        self.assertEqual([x["observed_posts"] for x in g["checkpoint_rows"]],[0,1])
    def test_experiment_tracks_are_subsets(self):
        d=analyze(load(demo_rows()),timeline_hours=(8,24,48),tolerance_hours=0)
        groups=[(g["platform"],g["experiment"],g["variant"],g["complete_posts"]) for g in d["timeline"]["groups"]]
        self.assertIn(("instagram","hook-pilot","control",3),groups)
        self.assertIn(("instagram","hook-pilot","new-hook",3),groups)
        self.assertIn(("instagram","","",6),groups)
    def test_history_includes_excluded_and_corrections(self):
        d=analyze(load([row(post="a",age=8,views=500),row(post="a",age=24,views=400),
                        row(post="outside",age=6)]),age_hours=24,tolerance_hours=0)
        self.assertEqual(d["counts"]["excluded"],1)
        hist=list(csv.DictReader(StringIO(history_csv(d))))
        self.assertEqual(len(hist),3)
        corrected=next(r for r in hist if r["views_delta"]=="-100")
        self.assertEqual(corrected["correction_metrics"],"views")
        self.assertEqual(corrected["selected_for_post"],"True")
        self.assertEqual(next(r for r in hist if r["post_id"]=="outside")["selected_for_post"],"False")
    def test_unknown_adjacent_counter_does_not_infer_delta(self):
        d=analyze(load([row(age=8,views=10),row(age=16,views=None),row(age=24,views=30)]))
        hist=d["history"]
        self.assertTrue(all(r["views_delta"] is None for r in hist))
    def test_checkpoints_validation(self):
        for value in ("8", "8,8", "24,8", "8,NaN", "-1,8","2,100001","2,,8"):
            with self.subTest(value=value), self.assertRaises(ValueError): parse_checkpoints(value)
        self.assertEqual(parse_checkpoints("8, 16, 24"), (8.,16.,24.))
    def test_unicode_surrogates_rejected(self):
        with self.assertRaisesRegex(ValueError,"UTF-8"):
            load([row(title="\ud800")])
    def test_decimal_exponent_json_is_not_rejected_as_text(self):
        s=load([row(duration_seconds=1e-6,avg_watch_seconds=2e-6)])[0]
        self.assertEqual(s.metrics["duration_seconds"],1e-6)
    def test_html_escapes_new_metadata(self):
        d=analyze(load([row(hook="<script>alert(1)</script>")]))
        html=html_report(d,[])
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;",html)
        self.assertNotIn("<script>alert(1)</script>",html)


class StudioHttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server=StudioServer(0)
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True)
        cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown(); cls.server.server_close(); cls.thread.join(timeout=3)
    def request(self, method, path, body=None, headers=None):
        con=http.client.HTTPConnection("127.0.0.1",self.server.server_port,timeout=10)
        try:
            con.request(method,path,body=body,headers=headers or {})
            response=con.getresponse()
            return response.status,dict(response.getheaders()),response.read().decode("utf-8")
        finally: con.close()
    def report(self,payload,headers=None):
        h={"Content-Type":"application/json","Origin":self.server.origin,"X-ReelSignal-Token":self.server.token}
        h.update(headers or {})
        status, response_headers, content=self.request("POST","/api/report",json.dumps(payload).encode("utf-8"),h)
        return status,response_headers,json.loads(content)
    def test_home_and_assets(self):
        status,headers,body=self.request("GET","/")
        self.assertEqual(status,200)
        self.assertIn("ReelSignal Studio",body)
        self.assertIn(self.server.token,body)
        self.assertIn("default-src 'none'",headers["Content-Security-Policy"])
        self.assertEqual(headers["Cache-Control"],"no-store")
        self.assertEqual(headers["X-Frame-Options"],"DENY")
        self.assertNotIn("Access-Control-Allow-Origin",headers)
        self.assertEqual(self.request("GET","/studio.js")[0],200)
        self.assertEqual(self.request("GET","/studio.css")[0],200)
        self.assertEqual(self.request("GET","/template.csv")[2].strip(),",".join(FIELDS))
        self.assertEqual(self.request("GET","/../README.md")[0],404)
    def test_actual_demo_request(self):
        status,h,result=self.report({"demo":True,"options":{"timeline_hours":"8,24,48"}})
        self.assertEqual(status,200)
        self.assertEqual(result["counts"],{"snapshots":48,"posts_total":8,"selected":8,"excluded":0})
        self.assertEqual(set(result["outputs"]),{"report.html","report.json","posts.csv","history.csv"})
        self.assertIn("Synthetic demo",result["outputs"]["report.html"])
        self.assertEqual(len(list(csv.DictReader(StringIO(result["outputs"]["history.csv"])))),48)
        self.assertEqual(h["Cache-Control"],"no-store")
    def test_real_uploaded_fixture_and_options(self):
        raw=json.dumps([row(age=8,views=50),row(age=24,views=300,hook="label")])
        status,_,result=self.report({"files":[{"name":"fixture.json","content":raw}],
                                     "options":{"age_hours":24,"timeline_hours":"8,24","tolerance_hours":0}})
        self.assertEqual(status,200)
        report=json.loads(result["outputs"]["report.json"])
        self.assertFalse(result["demo"])
        self.assertEqual(report["posts"][0]["views"],300)
        self.assertEqual(report["history"][1]["views_delta"],250)
        self.assertEqual(report["segments"][0]["dimension"],"hook")
    def test_no_disk_paths(self):
        status,_,result=self.report({"files":[{"name":"../../some.json","content":"[]"}]})
        self.assertEqual(status,400)
        self.assertIn("filename",result["error"])
    def test_dns_rebinding_host_denied(self):
        self.assertEqual(self.request("GET","/",headers={"Host":"evil.example"})[0],403)
        self.assertEqual(self.report({"demo":True},{"Host":"evil.example"})[0],403)
    def test_origin_and_token_denied(self):
        self.assertEqual(self.report({"demo":True},{"Origin":"https://evil.example"})[0],403)
        self.assertEqual(self.report({"demo":True},{"X-ReelSignal-Token":"wrong"})[0],403)
        self.assertEqual(self.request("OPTIONS","/api/report",headers={"Origin":"https://evil.example"})[0],403)
    def test_invalid_options_and_content_type(self):
        self.assertEqual(self.report({"demo":True,"options":{"age_hours":True}})[0],400)
        self.assertEqual(self.report({"demo":True,"options":{"unknown":1}})[0],400)
        self.assertEqual(self.report({"demo":True,"options":{"timeline_hours":"8,8"}})[0],400)
        self.assertEqual(self.report({"demo":True},{"Content-Type":"text/plain"})[0],415)
    def test_body_limit_early_reject(self):
        # The server must reject excessive Content-Length before reading a body.
        headers={"Content-Type":"application/json","Origin":self.server.origin,"X-ReelSignal-Token":self.server.token,
                 "Content-Length":str(MAX_REQUEST_BYTES+1)}
        status,_,_ = self.request("POST","/api/report",b"",headers)
        self.assertEqual(status,413)
    def test_data_errors_are_visible(self):
        raw=json.dumps([row(views=-1)])
        status,_,result=self.report({"files":[{"name":"bad.json","content":raw}]})
        self.assertEqual(status,400)
        self.assertIn("bad.json",result["error"])
        self.assertIn("nonnegative",result["error"])
    def test_mapping_and_locale(self):
        raw="Network;Video;Pub;Snap;Watch\ninstagram;a;2026-08-01T10:00:00+03:00;2026-08-02T10:00:00+03:00;12,5\n"
        status,_,result=self.report({"files":[{"name":"mapped.csv","content":raw}],
            "mapping":{"platform":"Network","post_id":"Video","published_at":"Pub","captured_at":"Snap","avg_watch_seconds":"Watch"},
            "options":{"decimal_comma":True,"delimiter":"semicolon"}})
        self.assertEqual(status,200)
        self.assertEqual(json.loads(result["outputs"]["report.json"])["posts"][0]["avg_watch_seconds"],12.5)
