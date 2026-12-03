"""
90 · Assemble the report: results/*.json -> report/index.html (one standalone file, both languages)
     and report/site/puzzle/ (one page per language for duruunalan.com, with search engine tags).

Every number quoted in the text is computed here (FACTS) and formatted for both languages,
so the prose can never drift from the data behind the charts.
"""
import datetime
import hashlib
import json
import math
import os
import re
import statistics
from html import escape
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)


def load(name):
    with open(f"results/{name}.json", encoding="utf-8") as f:
        return json.load(f)


dif, gate, mkt, top, words, labels = (load(n) for n in ("difficulty", "gate", "market", "topics", "words", "topic_labels"))
plogis = lambda x: 1 / (1 + math.exp(-x))


# ── formatting ───────────────────────────────────────────────────────────────────────────
def num(x, dec=0, lang="en"):
    s = f"{abs(x):,.{dec}f}"
    if lang == "tr":
        s = s.replace(",", "§").replace(".", ",").replace("§", ".")
    return ("−" if x < 0 else "") + s


def both(fn):
    return {"en": fn("en"), "tr": fn("tr")}


def f_num(x, dec=0):
    return both(lambda L: num(x, dec, L))


def f_pct(x, dec=1):
    return both(lambda L: f"{num(x * 100, dec, L)}%" if L == "en" else f"%{num(x * 100, dec, L)}")


def f_pp(x, dec=2, sign=True):
    def go(L):
        s = num(abs(x) * 100, dec, L)
        pre = ("+" if x > 0 else "−" if x < 0 else "") if sign else ("−" if x < 0 else "")
        return f"{pre}{s} pp" if L == "en" else f"{pre}{s} puan"
    return both(go)


def f_ci_pp(lo, hi, dec=2):
    def go(L):
        a = ("−" if lo < 0 else "+") + num(abs(lo) * 100, dec, L)
        b = ("−" if hi < 0 else "+") + num(abs(hi) * 100, dec, L)
        return f"{a} to {b} pp" if L == "en" else f"{a} ile {b} puan arası"
    return both(go)


def f_stars(x, dec=1):
    return both(lambda L: f"{num(x, dec, L)}★")


def f_p(p):
    def go(L):
        if p < 0.001:
            return "p < 0.001" if L == "en" else "p < 0,001"
        return f"p = {num(p, 3 if p < 0.01 else 2, L)}"
    return both(go)


def f_times(x, dec=1):
    return both(lambda L: f"{num(x, dec, L)}×")


def f_hours(x):
    return both(lambda L: f"{num(x, 0, L)} h" if L == "en" else f"{num(x, 0, L)} saat")


def f_signed(x, dec=0):
    return both(lambda L: ("+" if x > 0 else "") + num(x, dec, L))


def f_range(lo, hi, dec=2):
    # no dash characters in prose: "0.56 to 0.65" / "0,56 ile 0,65"
    return both(lambda L: f"{num(lo, dec, L)} {'to' if L == 'en' else 'ile'} {num(hi, dec, L)}")


# ── difficulty ───────────────────────────────────────────────────────────────────────────
levels = dif["levels"]
b_med = statistics.median(x["b"] for x in levels)
L = {x["level"]: x for x in levels}
hardest = min(levels, key=lambda x: x["p50"])
lives = {int(x["skill_percentile"]): x for x in dif["lives"]}
sel = []
for s in dif["selection"]:
    sel.append({"band": s["band"], "players": s["players"],
                "p": plogis(b_med + s["mean_skill"]),
                "lo": plogis(b_med + s["mean_skill"] - 1.96 * s["se"]),
                "hi": plogis(b_med + s["mean_skill"] + 1.96 * s["se"])})
late = [x for x in levels if x["level"] >= 8]
max_over = max(late, key=lambda x: x["p_naive"] / x["p50"])

# ── gate ─────────────────────────────────────────────────────────────────────────────────
E = gate["effects"]
fp = gate["fingerprint_exposed"]
wf = gate["waterfall_d7"]
strata = {s["could_reach_gate"]: s for s in gate["srm"]["by_stratum"]}
# the gate's fingerprint: round bands where gate 30 clearly holds more stoppers (95% CI excludes 0)
pile = [i for i, (dv, ci) in enumerate(zip(fp["diff_per_1000"], fp["ci95"])) if dv - ci > 0]
pile_lo = int(fp["bins"][pile[0]].split("-")[0])
pile_hi = int(fp["bins"][pile[-1]].split("-")[1])
eng = gate["engagement"]

