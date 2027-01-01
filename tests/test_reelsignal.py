import csv
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from html.parser import HTMLParser

from reelsignal.data import load, number, Snapshot, FIELDS
from reelsignal.analysis import analyze, growth, derived
from reelsignal.report import html_report, report_csv, safe_csv_text
from reelsignal.demo import demo_rows

BASE = datetime(2026, 8, 1, tzinfo=timezone.utc)

def row(post="abc", age=24, platform="instagram", **kwargs):
    return {"platform": platform, "post_id": post, "published_at": BASE.isoformat(),
            "captured_at": (BASE+timedelta(hours=age)).isoformat(),
            "views": 200, "reach": 100, **kwargs}


class InputTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name)
    def tearDown(self):
        self.temp.cleanup()
    def jsonp(self, rows, name="input.json"):
        p=self.path/name
        p.write_text(json.dumps(rows,ensure_ascii=False),encoding="utf-8")
        return p
    def test_json_round_trip(self):
        snaps, notices = load([self.jsonp({"schema_version":1,"snapshots":[row(follows=2)]})])
        self.assertEqual(snaps[0].metrics["follows"],2)
        self.assertEqual(snaps[0].age,24)
        self.assertNotIn("+00",snaps[0].as_dict()["captured_at"])
        self.assertEqual(notices,[])
    def test_exact_dup_multiple_files(self):
        p,q=self.jsonp([row()]),self.jsonp([row()],"second.json")
        snaps,notes=load([p,q])
        self.assertEqual(len(snaps),1)
        self.assertIn("duplicate",notes[0])
    def test_conflicting_dup(self):
        with self.assertRaisesRegex(ValueError,"conflicting duplicate"):
            load([self.jsonp([row(),row(views=201)])])
    def test_changes_in_identity(self):
        with self.assertRaisesRegex(ValueError,"assignment changed"):
            load([self.jsonp([row(experiment="one",variant="control"),row(age=48,experiment="one",variant="test")])])
    def test_timezone_required(self):
        with self.assertRaisesRegex(ValueError,"UTC offset"):
            load([self.jsonp([row(captured_at="2026-08-02T00:00:00")])])
    def test_before_publish(self):
        with self.assertRaisesRegex(ValueError,"precede"):
            load([self.jsonp([row(age=-1)])])
    def test_missing_and_zero(self):
        s,_=load([self.jsonp([row(views=0, reach=0, follows=0)])])
        self.assertEqual(s[0].metrics["follows"],0)
        self.assertIsNone(s[0].metrics["shares"])
        self.assertIsNone(derived(s[0])["follows_per_1k_views"])
    def test_skip_invalid_not_hidden(self):
        s,n=load([self.jsonp([row(),row(post="bad",views=-1)])],skip_invalid=True)
        self.assertEqual(len(s),1)
        self.assertIn("SKIPPED",n[0])
    def test_bad_number(self):
        for v in ("1 2","1.2.3","1,234","Infinity","-1",True,1.5):
            with self.subTest(v=v), self.assertRaises(ValueError):
                number(v,"views")
    def test_decimal_comma(self):
        self.assertAlmostEqual(number("3 210,25","avg_watch_seconds",True),3210.25)
        self.assertEqual(number("1\u202f234","views"),1234)
        self.assertEqual(number("65,2%","skip_percent",True),65.2)
    def test_pct_range(self):
        for field in ("skip_percent","completion_percent"):
            with self.assertRaises(ValueError): number("105%",field)
        self.assertEqual(number(0,"skip_percent"),0)
    def test_russian_csv_and_bom(self):
        p=self.path/"ru.csv"
        p.write_text("платформа;ид публикации;дата публикации;дата замера;просмотры;среднее время просмотра (с)\ninstagram;x;2026-08-01T10:00:00+03:00;2026-08-02T10:00:00+03:00;1 234;12,5\n",encoding="utf-8-sig")
        s,_=load([p],decimal_comma=True)
        self.assertEqual(s[0].metrics["views"],1234)
        self.assertEqual(s[0].metrics["avg_watch_seconds"],12.5)
    def test_custom_map_and_ambiguous(self):
        p=self.jsonp([row(**{"video views":500,"Custom metric":1})])
        with self.assertRaisesRegex(ValueError,"ambiguous"): load([p])
        s,_=load([p],mapping={"views":"Custom metric"})
        self.assertEqual(s[0].metrics["views"],1)
    def test_platform_key_distinct(self):
        s,_=load([self.jsonp([row(),row(platform="youtube")])])
        self.assertEqual(len({x.key for x in s}),2)
    def test_reject_duplicate_json(self):
        p=self.path/"dup.json"
        p.write_text('[{"platform":"instagram","platform":"youtube"}]')
        with self.assertRaisesRegex(ValueError,"duplicate JSON field"): load([p])
    def test_experiment_paired_fields(self):
        with self.assertRaisesRegex(ValueError,"both be set"):
            load([self.jsonp([row(experiment="one")])])


