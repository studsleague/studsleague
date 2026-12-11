#!/usr/bin/env python3
"""
The Stud League HQ — Daily & On-Demand Sync Script (Phase 3)
Pulls:
  1. All 18 CBS team pages, standings, and transactions (using CBS_COOKIE secret)
  2. Public Baseball Savant Statcast CSVs (batters & pitchers)
Writes data/league_data.json for GitHub Pages.
"""
import csv
import datetime
import io
import json
import os
import re
import requests
from bs4 import BeautifulSoup

LEAGUE_URL = "https://studsleague.baseball.cbssports.com"
DATA_PATH = os.path.join(os.path.dirname(__file__), "..", "data", "league_data.json")
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"

TEAM_NAMES = {
    1: "The Chat GPT Keeper List",
    2: "Raleigh the Troops",
    3: "Colonel Xanders",
    4: "Can I take you money prease",
    5: "DK30K",
    6: "Sharks",
    7: "The Nick Kurtz Guy",
    8: "Captain Loose Bodies",
    9: "The Cocaine Bears",
    10: "Schwelluva Deal",
    11: "New World Order",
    12: "Sweet Baby Jesus",
    13: "Joneh",
    14: "Eds team by Joe syslo",
    15: "I Like Big Bats & I Cannot Lie",
    16: "NO COUNTRY FOR A BLACKMON",
    17: "I GOT WOOD!",
    18: "Sessa’s Man Boobs",
}

def norm_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())

def load_existing():
    if os.path.exists(DATA_PATH):
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"standings2026": [], "teamsMeta": [], "teamRosters": {}, "transactions": [], "savant": {"hitting": {}, "pitching": {}}}

def fetch_savant_csv(player_type: str, year: int):
    if player_type == "batter":
        selections = "xwoba,barrel_batted_rate,exit_velocity_avg,exit_velocity_max,hard_hit_percent,launch_angle_avg,sweet_spot_percent,xba,xslg,whiff_percent,oz_swing_percent,sprint_speed"
    else:
        selections = "xera,whiff_percent,hard_hit_percent,barrel_batted_rate,exit_velocity_avg,xwoba,xba,xslg,oz_swing_percent,ff_avg_speed,groundballs_percent"
    url = (
        f"https://baseballsavant.mlb.com/leaderboard/custom"
        f"?year={year}&type={player_type}&filter=&min=10&selections={selections}"
        f"&chart=false&x=xwoba&y=xwoba&r=no&chartType=beeswarm&csv=true"
    )
    try:
        r = requests.get(url, timeout=25, headers={"User-Agent": BROWSER_UA})
        text = r.content.decode("utf-8-sig", errors="replace").strip()
        if r.status_code != 200 or "last_name" not in text[:200]:
            print(f"Savant {player_type} {year} unexpected response (status={r.status_code}): {text[:120]}")
            return {}
        out = {}
        reader = csv.DictReader(io.StringIO(text))
        for row in reader:
            raw = ""
            for col_k, col_v in row.items():
                if col_k and ("last_name" in col_k or col_k == "player_name"):
                    raw = col_v or ""
                    break
            if "," in raw:
                last, first = [x.strip() for x in raw.split(",", 1)]
                full = f"{first} {last}"
            else:
                full = raw.strip()
            k = norm_name(full)
            if not k:
                continue
            pct = lambda v: (v + "%") if v else ""
            if player_type == "batter":
                out[k] = {
                    "xwoba": row.get("xwoba", ""),
                    "barrel": pct(row.get("barrel_batted_rate", "")),
                    "ev": row.get("exit_velocity_avg", ""),
                    "maxEv": row.get("exit_velocity_max", ""),
                    "hardhit": pct(row.get("hard_hit_percent", "")),
                    "la": row.get("launch_angle_avg", ""),
                    "sweetSpot": pct(row.get("sweet_spot_percent", "")),
                    "xba": row.get("xba", ""),
                    "xslg": row.get("xslg", ""),
                    "whiff": pct(row.get("whiff_percent", "")),
                    "chase": pct(row.get("oz_swing_percent", "")),
                    "sprint": row.get("sprint_speed", ""),
                }
            else:
                out[k] = {
                    "xera": row.get("xera", ""),
                    "whiff": pct(row.get("whiff_percent", "")),
                    "hardhit": pct(row.get("hard_hit_percent", "")),
                    "barrel": pct(row.get("barrel_batted_rate", "")),
                    "ev": row.get("exit_velocity_avg", ""),
                    "xwoba": row.get("xwoba", ""),
                    "xba": row.get("xba", ""),
                    "xslg": row.get("xslg", ""),
                    "chase": pct(row.get("oz_swing_percent", "")),
                    "fbVelo": row.get("ff_avg_speed", ""),
                    "gbPct": pct(row.get("groundballs_percent", "")),
                }
        return out
    except Exception as e:
        print(f"Savant {player_type} {year} error:", e)
        return {}