# ── market ───────────────────────────────────────────────────────────────────────────────
tot = mkt["totals"]
lead = mkt["leaderboard"]
dream = next(x for x in lead if x["studio"] == "Dream Games")
rm = next(h for h in mkt["heat"] if h["game"] == "Royal Match")
rm_present = [r for r in rm["ranks"].values() if r is not None]
REGIONS = [("americas", ["us", "ca", "mx", "br", "ar", "cl", "co"]),
           ("europe", ["gb", "ie", "de", "at", "ch", "fr", "be", "nl", "it", "es", "pt", "se", "no", "dk", "fi",
                       "pl", "cz", "hu", "ro", "gr", "tr"]),
           ("mea", ["il", "sa", "ae", "eg", "za"]),
           ("apac", ["jp", "kr", "tw", "hk", "cn", "sg", "my", "th", "id", "ph", "vn", "in", "au", "nz"])]

# ── reviews ──────────────────────────────────────────────────────────────────────────────
life = {x["game"]: x for x in mkt["lifetime"]}
games_rev = {x["game"]: x for x in top["games"]}
dumbbell = sorted([{"game": gname, "lifetime": life[gname]["avg_rating"], "ratings": life[gname]["rating_count"],
                    "written": games_rev[gname]["mean_rating"], "n": games_rev[gname]["n"],
                    "low_share": games_rev[gname]["low_share"]} for gname in games_rev], key=lambda r: r["written"])
names_en, names_tr = labels["names"], labels["names_tr"]
stars = sorted([{"topic": s["topic"], "en": names_en[s["topic"]], "tr": names_tr[s["topic"]],
                 "est": s["expected_stars"], "lo": s["lo"], "hi": s["hi"]} for s in words["stars"]], key=lambda r: r["est"])
star = {s["topic"]: s for s in stars}
tids = [f"t{i}" for i in range(top["k"])]
prev = {r["game"]: {t: r[t] for t in tids} for r in top["prevalence_by_game"]}
prevalence = {"games": [r["game"] for r in dumbbell][::-1], "topics": [s["topic"] for s in stars], "share": prev,
              "names": {t: {"en": names_en[t], "tr": names_tr[t]} for t in tids}}
low_words = [{"term": x["term"], "z": x["z"], "n": x["n"]} for x in words["low_words"][:15]]
high_words = [{"term": x["term"], "z": x["z"], "n": x["n"]} for x in words["high_words"][:15]]
sig = {}
for x in words["game_words"]:
    sig.setdefault(x["group"], []).append({"term": x["term"], "z": x["z"], "n": x["n"]})
zword = {x["term"]: x["z"] for x in words["high_words"] + words["low_words"]}
ads_rk = prev["Royal Kingdom"]["t0"] + prev["Royal Kingdom"]["t6"]
written_range = (min(r["written"] for r in dumbbell), max(r["written"] for r in dumbbell))
life_range = (min(r["lifetime"] for r in dumbbell), max(r["lifetime"] for r in dumbbell))
written_all = sum(r["written"] * r["n"] for r in dumbbell) / sum(r["n"] for r in dumbbell)
pay_top = max(prev, key=lambda gname: prev[gname]["t4"])
k_sel = {s["k"]: s for s in top["selection"]}

# raw collection counts come from the database, not from memory
try:
    import duckdb
    _con = duckdb.connect("data/processed/puzzle.duckdb", read_only=True)
    n_reviews_raw = _con.execute("SELECT count(*) FROM reviews").fetchone()[0]
    n_chart_rows = _con.execute("SELECT count(*) FROM charts").fetchone()[0]
    _con.close()
except Exception:  # the report can still be rebuilt from results/ alone
    n_reviews_raw = sum(1 for _ in open("data/raw/appstore/reviews.jsonl", encoding="utf-8"))
    n_chart_rows = sum(1 for _ in open("data/raw/appstore/charts.jsonl", encoding="utf-8"))
MONTHS_TR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
MONTHS_EN = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
             "December"]
cy, cm, cd = map(int, mkt["collected_at"][:10].split("-"))