class AnalysisTests(unittest.TestCase):
    def parse(self, rows):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"rows.json"
            p.write_text(json.dumps(rows))
            return load([p])[0]
    def test_derived_ratios_distinguish_reach(self):
        s=self.parse([row(follows=4, shares=5, avg_watch_seconds=15,duration_seconds=10)])[0]
        d=derived(s)
        self.assertEqual(d["follows_per_1k_reach"],40)
        self.assertEqual(d["follows_per_1k_views"],20)
        self.assertEqual(d["mean_watch_percent"],150)
        self.assertIsNone(d["completion_percent"])
        self.assertIsNone(d["interactions_per_1k_views"])
    def test_latest_never_sum(self):
        data=analyze(self.parse([row(age=10,views=200),row(age=20,views=300)]))
        self.assertEqual(data["posts"][0]["views"],300)
        self.assertEqual(data["counts"]["snapshots"],2)
        self.assertEqual(data["counts"]["selected"],1)
    def test_age_selection_nearest_tie_earlier(self):
        data=analyze(self.parse([row(age=20,views=200),row(age=28,views=300),row(post="b",age=15)]),
                     age_hours=24,tolerance_hours=4)
        self.assertEqual(data["posts"][0]["age_hours"],20)
        self.assertEqual(data["posts"][0]["views"],200)
        self.assertEqual(data["counts"]["excluded"],1)
    def test_latest_growth_distinguished_from_selected(self):
        sn=self.parse([row(age=12,views=100),row(age=24,views=200),row(age=36,views=320),row(age=48,views=370)])
        d=analyze(sn,age_hours=24,tolerance_hours=0,window_hours=30,forecast_hours=12)["posts"][0]
        self.assertEqual(d["views"],200)
        self.assertEqual(d["growth_views"]["current"],370)
        self.assertAlmostEqual(d["growth_views"]["base"],455)
        self.assertEqual(d["growth_views"]["low"],420)
        self.assertEqual(d["growth_views"]["high"],490)
    def test_one_interval_not_forecast(self):
        d=growth(self.parse([row(age=12,views=100),row(age=24,views=400)]),"views",24,24)
        self.assertEqual(d["rate"],25)
        self.assertIsNone(d["base"])
    def test_counter_correction_no_projection(self):
        d=analyze(self.parse([row(age=1,views=100),row(age=2,views=200),row(age=3,views=120)]))
        self.assertEqual(d["posts"][0]["growth_views"]["rate"],10)
        self.assertIsNone(d["posts"][0]["growth_views"]["base"])
        self.assertTrue(d["quality"])
    def test_missing_latest_no_invented_rate(self):
        sn=self.parse([row(age=1,views=100),row(age=2,views=200),row(age=3,views=None)])
        self.assertIsNone(growth(sn,"views",24,24)["rate"])
    def test_min_sample_floor(self):
        d=analyze(self.parse([row(reach=None),row(post="b",reach=99),row(post="c",reach=100)]),min_reach=100)
        self.assertEqual([r["post_id"] for r in d["posts"]],["c"])
    def test_platforms_separate(self):
        d=analyze(self.parse([row(views=200),row(platform="youtube",views=9999)]))
        self.assertEqual(d["cohorts"]["youtube"]["metric_stats"]["views"]["median"],9999)
        self.assertEqual(d["cohorts"]["instagram"]["metric_stats"]["views"]["median"],200)
    def test_experiment_names_and_delta(self):
        d=analyze(self.parse([row(post="a",follows=2,experiment="hook",variant="control"),
                              row(post="b",follows=5,experiment="hook",variant="new")]), age_hours=24)
        delta=next(k for k in d["experiments"][0]["differences"] if k["metric"]=="follows_per_1k_reach")
        self.assertEqual(delta["difference"],30)
        self.assertEqual(delta["relative_percent"],150)
        self.assertIn("pilot",d["experiments"][0]["note"])
    def test_zero_baseline_relative_unknown(self):
        d=analyze(self.parse([row(post="a",follows=0,experiment="hook",variant="control"),
                              row(post="b",follows=5,experiment="hook",variant="new")]))
        delta=next(k for k in d["experiments"][0]["differences"] if k["metric"]=="follows_per_1k_reach")
        self.assertIsNone(delta["relative_percent"])
    def test_no_matching_posts_valid_report(self):
        d=analyze(self.parse([row()]),age_hours=1,tolerance_hours=0)
        self.assertEqual(d["counts"]["selected"],0)
        self.assertIn("No posts satisfy",html_report(d,[]))
    def test_no_remote_html_and_xss(self):
        malicious="<script>alert(7)</script>"
        d=analyze(self.parse([row(title=malicious,post=malicious)]))
        out=html_report(d,[malicious])
        self.assertNotIn(malicious,out)
        self.assertIn("&lt;script&gt;",out)
        self.assertIn("Content-Security-Policy",out)
        self.assertNotIn("src=\"http",out)
        self.assertIn("id=\"post-table\"",out)
    def test_csv_formula_mitigate(self):
        d=analyze(self.parse([row(title="=HYPERLINK(1)", post="+123")]))
        out=report_csv(d)
        self.assertIn("'=HYPERLINK(1)",out)
        self.assertIn("'+123",out)
        self.assertEqual(safe_csv_text(-10),-10)


