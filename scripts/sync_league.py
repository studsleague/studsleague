#!/usr/bin/env python3
"""
The Stud League HQ — Daily & On-Demand Sync Script (Phase 3)
Pulls:
  1. All 18 CBS team pages, standings, and transactions (using CBS_COOKIE secret)
  2. Public CBS Sports full-season / ROS projections by position to build the live Free Agent pool
  3. Public Baseball Savant Statcast CSVs (batters, pitchers, MaxEV, Bat Speed, Sprint Speed)
  4. Public FanGraphs pitching leaderboard API (CSW% and Stuff+)
Writes data/league_data.json for GitHub Pages.
"""
import csv
import datetime
import io
import json
import os
import re
import unicodedata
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

UA_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
}


def norm_name(name: str) -> str:
    s = unicodedata.normalize("NFKD", name or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\.?\b", "", s, flags=re.IGNORECASE)
    return re.sub(r"[^a-z0-9]", "", s.lower())


def load_existing():
    if os.path.exists(DATA_PATH):
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "standings2026": [],
        "teamsMeta": [],
        "teamRosters": {},
        "freeAgents": [],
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
        r = requests.get(url, timeout=25, headers=UA_HEADERS)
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
                    "brl": _fmt_pct(row.get("barrel_batted_rate", "")),
                    "ev": _fmt_1d(row.get("exit_velocity_avg", "")),
                    "maxEv": _fmt_1d(row.get("exit_velocity_max", "")),
                    "hh": _fmt_pct(row.get("hard_hit_percent", "")),
                    "la": _fmt_1d(row.get("launch_angle_avg", "")),
                    "swSp": _fmt_pct(row.get("sweet_spot_percent", "")),
                    "xba": row.get("xba", ""),
                    "xslg": row.get("xslg", ""),
                    "whiff": _fmt_pct(row.get("whiff_percent", "")),
                    "chase": _fmt_pct(row.get("oz_swing_percent", "")),
                    "sprint": _fmt_1d(row.get("sprint_speed", "")),
                    "batSpd": "",
                    "year": year,
                }
            else:
                out[k] = {
                    "xera": row.get("xera", ""),
                    "whiff": _fmt_pct(row.get("whiff_percent", "")),
                    "hh": _fmt_pct(row.get("hard_hit_percent", "")),
                    "brl": _fmt_pct(row.get("barrel_batted_rate", "")),
                    "ev": _fmt_1d(row.get("exit_velocity_avg", "")),
                    "xwoba": row.get("xwoba", ""),
                    "xba": row.get("xba", ""),
                    "xslg": row.get("xslg", ""),
                    "chase": _fmt_pct(row.get("oz_swing_percent", "")),
                    "velo": _fmt_1d(row.get("ff_avg_speed", "")),
                    "gb": _fmt_pct(row.get("groundballs_percent", "")),
                    "csw": "",
                    "stuff": "",
                    "year": year,
                }
        return out
    except Exception as e:
        print(f"Savant {player_type} {year} error:", e)
        return {}


def merge_savant_extra(target: dict, url: str, csv_col: str, out_key: str, formatter=_fmt_1d):
    matched = 0
    try:
        r = requests.get(url, timeout=25, headers=UA_HEADERS)
        text = r.content.decode("utf-8-sig", errors="replace")
        if r.status_code != 200 or "," not in text[:200]:
            return 0
        reader = csv.DictReader(io.StringIO(text))
        for raw_row in reader:
            row = {k.strip(): (v or "").strip() for k, v in raw_row.items() if k}
            k = norm_name(_parse_savant_name(row))
            val = row.get(csv_col, "")
            if k in target and val:
                target[k][out_key] = formatter(val)
                matched += 1
    except Exception as e:
        print(f"Savant extra {out_key} skipped:", e)
    return matched


def merge_fangraphs_pitching(pitching: dict, year: int):
    csw_cnt = 0
    stuff_cnt = 0
    url = (
        f"https://www.fangraphs.com/api/leaders/major-league/data"
        f"?age=&pos=all&stats=pit&lg=all&season={year}&season1={year}"
        f"&ind=0&qual=0&type=8&month=0&pageitems=2000"
    )
    try:
        r = requests.get(
            url,
            timeout=25,
            headers={**UA_HEADERS, "Accept": "application/json"},
        )
        if r.status_code != 200:
            return 0, 0
        data = r.json()
        rows = data.get("data", []) if isinstance(data, dict) else []
        for row in rows:
            raw_name = row.get("PlayerName") or row.get("Name") or ""
            clean_name = re.sub(r"<[^>]+>", "", str(raw_name)).strip()
            k = norm_name(clean_name)
            if k not in pitching:
                continue
            csw_val = row.get("C+SwStr%")
            if csw_val is None:
                csw_val = row.get("CSW%")
            if csw_val is not None and str(csw_val).strip() != "":
                try:
                    num = float(csw_val)
                    if num <= 1.0:
                        num *= 100.0
                    pitching[k]["csw"] = f"{num:.1f}%"
                    csw_cnt += 1
                except Exception:
                    pass
            stuff_val = row.get("sp_stuff")
            if stuff_val is None:
                stuff_val = row.get("Stuff+")
            if stuff_val is not None and str(stuff_val).strip() != "":
                try:
                    pitching[k]["stuff"] = str(int(round(float(stuff_val))))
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