FACTS = {
    # hero
    "robust": f_pp(gate["robust_itt_d7"]["estimate"]),
    "naive": f_pp(E["d7"]["all"]["diff"]),
    "skill_ratio": f_times(1 / L[15]["p10"] / (1 / L[15]["p90"])),
    "pay_stars": f_stars(star["t4"]["est"]),
    "hard_stars": f_stars(star["t1"]["est"]),
    "ads_stars": f_stars(star["t6"]["est"]),
    "relax_stars": f_stars(star["t3"]["est"]),
    "dream_top10": f_num(dream["top10"]),
    "stores": f_num(mkt["stores"]),
    "collected": both(lambda L_: f"{cd} {(MONTHS_EN if L_ == 'en' else MONTHS_TR)[cm - 1]} {cy}"),
    "chart_rows": f_num(n_chart_rows),
    # market
    "slots": f_num(tot["slots"]),
    "puzzle_share": f_pct(tot["puzzle_top100"] / tot["slots"]),
    "puzzle_top10_share": f_pct(tot["puzzle_top10"] / tot["top10_slots"]),
    "tr_share": f_pct(tot["turkish_top100"] / tot["slots"]),
    "tr_slots": f_num(tot["turkish_top100"]),
    "tr_puzzle_share": f_pct(tot["turkish_puzzle_top100"] / tot["turkish_top100"], 0),
    "tr_top10": f_num(tot["turkish_top10"]),
    "top10_slots": f_num(tot["top10_slots"]),
    "dream_top10_of_tr": f_num(dream["top10"]),
    "rm_top10": f_num(sum(r <= 10 for r in rm_present)),
    "rm_present": f_num(len(rm_present)),
    "rm_median": f_num(statistics.median(rm_present)),
    "century_top10": f_num(lead[0]["top10"]),
    "supercell_top10": f_num(lead[1]["top10"]),
    # difficulty
    "cc_rows": f_num(dif["data"]["rows"]),
    "cc_players": f_num(dif["data"]["players"]),
    "cc_attempts": f_num(dif["data"]["attempts"]),
    "cc_bad": f_num(dif["data"]["qc"]["wins_exceed_attempts"]),
    "cc_empty": f_num(dif["data"]["qc"]["empty_row"]),
    "sigma": f_num(dif["sigma"]["estimate"], 2),
    "sigma_ci": f_range(*dif["sigma"]["ci"]),
    "aic_gain": f_num(dif["models"][0]["aic"] - dif["models"][2]["aic"]),
    "dispersion": f_num(dif["models"][2]["dispersion"], 2),
    "disp0": f_num(dif["models"][0]["dispersion"], 2),
    "cc_used": f_num(dif["data"]["rows_used"]),
    "tmb_diff": f_num(dif["glmmtmb_check"]["max_abs_diff_level_logit"], 5),
    "rank_corr_min": f_num(min(s["rank_corr"] for s in dif["sensitivity"]), 3),
    "hard_level": f_num(hardest["level"]),
    "hard_p50": f_pct(hardest["p50"]),
    "hard_tries50": f_num(1 / hardest["p50"]),
    "hard_tries10": f_num(1 / hardest["p10"]),
    "hard_tries90": f_num(1 / hardest["p90"]),
    "naive_over": f_pct(max_over["p_naive"] / max_over["p50"] - 1, 0),
    "naive_over_level": f_num(max_over["level"]),
    "sel_low": f_pct(sel[0]["p"]),
    "sel_last": f_pct(sel[-1]["p"]),
    "sel_low_band": f_range(*map(int, sel[0]["band"].split("-")), dec=0),
    "tries_med": f_num(lives[50]["tries_median"]),
    "wait_med": f_hours(lives[50]["wait_h_median"]),
    "tries_p10": f_num(lives[10]["tries_median"]),
    "wait_p10": f_hours(lives[10]["wait_h_median"]),
    "wait_p10_days": f_num(lives[10]["wait_h_median"] / 24, 1),
    "tries_p90": f_num(lives[90]["tries_median"]),
    "wait_p90": f_hours(lives[90]["wait_h_median"]),
    # gate
    "ck_players": f_num(gate["n"]["gate_30"] + gate["n"]["gate_40"]),
    "ck_n30": f_num(gate["n"]["gate_30"]),
    "ck_n40": f_num(gate["n"]["gate_40"]),
    "srm_gap": f_num(gate["srm"]["gap"]),
    "srm_p": f_p(gate["srm"]["chi2_p"]),
    "srm_gap_never": f_num(strata[False]["gap"]),
    "srm_p_never": f_p(strata[False]["binom_p"]),
    "srm_gap_reach": f_num(strata[True]["gap"]),
    "srm_gap_reach_abs": f_num(abs(strata[True]["gap"])),
    "srm_p_reach": f_p(strata[True]["binom_p"]),
    "d7_30": f_pct(E["d7"]["all"]["p_control"]),
    "d7_40": f_pct(E["d7"]["all"]["p_treatment"]),
    "naive_p": f_p(E["d7"]["all"]["p_value"]),
    "naive_ci": f_ci_pp(*E["d7"]["all"]["ci"]),
    "exposed": f_pp(E["d7"]["exposed"]["diff"]),
    "exposed_ci": f_ci_pp(*E["d7"]["exposed"]["ci"]),
    "exposed_prob": f_pct(E["d7"]["exposed"]["prob_gate30_better"], 0),
    "placebo": f_pp(E["d7"]["placebo"]["diff"]),
    "placebo_ci": f_ci_pp(*E["d7"]["placebo"]["ci"]),
    "robust_ci": f_ci_pp(*gate["robust_itt_d7"]["ci"]),
    "robust_p": f_p(gate["robust_itt_d7"]["p_value_bootstrap"]),
    "exposed_share": f_pct(gate["robust_itt_d7"]["exposed_share"], 0),
    "composition": f_pp(-wf["composition"]),
    "placebo_noise": f_pp(-wf["placebo_noise"]),
    "kept_share": f_pct(wf["robust"] / wf["naive"], 0),
    "composition_share": f_pct(wf["composition"] / wf["naive"], 0),
    # prose has no minus signs: removed amounts are given as sizes, with the direction in words
    "composition_abs": f_pp(wf["composition"], sign=False),
    "placebo_noise_abs": f_pp(wf["placebo_noise"], sign=False),
    "placebo_share": f_pct(wf["placebo_noise"] / wf["naive"], 0),
    "d1_exposed_abs": f_pp(abs(E["d1"]["exposed"]["diff"]), sign=False),
    "per100k_hi": f_num(gate["per_100k_installs"]["d7_players_lost_robust_ci"][1]),
    "worst_lo": f_pp(gate["worst_case_d7"]["lower"]),
    "per100k_naive": f_num(gate["per_100k_installs"]["d7_players_lost_naive"]),
    "per100k_robust": f_num(gate["per_100k_installs"]["d7_players_lost_robust"]),
    "per100k_ci": f_range(*gate["per_100k_installs"]["d7_players_lost_robust_ci"], dec=0),
    "rerun_installs": f_num(round(gate["rerun"]["installs_total"], -3)),
    "rerun_x": f_times(gate["rerun"]["vs_original"]),
    "rerun_k": f_num(gate["rerun"]["vs_original"], 1),
    "mde_d7": f_pp(gate["power"]["mde_d7_all"], 2, sign=False),
    "mde_d1": f_pp(gate["power"]["mde_d1_all"], 2, sign=False),
    "d1_naive": f_pp(E["d1"]["all"]["diff"]),
    "d1_exposed": f_pp(E["d1"]["exposed"]["diff"]),
    "pile_lo": f_num(pile_lo),
    "pile_hi": f_num(pile_hi),
    "pile_total": f_num(sum(fp["diff_per_1000"][i] for i in pile)),
    "pile_a": f_signed(fp["diff_per_1000"][pile[0]]),
    "pile_b": f_signed(fp["diff_per_1000"][pile[-1]]),
    "outlier": f_num(eng["max"]["gate_30"]),
    "mean_wo30": f_num(eng["mean_without_top_outlier"]["gate_30"], 1),
    "mean_wo40": f_num(eng["mean_without_top_outlier"]["gate_40"], 1),
    "mde_d7_exposed": f_pp(gate["power"]["mde_d7_exposed"], 2, sign=False),
    "d7_30_exp": f_pct(E["d7"]["exposed"]["p_control"]),
    "d7_40_exp": f_pct(E["d7"]["exposed"]["p_treatment"]),
    # reviews
    "rev_total": f_num(n_reviews_raw),
    "rev_since": both(lambda L_: "3 Dec 2025" if L_ == "en" else "3 Aralık 2025"),
    "written_all": f_stars(written_all),
    "pay_top_game": both(lambda L_: pay_top),
    "pay_top": f_pct(prev[pay_top]["t4"], 0),
    "polr_n": f_num(words["n_reviews_model"]),
    "k_stab": f_num(k_sel[top["k"]]["stability"], 2),
    "k_npmi": f_num(k_sel[top["k"]]["npmi"], 3),
    "rev_12m": f_num(sum(top["languages"].values())),
    "rev_en": f_num(top["n_reviews"]),
    "rev_fr": f_num(top["languages"].get("fr", 0) + top["languages"].get("es", 0)),
    "k": f_num(top["k"]),
    "written_lo": f_stars(written_range[0]),
    "written_hi": f_stars(written_range[1]),
    "life_lo": f_stars(life_range[0], 2),
    "life_hi": f_stars(life_range[1], 2),
    "rk_ads": f_pct(ads_rk, 0),
    "z_challenging": f_num(zword.get("challenging", 0), 1),
    "z_impossible": f_num(zword.get("impossible", 0), 1),
}