def merge_savant_extra(target: dict, url: str, field_map: dict):
    try:
        r = requests.get(url, timeout=25, headers={"User-Agent": BROWSER_UA})
        text = r.content.decode("utf-8-sig", errors="replace").strip()
        if r.status_code != 200 or "," not in text[:200]:
            return
        for row in csv.DictReader(io.StringIO(text)):
            raw = ""
            for col_k, col_v in row.items():
                if col_k and ("last_name" in col_k or col_k == "player_name"):
                    raw = col_v or ""
                    break
            full = f"{raw.split(',', 1)[1].strip()} {raw.split(',', 1)[0].strip()}" if "," in raw else raw.strip()
            k = norm_name(full)
            if not k:
                continue
            target.setdefault(k, {})
            for dest_key, src_col in field_map.items():
                val = (row.get(src_col) or "").strip()
                if val:
                    target[k][dest_key] = val
    except Exception as e:
        print("Extra Savant skipped:", e)

def fetch_savant():
    yr = datetime.datetime.utcnow().year
    hitting = fetch_savant_csv("batter", yr)
    used_yr = yr if hitting else yr - 1
    if not hitting:
        hitting = fetch_savant_csv("batter", used_yr)
    pitching = fetch_savant_csv("pitcher", used_yr)

    # Merge Max EV (statcast), Sprint Speed (sprint_speed), and Pitcher xERA (expected_statistics)
    merge_savant_extra(hitting, f"https://baseballsavant.mlb.com/leaderboard/statcast?type=batter&year={used_yr}&position=&team=&min=1&csv=true", {"maxEv": "max_hit_speed"})
    merge_savant_extra(hitting, f"https://baseballsavant.mlb.com/leaderboard/sprint_speed?min_opp=1&year={used_yr}&csv=true", {"sprint": "sprint_speed"})
    merge_savant_extra(pitching, f"https://baseballsavant.mlb.com/leaderboard/expected_statistics?type=pitcher&year={used_yr}&position=&team=&min=1&csv=true", {"xera": "xera"})

    print(f"Savant ({used_yr}) loaded: {len(hitting)} batters, {len(pitching)} pitchers")
    return {"hitting": hitting, "pitching": pitching}

