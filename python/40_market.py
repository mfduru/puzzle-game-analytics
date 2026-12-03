"""
40 · Market snapshot: who earns the most on the App Store today? (top-grossing games, 47 storefronts)

A puzzle game is identified exactly: any puzzle title in the overall top 100 must also appear in the
puzzle-genre top 100 of the same store (its rank among puzzle games can only be better).
"""
import json
import os

import duckdb
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)

GAMES = {1482155847: "Royal Match", 1606549505: "Royal Kingdom", 553834731: "Candy Crush Saga",
         850417475: "Candy Crush Soda", 1176027022: "Toon Blast", 6449094229: "Match Factory!",
         1105855019: "Gardenscapes", 1195621598: "Homescapes"}
STUDIO = {1482155847: "Dream Games", 1606549505: "Dream Games", 553834731: "King", 850417475: "King",
          1176027022: "Peak", 6449094229: "Peak", 1105855019: "Playrix", 1195621598: "Playrix"}
# Studios headquartered in Türkiye (several are owned by foreign groups: Peak, Gram and Rollic by Zynga/Take-Two)
TURKISH = ["Dream Games", "Peak Games", "Gram Games", "Rollic Games", "Agave Games", "Good Job Games",
           "Grand Games A.Ş.", "Loop Games Oyun Teknolojileri Anonim Sirketi",
           "Panteon Yazilim Oyun Egitim Teknolojileri ve Hizmetleri Sanayi Ticaret Anonim Sirketi",
           "FUGO BILISIM TEKNOLOJILERI VE YAZILIM TICARET ANONIM SIRKETI",
           "Faze Games Oyun ve Yazilim Anonim Sirketi", "Loom Games Oyun Yazilim ve Pazarlama Anonim Sirketi",
           "ROOFTOP GAMES OYUN TEKNOLOJILERI ANONIM SIRKETI", "Velo Oyun Yazılım ve Pazarlama Anonim Şirketi"]
SHORT = {"Loop Games Oyun Teknolojileri Anonim Sirketi": "Loop Games",
         "Panteon Yazilim Oyun Egitim Teknolojileri ve Hizmetleri Sanayi Ticaret Anonim Sirketi": "Panteon",
         "FUGO BILISIM TEKNOLOJILERI VE YAZILIM TICARET ANONIM SIRKETI": "Fugo",
         "Faze Games Oyun ve Yazilim Anonim Sirketi": "Faze Games",
         "Loom Games Oyun Yazilim ve Pazarlama Anonim Sirketi": "Loom Games",
         "ROOFTOP GAMES OYUN TEKNOLOJILERI ANONIM SIRKETI": "Rooftop Games",
         "Velo Oyun Yazılım ve Pazarlama Anonim Şirketi": "Velo", "Grand Games A.Ş.": "Grand Games",
         "Century Games Pte. Ltd.": "Century Games", "Microfun Limited": "Microfun",
         "Roblox Corporation": "Roblox", "Tencent Mobile International Limited": "Tencent",
         "Scopely Explore, Inc.": "Scopely", "Scopely, Inc.": "Scopely", "Moon Active": "Moon Active",
         "COGNOSPHERE PTE. LTD.": "HoYoverse", "Electronic Arts": "EA", "Omnilojo Pte Ltd": "Omnilojo"}
STORES = {"us": ("United States", "ABD"), "ca": ("Canada", "Kanada"), "mx": ("Mexico", "Meksika"),
          "br": ("Brazil", "Brezilya"), "ar": ("Argentina", "Arjantin"), "cl": ("Chile", "Şili"),
          "co": ("Colombia", "Kolombiya"), "gb": ("United Kingdom", "Birleşik Krallık"), "ie": ("Ireland", "İrlanda"),
          "de": ("Germany", "Almanya"), "at": ("Austria", "Avusturya"), "ch": ("Switzerland", "İsviçre"),
          "fr": ("France", "Fransa"), "be": ("Belgium", "Belçika"), "nl": ("Netherlands", "Hollanda"),
          "it": ("Italy", "İtalya"), "es": ("Spain", "İspanya"), "pt": ("Portugal", "Portekiz"),
          "se": ("Sweden", "İsveç"), "no": ("Norway", "Norveç"), "dk": ("Denmark", "Danimarka"),
          "fi": ("Finland", "Finlandiya"), "pl": ("Poland", "Polonya"), "cz": ("Czechia", "Çekya"),
          "hu": ("Hungary", "Macaristan"), "ro": ("Romania", "Romanya"), "gr": ("Greece", "Yunanistan"),
          "tr": ("Türkiye", "Türkiye"), "il": ("Israel", "İsrail"), "sa": ("Saudi Arabia", "Suudi Arabistan"),
          "ae": ("UAE", "BAE"), "eg": ("Egypt", "Mısır"), "za": ("South Africa", "Güney Afrika"),
          "jp": ("Japan", "Japonya"), "kr": ("South Korea", "Güney Kore"), "tw": ("Taiwan", "Tayvan"),
          "hk": ("Hong Kong", "Hong Kong"), "cn": ("China", "Çin"), "sg": ("Singapore", "Singapur"),
          "my": ("Malaysia", "Malezya"), "th": ("Thailand", "Tayland"), "id": ("Indonesia", "Endonezya"),
          "ph": ("Philippines", "Filipinler"), "vn": ("Vietnam", "Vietnam"), "in": ("India", "Hindistan"),
          "au": ("Australia", "Avustralya"), "nz": ("New Zealand", "Yeni Zelanda")}