DATA = {
    "market": {"leaderboard": lead[:12], "heat": mkt["heat"], "regions": REGIONS, "stores": mkt["store_names"],
               "collected": mkt["collected_at"][:10]},
    "difficulty": {"levels": [{k: x[k] for k in ("level", "p50", "p50_lo", "p50_hi", "p10", "p90", "p_naive", "players", "attempts")}
                              for x in levels],
                   "selection": sel,
                   "models": dif["models"],
                   "lives": [{"pct": int(x["skill_percentile"]), "tries": x["tries_median"], "wait": x["wait_h_median"],
                              "wait90": x["wait_h_p90"], "total": x["total_h_median"]} for x in dif["lives"]]},
    "gate": {"strata": [{"key": "never", "gap": strata[False]["gap"], "p": strata[False]["binom_p"],
                         "n30": strata[False]["n_gate30"], "n40": strata[False]["n_gate40"]},
                        {"key": "reach", "gap": strata[True]["gap"], "p": strata[True]["binom_p"],
                         "n30": strata[True]["n_gate30"], "n40": strata[True]["n_gate40"]}],
             "fingerprint": fp,
             "forest": [{"key": "all", "est": E["d7"]["all"]["diff"], "lo": E["d7"]["all"]["ci"][0], "hi": E["d7"]["all"]["ci"][1], "n": E["d7"]["all"]["n_control"] + E["d7"]["all"]["n_treatment"]},
                        {"key": "placebo", "est": E["d7"]["placebo"]["diff"], "lo": E["d7"]["placebo"]["ci"][0], "hi": E["d7"]["placebo"]["ci"][1], "n": E["d7"]["placebo"]["n_control"] + E["d7"]["placebo"]["n_treatment"]},
                        {"key": "exposed", "est": E["d7"]["exposed"]["diff"], "lo": E["d7"]["exposed"]["ci"][0], "hi": E["d7"]["exposed"]["ci"][1], "n": E["d7"]["exposed"]["n_control"] + E["d7"]["exposed"]["n_treatment"]},
                        {"key": "robust", "est": gate["robust_itt_d7"]["estimate"], "lo": gate["robust_itt_d7"]["ci"][0], "hi": gate["robust_itt_d7"]["ci"][1], "n": gate["n"]["gate_30"] + gate["n"]["gate_40"]}],
             "waterfall": wf,
             "power": gate["power"]},
    "reviews": {"dumbbell": dumbbell, "stars": stars, "prevalence": prevalence, "low": low_words, "high": high_words,
                "signatures": sig, "k": top["k"], "selection": top["selection"],
                "terms": {f"t{tp['id']}": tp["terms"][:8] for tp in top["topics"]},
                "written_all": written_all},
}