def _clean_stat(val: str) -> str:
    v = (val or "").strip()
    if v in ("—", "--", "-", "N/A", ""):
        return ""
    return v


def _extract_cbs_public_player(td, fallback_pos: str):
    long_span = td.select_one(".CellPlayerName--long")
    name = ""
    pos = ""
    team = ""
    cbs_url = ""
    first_a = (long_span.find("a") if long_span else None) or td.find("a")
    if first_a and first_a.get("href"):
        href = first_a["href"].strip()
        m_id = re.search(r"/players/(\d+)", href)
        if m_id:
            cbs_url = f"{LEAGUE_URL}/players/playerpage/{m_id.group(1)}"
        elif href.startswith("http"):
            cbs_url = href
        elif href.startswith("/"):
            cbs_url = f"https://www.cbssports.com{href}"
    if long_span:
        a = long_span.find("a")
        name = a.get_text(" ", strip=True) if a else ""
        pos_el = long_span.select_one(".CellPlayerName-position")
        team_el = long_span.select_one(".CellPlayerName-team")
        if pos_el:
            pos = pos_el.get_text(" ", strip=True)
        if team_el:
            team = team_el.get_text(" ", strip=True)
        if not name:
            raw = long_span.get_text(" ", strip=True)
            name = raw
    else:
        a = td.find("a")
        if a:
            name = a.get_text(" ", strip=True)
        else:
            name = td.get_text(" ", strip=True)
        pos_el = td.select_one(".CellPlayerName-position")
        team_el = td.select_one(".CellPlayerName-team")
        if pos_el:
            pos = pos_el.get_text(" ", strip=True)
        if team_el:
            team = team_el.get_text(" ", strip=True)

    # Clean up if position/team leaked into name text
    name = re.sub(r"\s+", " ", name).strip()
    if not pos and fallback_pos != "U":
        pos = fallback_pos
    pos = pos.replace("LF", "OF").replace("CF", "OF").replace("RF", "OF").strip()
    team = team.strip().upper()
    return name, pos, team, cbs_url


def _fetch_cbs_public_pos_table(pos: str, is_pitcher: bool):
    now = datetime.datetime.utcnow()
    proj_yr = now.year + 1 if now.month >= 10 else now.year
    # Offseason (Oct-Mar): full season projections; In-season (Apr-Sep): rest-of-season first, then season
    timeframes = ["restofseason", "season"] if 4 <= now.month <= 9 else ["season"]
    candidate_urls = []
    for tf in timeframes:
        candidate_urls.append(f"https://www.cbssports.com/fantasy/baseball/stats/{pos}/{proj_yr}/{tf}/projections/")
        candidate_urls.append(f"https://www.cbssports.com/fantasy/baseball/stats/{pos}/{proj_yr - 1}/{tf}/projections/")

    for url in candidate_urls:
        try:
            r = requests.get(url, timeout=20, headers=UA_HEADERS)
            if r.status_code != 200:
                continue
            soup = BeautifulSoup(r.text, "html.parser")
            table = soup.find("table")
            if not table:
                continue
            header_cells = table.select("thead th")
            if not header_cells:
                first_tr = table.find("tr")
                header_cells = first_tr.find_all(["th", "td"]) if first_tr else []
            col_map = {}
            for idx, th in enumerate(header_cells):
                txt = th.get_text(" ", strip=True).lower()
                if not txt:
                    continue
                short_tok = txt.split()[0]
                col_map[short_tok] = idx
                col_map[txt] = idx

            rows = table.select("tbody tr") or table.find_all("tr")[1:]
            parsed = []
            for tr in rows:
                tds = tr.find_all("td")
                if len(tds) < 6:
                    continue
                name, p_pos, mlb_team, cbs_url = _extract_cbs_public_player(tds[0], pos)
                if not name or len(name) < 3:
                    continue

                def get_col(*keys):
                    for k in keys:
                        i = col_map.get(k)
                        if i is not None and i < len(tds):
                            val = _clean_stat(tds[i].get_text(" ", strip=True))
                            if val:
                                return val
                    return ""

                fpts_raw = get_col("fpts", "fp")
                try:
                    fpts = float(fpts_raw) if fpts_raw else 0.0
                except Exception:
                    fpts = 0.0

                if is_pitcher:
                    proj = {
                        "era": get_col("era"),
                        "whip": get_col("whip"),
                        "w": get_col("w"),
                        "k": get_col("so", "k"),
                        "sv": get_col("sv", "s"),
                    }
                else:
                    proj = {
                        "ba": get_col("avg", "ba"),
                        "r": get_col("r"),
                        "hr": get_col("hr"),
                        "rbi": get_col("rbi"),
                        "sb": get_col("sb"),
                    }
                if not any(proj.values()):
                    continue
                parsed.append({
                    "name": name,
                    "pos": p_pos or (pos if pos != "U" else "DH"),
                    "page_pos": pos,
                    "team": mlb_team,
                    "is_pitcher": is_pitcher,
                    "fpts": fpts,
                    "proj": proj,
                    "cbsUrl": cbs_url,
                })
            if parsed:
                return parsed
        except Exception as e:
            print(f"CBS public projections {pos} ({url}) skipped:", e)
    return []


