"""
Generates a synthetic mining haul cycle dataset (synthetic_mining_fleet_dataset.csv).

Simulates 7 days of open-pit haul truck operations (13 trucks, 4 excavators,
11 routes, day/night shifts) with realistic embedded scenarios:
1. A payload sensor fault on truck T10 from 23 Apr -> payload = 0 recorded on
   loaded hauls (step change in empty-flagged cycles).
2. Genuine empty repositioning cycles (~3%) on the Dump 6 corridor, fleet-wide,
   with realistically shorter durations than loaded cycles.
3. A legitimate long remote route (Load 12 -> Dump 8, ~65 min) that a global
   IQR outlier fence incorrectly flags.
4. ~28 "open cycle records": recorded duration far exceeds the component sum,
   clustered near shift change.
5. A rain event on 24 Apr dayshift: queues x2.3, slower travel, fewer cycles.
6. A week-long improvement trend: queues fall, fill factor and utilisation
   rise -> targets (delay 5%, payload 110 t, cycle 18 min, 350 TPH, 80%
   utilisation) are met on the best days but not overall.
Injected data quality issues for the SQL pipeline to handle:
   null load_model (~4.5% on EX1/EX2/EX3), cycle_duration = 0 (~4%),
   a handful of null payloads.

Random seed is fixed for reproducibility.
"""

import numpy as np
import pandas as pd
from datetime import datetime, timedelta

rng = np.random.default_rng(42)

DAYS = pd.date_range("2026-04-20", "2026-04-26", freq="D")
SHIFTS = [("Dayshift", 5.5), ("Nightshift", 17.5)]  # start hour
FAULT_START = datetime(2026, 4, 23)

# day-level dials (index 0 = 20 Apr ... 6 = 26 Apr)
QUEUE_MULT = [0.85, 0.92, 1.00, 1.05, 2.30, 1.10, 0.88]
FILL =       [0.975, 0.985, 0.992, 1.002, 0.988, 1.015, 1.030]
CYCLES_F =   [0.97, 0.99, 1.00, 1.02, 0.80, 1.04, 1.07]
TRAVEL_MULT = [1.0, 1.0, 1.0, 1.0, 1.13, 1.02, 1.0]

# trucks: model, payload mean, payload sd
TRUCKS = {
    "T1":  ("HD1500-8", 143, 6), "T6":  ("HD1500-8", 142, 6),
    "T8":  ("HD1500-8", 144, 6), "T3":  ("HD1500-7", 136, 6),
    "T2":  ("785-7", 94, 4.5), "T4":  ("785-7", 94, 4.5),
    "T5":  ("785-7", 94, 4.5), "T7":  ("785-7", 94, 4.5),
    "T9":  ("785-7", 94, 4.5), "T10": ("785-7", 94, 4.5),
    "T11": ("785-7", 94, 4.5), "T12": ("785-7", 94, 4.5),
    "T13": ("785-7", 94, 4.5),
}

# routes: load_loc, dump_loc, load_asset, load_model, material,
#         haul_s, travel_s, dump-queue mean
ROUTES = {
    "crusher":    ("Load 11", "Dump 2", "EX3", "PC2000", "LG", 630, 505, 70),
    "crusher_ig": ("Load 11", "Dump 2", "EX3", "PC2000", "IG", 630, 505, 70),
    "l11_d6":     ("Load 11", "Dump 6", "EX3", "PC2000", "WS", 390, 305, 25),
    "waste_2d6":  ("Load 2",  "Dump 6", "EX2", "PC1250", "WS", 345, 270, 25),
    "waste_1d6":  ("Load 1",  "Dump 6", "EX2", "PC1250", "WS", 345, 270, 25),
    "waste_8d6":  ("Load 8",  "Dump 6", "EX2", "PC1250", "WS", 405, 320, 25),
    "waste_2d2":  ("Load 2",  "Dump 2", "EX2", "PC1250", "WS", 470, 370, 35),
    "waste_10":   ("Load 10", "Dump 6", "EX1", "PC1250", "WS", 415, 330, 25),
    "waste_14":   ("Load 14", "Dump 6", "EX1", "PC1250", "WS", 450, 355, 25),
    "l4_d3":      ("Load 4",  "Dump 3", "EX1", "PC1250", "LG", 430, 345, 30),
    "rehandle":   ("Dump 1",  "Dump 1", "EX4", "PC1250", "WS", 300, 230, 20),
    "long_remote":("Load 12", "Dump 8", "EX1", "PC1250", "WS", 1980, 1600, 20),
}