tpl = open("report/template.html", encoding="utf-8").read()
def js(obj):  # JSON inside <script>: "</" must not close the tag
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


# ── pages and search engine tags ────────────────────────────────────────────────────────────
#   report/index.html          one standalone file, both languages, switched in place
#   report/site/puzzle/        English page for https://duruunalan.com/puzzle/
#   report/site/puzzle/tr/     Turkish page for https://duruunalan.com/puzzle/tr/
# A site page holds only its own language: its own title, description and canonical address,
# hreflang links to the other page, and every number already written into the HTML,
# so search engines and link previews read the full text without running JavaScript.
SITE, BASE = "https://duruunalan.com", "/puzzle/"
URL = {"en": SITE + BASE, "tr": SITE + BASE + "tr/"}
HOME = {"en": SITE + "/", "tr": SITE + "/tr"}
XLSX = SITE + BASE + "puzzle_game_data.xlsx"
OG = {L_: f"{SITE}{BASE}og_{L_}.png" for L_ in ("en", "tr")}
PUBLISHED, MODIFIED = "2026-12-03", datetime.date.today().isoformat()
SOURCES = ["https://www.openml.org/search?type=data&id=43471",
           "https://github.com/robguilarr/ab_testing_cookie_cats",
           "https://performance-partners.apple.com/search-api"]
