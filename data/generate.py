"""Reproducible synthetic order-level dataset. No real customer information."""
import csv
import random
from datetime import date, timedelta
from pathlib import Path

rng = random.Random(42)
path=Path(__file__).with_name("orders.csv")
categories={"手机配件":(119,0.30),"智能家居":(259,0.28),"电脑外设":(199,0.27),"影音设备":(329,0.15)}
channels=["线上直营","电商平台","线下门店"]
rows=[]
for month in range(1,13):
    n = [240,230,285,300,330,310,340,365,350,410,285,300][month-1]
    for _ in range(n):
        cat=rng.choices(list(categories),weights=[v[1] for v in categories.values()])[0]
        channel=rng.choices(channels,weights=[0.4,0.45,0.15])[0]
        quantity=rng.choices([1,2,3,4],weights=[0.65,0.23,0.09,0.03])[0]
        price=round(categories[cat][0]*rng.uniform(.8,1.2),2)
        discount=round(rng.uniform(.02,.18 if month!=11 else .23),2)
        revenue=round(quantity*price*(1-discount),2)
        rows.append([f"O{len(rows)+1:06}",date(2026,month,rng.randint(1,28)).isoformat(),
          f"C{rng.randint(1,950):04}",cat,channel,rng.choice(["苏州","上海","杭州","南京"]),
          quantity,price,discount,revenue,round(revenue*rng.uniform(.12,.32),2)])
with path.open("w",encoding="utf-8",newline="") as f:
    w=csv.writer(f)
    w.writerow(["order_id","order_date","customer_id","category","channel","city","quantity","unit_price","discount","revenue","profit"])
    w.writerows(rows)
print(f"Generated {len(rows)} records in {path}")