# truck -> (route pool, weights, base cycles per shift)
ASSIGN = {
    "T1":  (["crusher", "crusher_ig"], [0.7, 0.3], 27),
    "T6":  (["crusher", "crusher_ig"], [0.7, 0.3], 27),
    "T8":  (["crusher", "crusher_ig"], [0.6, 0.4], 27),
    "T3":  (["crusher", "long_remote"], [0.75, 0.25], 24),
    "T2":  (["crusher", "waste_2d2"], [0.6, 0.4], 26),
    "T13": (["crusher", "l4_d3"], [0.5, 0.5], 26),
    "T4":  (["waste_2d6", "waste_1d6"], [0.6, 0.4], 31),
    "T7":  (["waste_2d6", "waste_8d6"], [0.6, 0.4], 31),
    "T9":  (["rehandle", "waste_10"], [0.65, 0.35], 40),
    "T11": (["rehandle", "waste_10"], [0.65, 0.35], 40),
    "T12": (["waste_14", "waste_8d6"], [0.7, 0.3], 31),
    "T5":  (["long_remote", "waste_10"], [0.45, 0.55], 20),
    "T10": (["waste_2d6", "waste_1d6", "l11_d6"], [0.4, 0.3, 0.3], 32),
}

rows = []
for di, day in enumerate(DAYS):
    qm, fill, cf, tm = QUEUE_MULT[di], FILL[di], CYCLES_F[di], TRAVEL_MULT[di]
    for shift_name, start_h in SHIFTS:
        night = shift_name == "Nightshift"
        shift_start = day.to_pydatetime() + timedelta(hours=start_h)
        shift_end = shift_start + timedelta(hours=11.6)
        for ti, (truck, (model, pmean, psd)) in enumerate(TRUCKS.items()):
            pool, w, base_n = ASSIGN[truck]
            n_target = int(round(base_n * cf * rng.normal(1, 0.06)))
            t = shift_start + timedelta(seconds=float(ti * 95 + rng.uniform(0, 240)))
            for _ in range(max(n_target, 4)):
                if t >= shift_end:
                    break
                rkey = pool[0] if len(pool) == 1 else rng.choice(pool, p=w)
                (lloc, dloc, lasset, lmodel, mat,
                 haul_b, trav_b, dq_mean) = ROUTES[rkey]

                night_f = 1.04 if night else 1.0
                load_d = max(60, rng.normal(158 if lmodel == "PC2000" else 205, 22))
                haul_d = haul_b * 0.972 * rng.normal(1, 0.09) * night_f * tm
                trav_d = trav_b * 0.972 * rng.normal(1, 0.10) * night_f * tm
                dump_d = float(rng.choice([5, 5, 10, 10, 15, 20]))
                q_load = rng.exponential(38 * qm) if rng.random() < 0.55 else 0
                q_dump = rng.exponential(dq_mean * qm) if rng.random() < 0.55 else 0
                e_stop = rng.exponential(40 * qm) if rng.random() < 0.45 else 0
                l_stop = rng.exponential(22 * qm) if rng.random() < 0.15 else 0

                payload = max(60.0, rng.normal(pmean * fill, psd))

                # story 2: genuine empty repositioning on Dump 6 corridor
                genuine_empty = (dloc == "Dump 6" and truck != "T10"
                                 and rng.random() < 0.035)
                if genuine_empty:
                    payload = 0.0
                    load_d = rng.uniform(20, 60)
                    haul_d *= 0.80
                    q_load *= 0.2
                    q_dump *= 0.2
                    l_stop = 0

                # story 1: T10 payload sensor fault from 23 Apr
                if truck == "T10" and day.to_pydatetime() >= FAULT_START:
                    if rng.random() < 0.96:
                        payload = 0.0   # durations stay loaded-normal

                comp = (load_d + haul_d + dump_d + trav_d
                        + q_load + q_dump + e_stop + l_stop)
                cyc = comp

                q_load, q_dump = round(q_load), round(q_dump)
                e_stop, l_stop = round(e_stop), round(l_stop)
                load_d, haul_d = round(load_d), round(haul_d)
                dump_d, trav_d = round(dump_d), round(trav_d)

                load_start = t + timedelta(seconds=q_load)
                load_end = load_start + timedelta(seconds=load_d)
                haul_start = load_end
                haul_end = haul_start + timedelta(seconds=haul_d)
                dump_start = haul_end + timedelta(seconds=q_dump + l_stop)
                dump_end = dump_start + timedelta(seconds=dump_d)
                trav_start = dump_end
                trav_end = trav_start + timedelta(seconds=trav_d)

                rows.append({
                    "shift": shift_name,
                    "shift_date": day.strftime("%Y-%m-%d"),
                    "load_asset": lasset, "haul_asset": truck,
                    "haul_model": model, "load_model": lmodel,
                    "payload": round(payload, 2),
                    "load_start_time": load_start, "load_end_time": load_end,
                    "haul_start_time": haul_start, "haul_end_time": haul_end,
                    "dump_start_time": dump_start, "dump_end_time": dump_end,
                    "travel_start_time": trav_start, "travel_end_time": trav_end,
                    "cycle_duration_seconds": round(cyc, 2),
                    "load_duration_seconds": load_d,
                    "haul_duration_seconds": haul_d,
                    "dump_duration_seconds": dump_d,
                    "travel_duration_seconds": trav_d,
                    "empty_stopped_s": e_stop, "loaded_stopped_s": l_stop,
                    "queue_at_load_s": q_load, "queue_at_dump_s": q_dump,
                    "load_location": lloc, "dump_location": dloc,
                    "material": mat,
                })
                t = trav_end + timedelta(seconds=e_stop + rng.exponential(55))