fx = lambda k, L_: FACTS[k][L_]
META = {
    "en": {
        "title": "Puzzle game data study: A/B test, difficulty, reviews",
        "headline": "Players forgive a hard level. They punish pressure to pay.",
        "description": (f"A data study of mobile puzzle games in Python, SQL and R: a Candy Crush skill model, "
                        f"a new look at the Cookie Cats A/B test and {fx('rev_en', 'en')} App Store reviews."),
        "image_alt": "Puzzle game data study by Duru Ünalan: players forgive a hard level and punish pressure to pay.",
        "keywords": "mobile games, puzzle games, game analytics, A/B testing, player retention, level difficulty, "
                    "App Store reviews, Candy Crush, Cookie Cats, Python, R, SQL",
        "crumb": "Puzzle game data study", "locale": "en_US", "nav": "Language",
        "data_name": "Puzzle game data study: cleaned data",
        "data_desc": (f"Cleaned data behind the puzzle game data study by Duru Ünalan. It holds App Store top grossing "
                      f"and puzzle charts from {fx('stores', 'en')} countries ({fx('chart_rows', 'en')} ranked rows), "
                      f"Candy Crush Saga level data ({fx('cc_rows', 'en')} rows), the Cookie Cats A/B test "
                      f"({fx('ck_players', 'en')} players) and the metadata of {fx('rev_total', 'en')} App Store reviews, "
                      f"without review text. A README sheet lists the sources, their terms and each cleaning step."),
    },
    "tr": {
        "title": "Bulmaca oyunu veri çalışması: A/B testi, zorluk, yorumlar",
        "headline": "Oyuncu zor seviyeyi affediyor, ödeme baskısını affetmiyor.",
        "description": (f"Python, SQL ve R ile mobil bulmaca oyunları üzerine bir veri çalışması: Candy Crush beceri "
                        f"modeli, Cookie Cats A/B testinin yeni analizi ve {fx('rev_en', 'tr')} App Store yorumu."),
        "image_alt": "Duru Ünalan'ın bulmaca oyunu veri çalışması: oyuncu zor seviyeyi affediyor, ödeme baskısını affetmiyor.",
        "keywords": "mobil oyun, bulmaca oyunları, oyun analitiği, A/B testi, oyuncu elde tutma, seviye zorluğu, "
                    "App Store yorumları, Candy Crush, Cookie Cats, Python, R, SQL",
        "crumb": "Bulmaca oyunu veri çalışması", "locale": "tr_TR", "nav": "Dil",
        "data_name": "Bulmaca oyunu veri çalışması: temizlenmiş veri",
        "data_desc": (f"Duru Ünalan'ın bulmaca oyunu veri çalışmasının temizlenmiş verisi. İçinde {fx('stores', 'tr')} "
                      f"ülkenin App Store hasılat ve bulmaca listeleri ({fx('chart_rows', 'tr')} sıralı satır), Candy Crush "
                      f"Saga seviye verisi ({fx('cc_rows', 'tr')} satır), Cookie Cats A/B testi ({fx('ck_players', 'tr')} "
                      f"oyuncu) ve yorum metni olmadan {fx('rev_total', 'tr')} App Store yorumunun bilgileri var. README "
                      f"sayfası kaynakları, kullanım koşullarını ve her temizlik adımını listeliyor."),
    },
}


def structured_data(L_):
    m, other = META[L_], "tr" if L_ == "en" else "en"
    person = {"@type": "Person", "name": "Duru Ünalan", "url": SITE + "/"}
    article = {
        "@type": "Article", "@id": URL[L_] + "#article", "url": URL[L_], "mainEntityOfPage": URL[L_],
        "headline": m["headline"], "name": m["title"], "description": m["description"], "keywords": m["keywords"],
        "inLanguage": L_, "datePublished": PUBLISHED, "dateModified": MODIFIED,
        "image": {"@type": "ImageObject", "url": OG[L_], "width": 1200, "height": 630},
        "author": person, "publisher": person,
        "isPartOf": {"@type": "WebSite", "name": "Duru Ünalan", "url": SITE + "/"},
        "isBasedOn": SOURCES,
        ("workTranslation" if L_ == "en" else "translationOfWork"): {"@id": URL[other] + "#article"},
    }
    dataset = {
        "@type": "Dataset", "@id": URL[L_] + "#data", "url": URL[L_], "name": m["data_name"],
        "description": m["data_desc"], "keywords": m["keywords"], "inLanguage": L_, "creator": person,
        "dateModified": MODIFIED, "isAccessibleForFree": True, "isBasedOn": SOURCES,
        "distribution": [{"@type": "DataDownload", "contentUrl": XLSX,
                          "encodingFormat": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}],
    }
    crumbs = {"@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Duru Ünalan", "item": HOME[L_]},
        {"@type": "ListItem", "position": 2, "name": m["crumb"], "item": URL[L_]}]}
    return {"@context": "https://schema.org", "@graph": [article, dataset, crumbs]}