con = duckdb.connect("data/processed/puzzle.duckdb", read_only=True)
ch = con.execute("SELECT * FROM charts").df()
lk = con.execute("SELECT * FROM app_lookup").df()
collected = con.execute("SELECT min(collected_at) FROM charts").fetchone()[0]
con.close()

g = ch[ch.chart == "games"].copy()
puzzle_ids = ch[ch.chart == "puzzle"].groupby("store").app_id.apply(set).to_dict()
g["is_puzzle"] = [aid in puzzle_ids.get(s, set()) for s, aid in zip(g.store, g.app_id)]
g["turkish"] = g.publisher.isin(TURKISH)
g["studio"] = g.publisher.map(lambda p: SHORT.get(p, p))

# 1 · our 8 games: rank in every store (None = not in the top 100)
heat = []
for aid, name in GAMES.items():
    ranks = g[g.app_id == aid].set_index("store")["rank"].to_dict()
    heat.append({"app_id": aid, "game": name, "studio": STUDIO[aid],
                 "ranks": {s: (int(ranks[s]) if s in ranks else None) for s in STORES}})

# 2 · studio leaderboard
lead = (g.groupby("studio")
         .agg(top10=("rank", lambda r: int((r <= 10).sum())), top100=("rank", "size"),
              stores=("store", "nunique"), apps=("app_id", "nunique"), puzzle=("is_puzzle", "sum"),
              turkish=("turkish", "max"))
         .sort_values(["top10", "top100"], ascending=False).reset_index())
lead["puzzle_share"] = lead.puzzle / lead.top100

# 3 · per store: puzzle share and Turkish share of the top 100 / top 10
per_store = []
for s, (en, trn) in STORES.items():
    x = g[g.store == s]
    if not len(x):
        continue
    per_store.append({"store": s, "name_en": en, "name_tr": trn, "slots": int(len(x)),
                      "puzzle_top100": int(x.is_puzzle.sum()), "turkish_top100": int(x.turkish.sum()),
                      "turkish_top10": int((x.turkish & (x["rank"] <= 10)).sum()),
                      "puzzle_top10": int((x.is_puzzle & (x["rank"] <= 10)).sum()),
                      "best_turkish": (x[x.turkish].sort_values("rank").head(1)[["rank", "app_id"]].values.tolist() or [[None, None]])[0]})
ps = pd.DataFrame(per_store)

tr_apps = (g[g.turkish].groupby(["studio", "app_id"]).agg(name=("name", "first"), stores=("store", "nunique"),
                                                          best=("rank", "min"), median_rank=("rank", "median"))
           .reset_index().sort_values(["stores", "best"], ascending=[False, True]))

# 4 · lifetime store rating for our 8 games (US storefront)
life = lk[lk.store == "us"][["app_id", "avg_rating", "rating_count", "version", "current_version_date", "release_date"]]
life["game"] = life.app_id.map(GAMES)

out = {
    "collected_at": str(collected), "stores": len(ps),
    "store_names": {s: {"en": v[0], "tr": v[1]} for s, v in STORES.items()},
    "heat": heat,
    "leaderboard": lead.head(15).to_dict(orient="records"),
    "per_store": per_store,
    "totals": {"slots": int(len(g)), "puzzle_top100": int(g.is_puzzle.sum()), "turkish_top100": int(g.turkish.sum()),
               "top10_slots": int((g["rank"] <= 10).sum()), "turkish_top10": int((g.turkish & (g["rank"] <= 10)).sum()),
               "puzzle_top10": int((g.is_puzzle & (g["rank"] <= 10)).sum()),
               "turkish_puzzle_top100": int((g.turkish & g.is_puzzle).sum())},
    "turkish_apps": tr_apps.to_dict(orient="records"),
    "lifetime": life.to_dict(orient="records"),
}
with open("results/market.json", "w") as f:
    json.dump(out, f, indent=1, default=str)

t = out["totals"]
print(f"{out['stores']} stores, {t['slots']} top-100 slots | puzzle {t['puzzle_top100'] / t['slots']:.1%} of top-100, "
      f"{t['puzzle_top10'] / t['top10_slots']:.1%} of top-10 | Türkiye-based {t['turkish_top100'] / t['slots']:.1%} of top-100, "
      f"{t['turkish_top10'] / t['top10_slots']:.1%} of top-10")
print(lead.head(12).to_string())
print(tr_apps.head(15).to_string())
print(ps.sort_values("turkish_top10", ascending=False).head(10)[["name_en", "turkish_top10", "turkish_top100", "puzzle_top10"]].to_string())