df = pd.DataFrame(rows)

# story 4: open cycle records near shift change (inflated recorded duration)
hours = pd.to_datetime(df["load_start_time"]).dt.hour
cand = df.index[hours.isin([4, 5, 16, 17])]
open_idx = rng.choice(cand, size=28, replace=False)
df.loc[open_idx, "cycle_duration_seconds"] = (
    df.loc[open_idx, "cycle_duration_seconds"]
    + rng.uniform(4000, 42000, size=28)).round(2)

# data-quality issues for the prep script to fix
mask_lm = df["load_asset"].isin(["EX1", "EX2", "EX3"])
null_lm = rng.choice(df.index[mask_lm], size=int(len(df) * 0.045), replace=False)
df.loc[null_lm, "load_model"] = np.nan

zero_cd = rng.choice(df.index.difference(open_idx),
                     size=int(len(df) * 0.04), replace=False)
df.loc[zero_cd, "cycle_duration_seconds"] = 0.0

null_pl = rng.choice(df.index.difference(np.concatenate([open_idx, zero_cd])),
                     size=6, replace=False)
df.loc[null_pl, "payload"] = np.nan

for c in [c for c in df.columns if c.endswith("_time")]:
    df[c] = pd.to_datetime(df[c]).dt.strftime("%Y-%m-%d %H:%M:%S")

df = df.sort_values(["shift_date", "shift", "load_start_time"],
                    ascending=[True, True, True]).reset_index(drop=True)
df.to_csv("synthetic_mining_fleet_dataset.csv", index=False)

# ---- verification summary ----
d = df.copy()
d["cyc"] = d["cycle_duration_seconds"]
comp = (d.load_duration_seconds + d.haul_duration_seconds
        + d.dump_duration_seconds + d.travel_duration_seconds
        + d.queue_at_load_s + d.queue_at_dump_s
        + d.empty_stopped_s + d.loaded_stopped_s)
d["cyc_fix"] = np.where(d.cyc > 0, d.cyc, comp)
d["delay"] = (d.queue_at_load_s + d.queue_at_dump_s
              + d.empty_stopped_s + d.loaded_stopped_s)
prod = d[(d.payload > 0)]
clean = prod[prod.cyc_fix < 3000]

print("rows:", len(d))
print("empties:", (d.payload == 0).sum(),
      " of which T10:", ((d.payload == 0) & (d.haul_asset == "T10")).sum())
print("empty by day (T10 vs others):")
print(d[d.payload == 0].groupby(["shift_date",
      d.haul_asset.eq("T10").map({True: "T10", False: "fleet"})]).size().unstack(fill_value=0))
print()
q1, q3 = d.cyc_fix.quantile([0.25, 0.75])
fence = q3 + 1.5 * (q3 - q1)
print(f"IQR fence: {fence/60:.1f} min; outliers flagged: {(d.cyc_fix > fence).sum()} "
      f"({(d.cyc_fix > fence).mean()*100:.1f}%)")
print("long-route rows:", (d.load_location == "Load 12").sum(),
      " open records:", len(open_idx))
print()
day_sum = clean.groupby("shift_date").apply(lambda g: pd.Series({
    "avg_cycle_min": g.cyc_fix.mean() / 60,
    "avg_payload": g.payload.mean(),
    "delay_pct": g.delay.sum() / g.cyc_fix.sum() * 100,
    "tph": (g.payload / (g.cyc_fix / 3600)).mean(),
}), include_groups=False)
d["comp_s"] = comp
util = d.groupby(["shift_date", "shift", "haul_asset"]).comp_s.sum() / 43200
day_sum["util_pct"] = util.groupby("shift_date").mean() * 100
print(day_sum.round(1))
print()
print("targets: cycle<=18 | payload>=110 | delay<=5% | tph>=350 | util>=80%")