def head(L_):
    m, other, a = META[L_], "tr" if L_ == "en" else "en", lambda s: escape(s, quote=False).replace('"', "&quot;")
    return "\n".join([
        f"<title>{a(m['title'])}</title>",
        f'<meta name="description" content="{a(m["description"])}">',
        '<meta name="author" content="Duru Ünalan">',
        '<meta name="robots" content="index, follow, max-image-preview:large, max-snippet:-1">',
        '<meta name="theme-color" content="#2a1320">',
        f'<link rel="canonical" href="{URL[L_]}">',
        f'<link rel="alternate" hreflang="en" href="{URL["en"]}">',
        f'<link rel="alternate" hreflang="tr" href="{URL["tr"]}">',
        f'<link rel="alternate" hreflang="x-default" href="{URL["en"]}">',
        f'<link rel="icon" href="{SITE}/favicon.ico" sizes="any">',
        f'<link rel="apple-touch-icon" href="{SITE}/apple-touch-icon.png">',
        '<meta property="og:type" content="article">',
        '<meta property="og:site_name" content="Duru Ünalan">',
        f'<meta property="og:title" content="{a(m["headline"])}">',
        f'<meta property="og:description" content="{a(m["description"])}">',
        f'<meta property="og:url" content="{URL[L_]}">',
        f'<meta property="og:image" content="{OG[L_]}?v=1">',
        '<meta property="og:image:width" content="1200">',
        '<meta property="og:image:height" content="630">',
        f'<meta property="og:image:alt" content="{a(m["image_alt"])}">',
        f'<meta property="og:locale" content="{m["locale"]}">',
        f'<meta property="og:locale:alternate" content="{META[other]["locale"]}">',
        f'<meta property="article:published_time" content="{PUBLISHED}">',
        f'<meta property="article:modified_time" content="{MODIFIED}">',
        f'<meta property="article:author" content="{SITE}/">',
        '<meta name="twitter:card" content="summary_large_image">',
        f'<meta name="twitter:title" content="{a(m["headline"])}">',
        f'<meta name="twitter:description" content="{a(m["description"])}">',
        f'<meta name="twitter:image" content="{OG[L_]}?v=1">',
        f'<meta name="twitter:image:alt" content="{a(m["image_alt"])}">',
        f'<script type="application/ld+json">{js(structured_data(L_))}</script>',
    ])


VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}


class _Walk(HTMLParser):
    """Every element with its offsets and the lang attributes above it. Script and style stay raw text."""

    def __init__(self, src):
        super().__init__(convert_charrefs=False)
        self.src, self.stack, self.out = src, [], []
        self.nl = [0] + [i + 1 for i, ch in enumerate(src) if ch == "\n"]

    def _at(self):
        line, col = self.getpos()
        return self.nl[line - 1] + col

    def handle_starttag(self, tag, attrs):
        if tag not in VOID:
            at = self._at()
            self.stack.append((tag, dict(attrs), at, at + len(self.get_starttag_text())))

    def handle_endtag(self, tag):
        if tag in VOID:
            return
        assert self.stack and self.stack[-1][0] == tag, f"unbalanced </{tag}> near line {self.getpos()[0]}"
        t, attrs, start, inner = self.stack.pop()
        at = self._at()
        self.out.append({"attrs": attrs, "tag": t, "start": start, "inner": inner, "close": at,
                         "end": self.src.index(">", at) + 1, "above": [s[1].get("lang") for s in self.stack]})


def elements(src):
    w = _Walk(src)
    w.feed(src)
    w.close()
    assert not w.stack, f"unclosed elements: {[s[0] for s in w.stack][:5]}"
    return w.out


def strip_lang(src, drop):
    """Remove every element in language `drop` with all it contains, and the line it leaves empty."""
    cut = sorted((e["start"], e["end"]) for e in elements(src) if e["attrs"].get("lang") == drop and e["tag"] != "html")
    out, pos = [], 0
    for a, b in cut:
        if a < pos:  # inside a part already removed
            continue
        ls, le = src.rfind("\n", 0, a) + 1, src.find("\n", b)
        le = len(src) if le < 0 else le
        if not src[ls:a].strip() and not src[b:le].strip():
            a, b = ls, min(le + 1, len(src))
        out.append(src[pos:a])
        pos = b
    out.append(src[pos:])
    return "".join(out)


def prefill(src, page_lang):
    """Write each fact into its empty element, in the language of the nearest lang attribute."""
    edits = []
    for e in elements(src):
        k = e["attrs"].get("data-f")
        if not k or src[e["inner"]:e["close"]].strip():
            continue
        assert k in FACTS, f"missing fact {k}"
        L_ = next((x for x in [e["attrs"].get("lang")] + e["above"][::-1] if x), page_lang)
        edits.append((e["inner"], escape(FACTS[k]["tr" if L_.startswith("tr") else "en"], quote=False)))
    for at, text in sorted(edits, reverse=True):
        src = src[:at] + text + src[at:]
    return src


