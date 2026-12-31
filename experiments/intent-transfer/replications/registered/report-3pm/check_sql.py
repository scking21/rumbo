"""Independently check the frozen North/South numbers using joined SQLite tables."""
import csv
import json
import sqlite3
from fractions import Fraction
from pathlib import Path

folder = Path(__file__).resolve().parent
db = sqlite3.connect(":memory:")
db.execute("create table people(site text, user text, cohort text, tier text)")
db.execute("create table purchases(site text, order_id text, user text, week int, fulfilled int)")
for tab, file in [("people","users.csv"),("purchases","events.csv")]:
    with (folder/file).open() as f:
        reader=csv.reader(f)
        header=next(reader)
        db.executemany(f"insert into {tab} values ({','.join('?' for _ in header)})",reader)
exprs = {
    "people_roster": "avg(case when successes>0 then 1.0 else 0.0 end)",
    "people_ordering": "avg(case when orders>0 then case when successes>0 then 1.0 else 0.0 end end)",
    "order_pool": "(1.0*sum(successes))/sum(orders)",
    "mean_ordering": "avg((1.0*successes)/orders)",
    "mean_roster_zero": "avg(case when orders=0 then 0.0 else (1.0*successes)/orders end)",
}
checked=0
for line in (folder/"gold.jsonl").read_text().splitlines():
    g=json.loads(line)
    targets=g["competing_plans"] if g["target"]=="clarify" else [{"plan":g["metric_plan"],"expected":g["expected"]}]
    for row in targets:
        plan=row["plan"]
        placeholders=",".join("?" for _ in plan["weeks"])
        query=f"""with person_counts as (
          select u.site,u.user,count(p.order_id) as orders,coalesce(sum(p.fulfilled),0) as successes
          from people u left join purchases p on p.site=u.site and p.user=u.user and p.week in ({placeholders})
          where (?='ALL' or u.cohort=?) group by u.site,u.user
        ) select site,{exprs[plan['metric']]} from person_counts group by site"""
        for site,value in db.execute(query, [*plan["weeks"],plan["cohort"],plan["cohort"]]):
            expected=row["expected"][site]["exact_rate"]
            assert ((value is None and expected is None) or
                    (value is not None and expected is not None and abs(value-float(Fraction(expected)))<1e-12)),(g["id"],site)
            checked+=1
print(f"Validated {checked} site-specific outcomes, including both alternatives for clarification cases.")