def fetch_cbs_public_free_agents(rostered_names: set):
    """Build live Free Agent pool with true overall CBS projected ranks (ranking all MLB players first, then excluding rostered)."""
    all_pool = {}  # (norm_name, is_pitcher) -> merged record
    positions = [
        ("C", False), ("1B", False), ("2B", False), ("3B", False),
        ("SS", False), ("OF", False), ("U", False),
        ("SP", True), ("RP", True),
    ]
    for pos, is_pitcher in positions:
        rows = _fetch_cbs_public_pos_table(pos, is_pitcher)
        for rec in rows:
            nk = norm_name(rec["name"])
            if not nk:
                continue
            key = (nk, is_pitcher)
            if key not in all_pool:
                pos_list = []
                if pos != "U":
                    pos_list.append(pos)
                elif rec["pos"]:
                    pos_list.append(rec["pos"])
                all_pool[key] = {
                    "nk": nk,
                    "name": rec["name"],
                    "positions": pos_list,
                    "team": rec["team"],
                    "is_pitcher": is_pitcher,
                    "fpts": rec["fpts"],
                    "proj": rec["proj"],
                    "cbsUrl": rec.get("cbsUrl", ""),
                }
            else:
                if pos != "U" and pos not in all_pool[key]["positions"]:
                    all_pool[key]["positions"].append(pos)
                if not all_pool[key]["team"] and rec["team"]:
                    all_pool[key]["team"] = rec["team"]
                if rec["fpts"] > all_pool[key]["fpts"]:
                    all_pool[key]["fpts"] = rec["fpts"]
                    all_pool[key]["proj"] = rec["proj"]

    # Rank ALL MLB players (rostered + FA) by projected fantasy points first so FA ranks align with overall CBS ranks
    ordered_all = sorted(all_pool.values(), key=lambda x: (-x["fpts"], x["name"]))
    free_agents = []
    fa_idx = 1
    for overall_rank, item in enumerate(ordered_all, start=1):
        if item["nk"] in rostered_names:
            continue
        pos_str = ",".join(item["positions"]) if item["positions"] else ("P" if item["is_pitcher"] else "U")
        full_pos = f"{pos_str} · {item['team']}" if item["team"] else pos_str
        free_agents.append({
            "id": f"fa_{fa_idx}",
            "name": item["name"],
            "pos": full_pos,
            "slot": "Free Agent",
            "baseSal": 0,
            "code": "FA",
            "kept": False,
            "extYears": 0,
            "projRank": str(overall_rank),
            "rost": "",
            "proj": item["proj"],
            "cbsUrl": item.get("cbsUrl", ""),
        })
        fa_idx += 1

    h_cnt = sum(1 for x in free_agents if "ba" in x["proj"])
    p_cnt = sum(1 for x in free_agents if "era" in x["proj"])
    print(f"CBS public Free Agents loaded: {len(free_agents)} total ({h_cnt} hitters, {p_cnt} pitchers)")
    return free_agents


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
                td_els = tr.find_all(["th", "td"])
                cells = [c.get_text(" ", strip=True) for c in td_els]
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
                cbs_url = ""
                if not is_pick and len(td_els) > 2:
                    a_tag = td_els[2].find("a", href=True)
                    if a_tag:
                        href = a_tag["href"].strip()
                        if href.startswith("http"):
                            cbs_url = href
                        elif href.startswith("/"):
                            cbs_url = f"{LEAGUE_URL}{href}"
                roster.append({
                    "id": pid,
                    "name": pname,
                    "cbsUrl": cbs_url,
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
        sess.headers.update({**UA_HEADERS, "Cookie": cookie})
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

    # Build Free Agent pool from public CBS Sports season/ROS projections minus all rostered players
    rostered_names = set()
    for roster in (existing.get("teamRosters") or {}).values():
        for p in roster:
            if p.get("code") != "PICK" and p.get("name"):
                rostered_names.add(norm_name(p["name"]))

    free_agents = fetch_cbs_public_free_agents(rostered_names)
    if free_agents:
        existing["freeAgents"] = free_agents

    os.makedirs(os.path.dirname(DATA_PATH), exist_ok=True)
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)
    print("Wrote", DATA_PATH)

    # Trigger GitHub Actions failure email if CBS auth failed or Savant returned empty
    if existing.get("cbsAuthWarning"):
        raise SystemExit("CBS_COOKIE expired or auth failed (previous rosters preserved).")
    if not savant.get("hitting") or not savant.get("pitching"):
        raise SystemExit("Baseball Savant returned empty hitting or pitching data.")


if __name__ == "__main__":
    main()