LANG_BUTTONS = ('    <div class="langs" role="group" aria-label="Language">\n'
                '      <button type="button" data-setlang="en" aria-pressed="true" title="English">EN</button>\n'
                '      <button type="button" data-setlang="tr" aria-pressed="false" title="Türkçe">TR</button>\n'
                '    </div>')


def lang_links(L_):
    cur = lambda x: ' aria-current="page"' if x == L_ else ""
    return (f'    <nav class="langs" aria-label="{META[L_]["nav"]}">\n'
            f'      <a href="{BASE}" hreflang="en" title="English"{cur("en")}>EN</a>\n'
            f'      <a href="{BASE}tr/" hreflang="tr" title="Türkçe"{cur("tr")}>TR</a>\n'
            '    </nav>')


html = tpl.replace("/*__DATA__*/", "window.DATA = " + js(DATA) + ";\n" + "window.FACTS = " + js(FACTS) + ";\n"
                   + "window.META = " + js({L_: {"title": META[L_]["title"]} for L_ in META}) + ";")
assert "/*__DATA__*/" not in html, "template placeholder missing"
assert html.count("<!--__HEAD__-->") == 1 and html.count(LANG_BUTTONS) == 1, "head or language placeholder missing"


SCRIPT = re.compile(r"<script>(.*?)</script>", re.S)
SITE_JS = {}  # file name -> code, shared by both language pages


def externalize(h):
    """The site's Content Security Policy runs no inline script, so the site pages load theirs from two files."""
    found = SCRIPT.findall(h)
    assert len(found) == 3, f"expected 3 inline scripts (data, table labels, app), found {len(found)}"
    parts = {"report_head.js": found[0].strip() + "\n" + found[1].strip() + "\n", "report.js": found[2].strip() + "\n"}
    for name, code in parts.items():
        assert SITE_JS.setdefault(name, code) == code, f"{name} differs between the language pages"
    tag = lambda name: f'<script src="{BASE}{name}?v={hashlib.sha256(parts[name].encode()).hexdigest()[:10]}"></script>'
    tags = iter([tag("report_head.js"), "", tag("report.js")])
    return SCRIPT.sub(lambda m: next(tags), h)


def page(L_, site):
    h = html.replace("<!--__HEAD__-->", head(L_))
    if site:
        h = h.replace('<html lang="en" data-lang="en">', f'<html lang="{L_}" data-lang="{L_}" data-page="{L_}">')
        h = strip_lang(h, "tr" if L_ == "en" else "en").replace(LANG_BUTTONS, lang_links(L_))
        if L_ == "tr":
            h = h.replace('<nav class="toc" aria-label="Sections">', '<nav class="toc" aria-label="Bölümler">')
        h = externalize(h)
    else:
        # the standalone file is viewed in a sandboxed frame that refuses downloads a page starts;
        # a plain link opens outside the page, where the file downloads from the site
        assert h.count(f'href="{XLSX}" download>') == 3
        h = h.replace(f'href="{XLSX}" download>', f'href="{XLSX}">')
    return prefill(h, L_)


pages = {"report/index.html": page("en", False),
         "report/site/puzzle/index.html": page("en", True),
         "report/site/puzzle/tr/index.html": page("tr", True)}
pages.update({f"report/site/puzzle/{name}": code for name, code in SITE_JS.items()})
for path, h in pages.items():
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(h)
    print(f"{path} written ({len(h) / 1024:.0f} KB)")
print(f"{len(FACTS)} facts")
for k in ("robust", "naive", "skill_ratio", "pay_stars", "hard_stars", "ads_stars", "dream_top10", "tr_share", "tr_puzzle_share",
          "naive_over", "naive_over_level", "sel_low", "sel_last", "pile_lo", "pile_hi", "pile_total", "pile_a", "pile_b",
          "rm_top10", "rm_present", "rk_ads", "pay_top_game", "pay_top", "kept_share", "composition_share", "z_challenging",
          "z_impossible", "written_lo", "written_hi", "written_all", "life_lo", "life_hi", "sigma_ci", "per100k_ci",
          "rev_total", "mean_wo30", "mean_wo40", "tmb_diff", "rank_corr_min", "k_stab",
          "composition_abs", "placebo_noise_abs", "placebo_share", "d1_exposed_abs", "per100k_hi"):
    print(f"  {k:>18}: {FACTS[k]['en']}  |  {FACTS[k]['tr']}")