class CLITests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.p=Path(self.tmp.name)
    def tearDown(self): self.tmp.cleanup()
    def run_cli(self,*args,ok=True):
        result=subprocess.run([sys.executable,"-m","reelsignal",*args],capture_output=True,text=True)
        self.assertEqual(result.returncode,0 if ok else 2,result.stdout+result.stderr)
        return result
    def test_demo_outputs(self):
        self.run_cli("demo","--out",str(self.p))
        data=json.loads((self.p/"report.json").read_text(encoding='utf-8'))
        self.assertEqual(data["counts"]["snapshots"],48)
        self.assertEqual(data["counts"]["selected"],8)
        self.assertTrue(all(r["age_hours"]==24 for r in data["posts"]))
        self.assertTrue(all(r["growth_views"]["base"] is not None for r in data["posts"]))
        self.assertIn("Synthetic demo",(self.p/"report.html").read_text(encoding='utf-8'))
        self.run_cli("demo","--out",str(self.p),ok=False)
    def test_normalize_report(self):
        raw=self.p/"raw.csv"; canonical=self.p/"canonical.json"; out=self.p/"out"
        with raw.open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f, fieldnames=FIELDS); w.writeheader(); w.writerows(demo_rows())
        self.run_cli("validate",str(raw))
        self.run_cli("normalize",str(raw),"--out",str(canonical))
        self.run_cli("report",str(canonical),"--out",str(out),"--age-hours","24","--tolerance-hours","0")
        self.assertEqual(len(json.loads((out/"report.json").read_text(encoding='utf-8'))["posts"]),8)
    def test_refuse_input_overwrite(self):
        p=self.p/"input.json"; p.write_text(json.dumps([row()]))
        self.run_cli("normalize",str(p),"--out",str(p),"--force",ok=False)
        self.assertEqual(json.loads(p.read_text(encoding='utf-8')),[row()])
    def test_reject_nan_argument(self):
        p=self.p/"input.json"; p.write_text(json.dumps([row()]))
        self.run_cli("report",str(p),"--out",str(self.p/"out"),"--forecast-hours","nan",ok=False)
    def test_symlink_output(self):
        target=self.p/"target.json"; target.write_text("sensitive")
        out=self.p/"out.json"; out.symlink_to(target)
        p=self.p/"input.json"; p.write_text(json.dumps([row()]))
        self.run_cli("normalize",str(p),"--out",str(out),"--force",ok=False)
        self.assertEqual(target.read_text(encoding='utf-8'),"sensitive")
