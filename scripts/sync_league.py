#!/usr/bin/env python3
"""
The Stud League HQ — Daily & On-Demand Sync Script (Phase 3)
Pulls:
  1. All 18 CBS team pages, standings, and transactions (using CBS_COOKIE secret)
  2. Public Baseball Savant Statcast CSVs (batters, pitchers, MaxEV, Bat Speed, Sprint Speed)
  3. Public FanGraphs pitching leaderboard API (CSW% and Stuff+)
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
    return {
        "standings2026": [],
        "teamsMeta": [],
        "teamRosters": {},
        "transactions": [],
        "savant": {"hitting": {}, "pitching": {}},
    }


def _parse_savant_name(row: dict) -> str:
    raw = (
        row.get("last_name, first_name")
        or row.get("player_name")
        or row.get("name")
        or ""
    )
    if "," in raw:
        last, first = [x.strip() for x in raw.split(",", 1)]
        return f"{first} {last}"
    return raw.strip()


def _fmt_pct(val: str) -> str:
    if not val:
        return ""
    try:
        return f"{float(val):.1f}%"
    except Exception:
        return val if val.endswith("%") else f"{val}%"


def _fmt_1d(val: str) -> str:
    if not val:
        return ""
    try:
        return f"{float(val):.1f}"
    except Exception:
        return val


def fetch_savant_csv(player_type: str, year: int):
    if player_type == "batter":
        selections = (
            "xwoba,barrel_batted_rate,exit_velocity_avg,exit_velocity_max,"
            "hard_hit_percent,launch_angle_avg,sweet_spot_percent,xba,xslg,"
            "whiff_percent,oz_swing_percent,sprint_speed"
        )
    else:
        selections = (
            "xera,whiff_percent,hard_hit_percent,barrel_batted_rate,"
            "exit_velocity_avg,xwoba,xba,xslg,oz_swing_percent,"
            "ff_avg_speed,groundballs_percent"
        )
    url = (
        f"https://baseballsavant.mlb.com/leaderboard/custom"
        f"?year={year}&type={player_type}&filter=&min=10&selections={selections}"
        f"&chart=false&x=xwoba&y=xwoba&r=no&chartType=beeswarm&csv=true"
    )
    try:
        r = requests.get(url, timeout=25, headers={"User-Agent": "Mozilla/5.0"})
        text = r.content.decode("utf-8-sig", errors="replace")
        if r.status_code != 200 or "last_name" not in text[:300]:
            return {}
        out = {}
        reader = csv.DictReader(io.StringIO(text))
        for raw_row in reader:
            row = {k.strip(): (v or "").strip() for k, v in raw_row.items() if k}
            k = norm_name(_parse_savant_name(row))
            if not k:
                continue
            if player_type == "batter":
                out[k] = {
                    "xwoba": row.get("xwoba", ""),
                    "barrel": _fmt_pct(row.get("barrel_batted_rate", "")),
                    "ev": _fmt_1d(row.get("exit_velocity_avg", "")),
                    "maxEv": _fmt_1d(row.get("exit_velocity_max", "")),
                    "hardhit": _fmt_pct(row.get("hard_hit_percent", "")),
                    "la": _fmt_1d(row.get("launch_angle_avg", "")),
                    "sweetSpot": _fmt_pct(row.get("sweet_spot_percent", "")),
                    "xba": row.get("xba", ""),
                    "xslg": row.get("xslg", ""),
                    "whiff": _fmt_pct(row.get("whiff_percent", "")),
                    "chase": _fmt_pct(row.get("oz_swing_percent", "")),
                    "batSpd": "",
                    "sprint": _fmt_1d(row.get("sprint_speed", "")),
                }
            else:
                out[k] = {
                    "xera": row.get("xera", ""),
                    "whiff": _fmt_pct(row.get("whiff_percent", "")),
                    "hardhit": _fmt_pct(row.get("hard_hit_percent", "")),
                    "barrel": _fmt_pct(row.get("barrel_batted_rate", "")),
                    "ev": _fmt_1d(row.get("exit_velocity_avg", "")),
                    "xwoba": row.get("xwoba", ""),
                    "xba": row.get("xba", ""),
                    "xslg": row.get("xslg", ""),
                    "chase": _fmt_pct(row.get("oz_swing_percent", "")),
                    "csw": "",
                    "fbVelo": _fmt_1d(row.get("ff_avg_speed", "")),
                    "gbPct": _fmt_pct(row.get("groundballs_percent", "")),
                    "stuffPlus": "",
                }
        return out
    except Exception as e:
        print(f"Savant {player_type} {year} skipped:", e)
        return {}


def merge_savant_extra(target: dict, url: str, csv_col: str, out_key: str, formatter=_fmt_1d):
    count = 0
    try:
        r = requests.get(url, timeout=25, headers={"User-Agent": "Mozilla/5.0"})
        text = r.content.decode("utf-8-sig", errors="replace")
        if r.status_code != 200 or "," not in text[:300]:
            return 0
        reader = csv.DictReader(io.StringIO(text))
        for raw_row in reader:
            row = {k.strip(): (v or "").strip() for k, v in raw_row.items() if k}
            val = row.get(csv_col, "")
            if not val:
                continue
            k = norm_name(_parse_savant_name(row))
            if not k:
                continue
            target.setdefault(k, {})[out_key] = formatter(val)
            count += 1
    except Exception as e:
        print(f"Extra Savant {out_key} skipped:", e)
    return count


def merge_fangraphs_pitching(pitching: dict, year: int):
    url = (
        f"https://www.fangraphs.com/api/leaders/major-league/data"
        f"?age=&pos=all&stats=pit&lg=all&season={year}&season1={year}"
        f"&ind=0&qual=0&type=8&month=0&pageitems=2000"
    )
    csw_cnt = 0
    stuff_cnt = 0
    try:
        r = requests.get(
            url,
            timeout=25,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
                "Accept": "application/json",
            },
        )
        if r.status_code != 200:
            print(f"FanGraphs pitching {year} HTTP {r.status_code}")
            return 0, 0
        rows = r.json().get("data", [])
        for row in rows:
            name = row.get("PlayerName") or row.get("Name") or ""
            k = norm_name(name)
            if not k:
                continue
            entry = pitching.setdefault(k, {})
            csw = row.get("C+SwStr%")
            if csw is None or csw == "":
                csw = row.get("CSW%")
            if csw is not None and csw != "":
                try:
                    v = float(csw)
                    if v <= 1.0:
                        v *= 100.0
                    entry["csw"] = f"{v:.1f}%"
                    csw_cnt += 1
                except Exception:
                    pass
            stuff = row.get("sp_stuff")
            if stuff is not None and stuff != "":
                try:
                    entry["stuffPlus"] = str(round(float(stuff)))
                    stuff_cnt += 1
                except Exception:
                    pass
    except Exception as e:
        print(f"FanGraphs pitching {year} skipped:", e)
    return csw_cnt, stuff_cnt


def fetch_savant():
    yr = datetime.datetime.utcnow().year
    used_yr = yr
    hitting = fetch_savant_csv("batter", yr)
    if not hitting:
        used_yr = yr - 1
        hitting = fetch_savant_csv("batter", used_yr)
    pitching = fetch_savant_csv("pitcher", used_yr) or fetch_savant_csv("pitcher", used_yr - 1)

    max_ev_cnt = merge_savant_extra(
        hitting,
        f"https://baseballsavant.mlb.com/leaderboard/statcast?type=batter&year={used_yr}&position=&team=&min=10&csv=true",
        "max_hit_speed",
        "maxEv",
    )
    bat_spd_cnt = merge_savant_extra(
        hitting,
        f"https://baseballsavant.mlb.com/leaderboard/bat-tracking?year={used_yr}&csv=true",
        "avg_bat_speed",
        "batSpd",
    )
    sprint_cnt = merge_savant_extra(
        hitting,
        f"https://baseballsavant.mlb.com/leaderboard/sprint_speed?min_season={used_yr}&max_season={used_yr}&position=&team=&min=10&csv=true",
        "sprint_speed",
        "sprint",
    )
    csw_cnt, stuff_cnt = merge_fangraphs_pitching(pitching, used_yr)

    print(
        f"Savant ({used_yr}) loaded: {len(hitting)} batters, {len(pitching)} pitchers "
        f"| MaxEV: {max_ev_cnt}, BatSpd: {bat_spd_cnt}, Sprint: {sprint_cnt}, "
        f"CSW%: {csw_cnt}, Stuff+: {stuff_cnt}"
    )
    return {"hitting": hitting, "pitching": pitching}


def parse_cbs_rosters(session: requests.Session, existing: dict):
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
                    if lbl == "Reserves":
                        current_slot = "Reserve"
                    elif lbl in ("Injured", "Minors", "Active"):
                        current_slot = lbl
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
                    if is_pitcher
                    else {"ba": cells[10], "r": cells[11], "hr": cells[12], "rbi": cells[13], "sb": cells[14]}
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
    savant = fetch_savant()
    existing["savant"] = savant
    existing["capturedAt"] = now_iso

    cookie = os.environ.get("CBS_COOKIE", "").strip()
    if not cookie:
        print("CBS_COOKIE secret not set — keeping existing CBS rosters and saving Statcast.")
        existing["cbsAuthWarning"] = True
    else:
        sess = requests.Session()
        sess.headers.update({
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            "Cookie": cookie,
        })
        rosters, pick_owners = parse_cbs_rosters(sess, existing)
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
    if existing.get("cbsAuthWarning"):
        raise SystemExit("CBS_COOKIE expired or blocked — update the CBS_COOKIE secret in GitHub.")
    if not savant.get("hitting") or not savant.get("pitching"):
        raise SystemExit("Baseball Savant returned 0 players — keeping previous data.")

if __name__ == "__main__":
    main()