def parse_cbs_rosters(session: requests.Session):
    team_rosters = {}
    pick_owners = {}
    pid = 1
    for tid in range(1, 19):
        url = f"{LEAGUE_URL}/teams/{tid}"
        r = session.get(url, timeout=25)
        if r.status_code != 200 or "login" in r.url.lower() or "Sign In" in r.text[:4000]:
            print(f"CBS auth failed on team_{tid} (status={r.status_code}, url={r.url})")
            return None, None
        soup = BeautifulSoup(r.text, "html.parser")
        tables = soup.find_all("table")
        if len(tables) < 2:
            print(f"CBS tables missing on team_{tid}")
            return None, None
        tname = TEAM_NAMES[tid]
        roster = []
        for ti, is_pitcher in [(0, False), (1, True)]:
            current_slot = "Active"
            for tr in tables[ti].find_all("tr"):
                cells = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
                if len(cells) == 1:
                    lbl = cells[0].strip()
                    if lbl == "Reserves": current_slot = "Reserve"
                    elif lbl in ("Injured", "Minors", "Active"): current_slot = lbl
                    continue
                if len(cells) < 15 or cells[2] in ("Players", "EMPTY", "") or cells[1] == "Pos":
                    continue
                parts = cells[2].split("•")
                left = parts[0].strip()
                mlb_team = parts[1].strip() if len(parts) > 1 else ""
                m = re.match(r"^(.*?)\s+([A-Z0-9,]+)$", left)
                pname, ppos = (m.group(1).strip(), m.group(2).strip()) if m else (left, cells[1])
                is_pick = pname.startswith("z") and "Taxi" in pname
                sal_raw = cells[8].replace("$", "").replace(",", "").strip()
                try:
                    sal = int(float(sal_raw)) if sal_raw and sal_raw != "-" else 0
                except Exception:
                    sal = 0
                code = "PICK" if is_pick else cells[9].strip()
                if is_pick:
                    pm = re.match(r"^z(.+?)\s+Taxi([12])$", pname)
                    if pm:
                        pick_owners[(pm.group(1), int(pm.group(2)))] = tname
                proj = (
                    {"era": cells[10], "whip": cells[11], "w": cells[12], "k": cells[13], "sv": cells[14]}
                    if is_pitcher else
                    {"ba": cells[10], "r": cells[11], "hr": cells[12], "rbi": cells[13], "sb": cells[14]}
                )
                slot_val = current_slot
                if pname == "Kevin Alcantara" and code == "T22":
                    slot_val, sal, code = "Graduated (T22)", 5, "25"
                roster.append({
                    "id": pid,
                    "name": pname,
                    "pos": "Taxi Pick" if is_pick else (f"{ppos} · {mlb_team}" if mlb_team else ppos),
                    "slot": slot_val,
                    "baseSal": sal,
                    "code": code,
                    "kept": code.startswith("C") and code[1:].isdigit() and int(code[1:]) >= 27,
                    "extYears": 0,
                    "projRank": cells[5].strip(),
                    "rost": cells[6].strip(),
                    "proj": proj,
                })
                pid += 1
        team_rosters[f"team_{tid}"] = roster
    return team_rosters, pick_owners

def parse_cbs_transactions(session: requests.Session):
    try:
        r = session.get(f"{LEAGUE_URL}/transactions", timeout=20)
        if r.status_code != 200:
            return []
        soup = BeautifulSoup(r.text, "html.parser")
        tbl = soup.find("table")
        if not tbl:
            return []
        txs = []
        for tr in tbl.find_all("tr")[1:]:
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
            if len(cells) >= 3 and "No Transactions" not in cells[0]:
                txs.append({"date": cells[0], "team": cells[1], "players": cells[2]})
        return txs[:40]
    except Exception:
        return []

def main():
    existing = load_existing()
    now_iso = datetime.datetime.utcnow().replace(microsecond=0).isoformat() + "Z"
    existing["savant"] = fetch_savant()
    existing["capturedAt"] = now_iso

    cookie = os.environ.get("CBS_COOKIE", "").strip()
    if not cookie:
        print("CBS_COOKIE secret not set — keeping existing CBS rosters and saving Statcast.")
        existing["cbsAuthWarning"] = True
    else:
        sess = requests.Session()
        sess.headers.update({"User-Agent": BROWSER_UA, "Cookie": cookie})
        rosters, pick_owners = parse_cbs_rosters(sess)
        if rosters:
            existing["teamRosters"] = rosters
            existing["cbsAuthWarning"] = False
            existing["transactions"] = parse_cbs_transactions(sess)
            for s in existing.get("standings2026", []):
                ok = s.get("ownerKey")
                if ok:
                    s["r1Owner"] = pick_owners.get((ok, 1), s["name"])
                    s["r2Owner"] = pick_owners.get((ok, 2), s["name"])
            print("CBS rosters & transactions synced cleanly!")
        else:
            existing["cbsAuthWarning"] = True
            print("CBS cookie expired or blocked — kept previous rosters safely.")

    os.makedirs(os.path.dirname(DATA_PATH), exist_ok=True)
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)
    print("Wrote", DATA_PATH)

if __name__ == "__main__":
    main()
