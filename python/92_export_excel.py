"""
92 · The cleaned data as one Excel file: report/site/puzzle/puzzle_game_data.xlsx

Sheets: README and Columns (English and Turkish), the four cleaned datasets, review metadata without any
text, and two small result tables (level difficulty, review topics).
Review texts, titles, review IDs and reviewer names are never written: reviewers own their words,
and the study uses them only in aggregate.

Needs duckdb, pandas and xlsxwriter. Run after the analysis steps (it reads the database and results/).
Formulas in README carry their computed values, so the file reads correctly even before Excel recalculates.
"""
import ast
import datetime
import json
import os
import re

import duckdb
import numpy as np
import pandas as pd
import xlsxwriter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
OUT = "report/site/puzzle/puzzle_game_data.xlsx"
REPORT = {"en": "https://duruunalan.com/puzzle/", "tr": "https://duruunalan.com/puzzle/tr/"}


# ── one source of truth: studio list, country names and the language rule live in the analysis scripts ──
def module_nodes(path):
    src = open(path, encoding="utf-8").read()
    return src, ast.parse(src).body


def literal(path, name):
    _, body = module_nodes(path)
    for node in body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in node.targets):
            return ast.literal_eval(node.value)
    raise KeyError(f"{name} not found in {path}")


TURKISH = set(literal("python/40_market.py", "TURKISH"))
STORES = literal("python/40_market.py", "STORES")
SINCE = literal("python/30_reviews_topics.py", "SINCE")
src30, body30 = module_nodes("python/30_reviews_topics.py")
ns = {"re": re}
for node in body30:
    named = isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in {"EN_FW", "FR_FW", "ES_FW"} for t in node.targets)
    if named or (isinstance(node, ast.FunctionDef) and node.name == "language"):
        exec(ast.get_source_segment(src30, node), ns)
language = ns["language"]

topics_json = json.load(open("results/topics.json", encoding="utf-8"))
words = json.load(open("results/words.json", encoding="utf-8"))
labels = json.load(open("results/topic_labels.json", encoding="utf-8"))
dif = json.load(open("results/difficulty.json", encoding="utf-8"))
market = json.load(open("results/market.json", encoding="utf-8"))

# topic columns in the Reviews sheet, named after the hand checked labels in results/topic_labels.json
SHARE = {"t0": "share_misleading_ads", "t1": "share_hard_levels", "t2": "share_easy_to_pick_up",
         "t3": "share_relaxing_break", "t4": "share_pay_to_progress", "t5": "share_updates_and_bugs",
         "t6": "share_not_the_game_from_ads", "t7": "share_boring_or_challenging"}
assert set(SHARE) == set(labels["names"]), "topic ids changed: re-check the names in results/topic_labels.json"

# ── data ─────────────────────────────────────────────────────────────────────────────────────────
con = duckdb.connect("data/processed/puzzle.duckdb", read_only=True)
con.execute("SET TimeZone = 'UTC'")  # calendar days in UTC, the time zone of Apple's dates

candy = con.execute("""
    SELECT player_id, dt AS date, level, attempts, wins, qc AS quality_flag, CAST(qc = 'ok' AS INTEGER) AS used_in_model
    FROM candy ORDER BY player_id, dt, level""").df()

cookie = con.execute("""
    SELECT userid AS player_id, arm AS gate, rounds AS game_rounds, d1 AS retained_day_1, d7 AS retained_day_7,
           CAST(could_reach_gate AS INTEGER) AS could_reach_gate
    FROM cookie ORDER BY userid""").df()
top2 = cookie.game_rounds.nlargest(2).tolist()
assert top2[0] > 10 * top2[1], "the single outlier is no longer clear"
cookie["rounds_outlier"] = (cookie.game_rounds == top2[0]).astype(int)

charts = con.execute("""
    SELECT CAST(collected_at AS DATE) AS collected_date, store, chart, rank, app_id, name AS app_name, publisher, category
    FROM charts ORDER BY store, chart, rank""").df()
puzzle_ids = charts[charts.chart == "puzzle"].groupby("store").app_id.apply(set).to_dict()
charts["in_puzzle_chart"] = [int(a in puzzle_ids.get(s, set())) for s, a in zip(charts.store, charts.app_id)]
charts["studio_in_turkiye"] = charts.publisher.isin(TURKISH).astype(int)
charts["country"] = charts.store.map(lambda s: STORES[s][0])
games_chart = charts[charts.chart == "games"]
assert int(games_chart.in_puzzle_chart.sum()) == market["totals"]["puzzle_top100"], "puzzle flag differs from the report"
assert int(games_chart.studio_in_turkiye.sum()) == market["totals"]["turkish_top100"], "studio flag differs from the report"
charts["chart"] = charts.chart.map({"games": "top grossing games", "puzzle": "top grossing puzzle games"})
charts = charts[["collected_date", "store", "country", "chart", "rank", "app_id", "app_name", "publisher", "category",
                 "in_puzzle_chart", "studio_in_turkiye"]]

game_of = dict(con.execute("SELECT DISTINCT app_id, game FROM reviews").fetchall())
studio_of = dict(con.execute("SELECT DISTINCT app_id, studio FROM reviews").fetchall())
apps = con.execute("""
    SELECT app_id, store, avg_rating AS lifetime_rating, rating_count, version,
           CAST(current_version_date AS DATE) AS version_date, CAST(release_date AS DATE) AS release_date,
           seller, size_bytes, content_rating, CAST(collected_at AS DATE) AS collected_date
    FROM app_lookup""").df()
apps.insert(0, "game", apps.app_id.map(game_of))
apps.insert(1, "studio", apps.app_id.map(studio_of))
apps.insert(4, "country", apps.store.map(lambda s: STORES[s][0]))
apps["size_mb"] = (apps.size_bytes / 1e6).round(1)
apps = apps.drop(columns="size_bytes").sort_values(["game", "store"]).reset_index(drop=True)
apps = apps[["game", "studio", "app_id", "store", "country", "lifetime_rating", "rating_count", "version", "version_date",
             "release_date", "seller", "size_mb", "content_rating", "collected_date"]]

rv = con.execute("""
    SELECT review_id, game, studio, store, CAST(posted_at AS DATE) AS posted_date, rating, version AS app_version,
           chars AS body_chars, vote_sum, vote_count, text
    FROM reviews""").df()
n_since = int(con.execute(f"SELECT count(*) FROM reviews WHERE posted_at >= TIMESTAMPTZ '{SINCE} 00:00:00+03'").fetchone()[0])
con.close()
rv["language"] = rv.text.map(language)
tp = pd.read_csv("data/processed/review_topics.csv", dtype={"review_id": str})
rv = rv.merge(tp[["review_id", "store", "is_empty"] + list(SHARE)], on=["review_id", "store"], how="left",
              validate="one_to_one")
rv["in_topic_analysis"] = rv.is_empty.notna().astype(int)
rv["no_terms_left"] = rv.is_empty
for t in SHARE:
    rv.loc[rv.is_empty != 0, t] = np.nan  # no shares when the review is outside the analysis or has no words left
assert int(rv.in_topic_analysis.sum()) == topics_json["n_reviews"], "analysed reviews differ from the report"
assert (rv.loc[rv.in_topic_analysis == 1, "language"] == "en").all(), "language rule differs from the report"
rv["country"] = rv.store.map(lambda s: STORES[s][0])
rv = rv.rename(columns=SHARE).sort_values(["game", "store", "posted_date", "rating"]).reset_index(drop=True)
rv = rv[["game", "studio", "store", "country", "posted_date", "rating", "app_version", "body_chars", "vote_sum",
         "vote_count", "language", "in_topic_analysis", "no_terms_left"] + list(SHARE.values())]
assert not {"review_id", "text", "title", "content"} & set(rv.columns), "review text or IDs must never be exported"

levels = pd.DataFrame(dif["levels"])
levels = pd.DataFrame({
    "level": levels.level, "players": levels.players, "attempts": levels.attempts, "wins": levels.wins,
    "naive_win_rate": levels.p_naive, "naive_win_rate_low": levels.naive_lo, "naive_win_rate_high": levels.naive_hi,
    "typical_player_win_chance": levels.p50, "typical_player_win_chance_low": levels.p50_lo,
    "typical_player_win_chance_high": levels.p50_hi,
    "struggling_player_win_chance": levels.p10, "skilled_player_win_chance": levels.p90,
    "level_logit": levels.b, "level_logit_se": levels.se})

star = {s["topic"]: s for s in words["stars"]}
terms = {f"t{t['id']}": t["terms"][:10] for t in topics_json["topics"]}
topics = pd.DataFrame([{
    "topic_id": t, "column_in_reviews": SHARE[t], "name_en": labels["names"][t], "name_tr": labels["names_tr"][t],
    "top_terms": ", ".join(terms[t]), "expected_stars": star[t]["expected_stars"],
    "expected_stars_low": star[t]["lo"], "expected_stars_high": star[t]["hi"]} for t in SHARE])
topics = topics.sort_values("expected_stars").reset_index(drop=True)

# ── numbers quoted in the README text (computed, never typed) ─────────────────────────────────────
def n_en(x):
    return f"{x:,}"


def n_tr(x):
    return f"{x:,}".replace(",", ".")


qc = candy.quality_flag.value_counts().to_dict()
N = {
    "empty": qc.get("empty_row", 0), "impossible": qc.get("wins_exceed_attempts", 0), "ok": qc.get("ok", 0),
    "outlier": top2[0], "next": top2[1], "stores": charts.store.nunique(), "reviews": len(rv),
    "analysed": int(rv.in_topic_analysis.sum()), "since_rows": n_since,
    "non_en": int(((rv.language != "en") & (rv.in_topic_analysis == 0)).sum()),
}
collected = charts.collected_date.iloc[0]
since = datetime.date.fromisoformat(SINCE)
MON_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MON_TR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
d_en = lambda d: f"{d.day} {MON_EN[d.month - 1]} {d.year}"
d_tr = lambda d: f"{d.day} {MON_TR[d.month - 1]} {d.year}"

SHEETS = [  # name, frame, column kinds and widths, what it holds (EN, TR), cleaning (EN, TR)
    ("Candy Crush", candy,
     {"player_id": ("text", 36), "date": ("date", 13), "level": ("int", 8), "attempts": ("int", 10), "wins": ("int", 8),
      "quality_flag": ("text", 22), "used_in_model": ("int", 14)},
     ("Candy Crush Saga, levels 1 to 15, 1 to 7 Jan 2014. One row per player, day and level.",
      "Candy Crush Saga, 1 ile 15. seviyeler, 1 ile 7 Ocak 2014. Her satır bir oyuncu, bir gün ve bir seviye."),
     (f"Loaded the OpenML file and set a type for each column. Flagged {n_en(N['empty'])} rows with no tries and no wins "
      f"and {n_en(N['impossible'])} rows with more wins than tries. Flagged rows stay in the sheet. The model uses the "
      f"{n_en(N['ok'])} rows marked ok.",
      f"OpenML dosyası yüklendi ve her sütunun tipi belirlendi. Denemesi ve galibiyeti olmayan {n_tr(N['empty'])} satır ile "
      f"denemeden fazla galibiyeti olan {n_tr(N['impossible'])} satır işaretlendi. İşaretli satırlar sayfada duruyor. "
      f"Model, ok olarak işaretli {n_tr(N['ok'])} satırı kullanıyor.")),
    ("Candy Crush levels", levels,
     {"level": ("int", 8), "players": ("int", 10), "attempts": ("int", 10), "wins": ("int", 8),
      "naive_win_rate": ("pct", 12), "naive_win_rate_low": ("pct", 12), "naive_win_rate_high": ("pct", 12),
      "typical_player_win_chance": ("pct", 14), "typical_player_win_chance_low": ("pct", 14),
      "typical_player_win_chance_high": ("pct", 14), "struggling_player_win_chance": ("pct", 14),
      "skilled_player_win_chance": ("pct", 14), "level_logit": ("dec3", 11), "level_logit_se": ("dec3", 11)},
     ("Result table: the difficulty of each level, raw and with player skill held fixed.",
      "Sonuç tablosu: her seviyenin zorluğu, ham haliyle ve oyuncu becerisi sabit tutularak."),
     ("Fitted in R (lme4) as a binomial mixed model: a Rasch model with a player term and a day term, checked with "
      "glmmTMB. Intervals are 95%.",
      "R (lme4) ile binom karma model olarak kuruldu: oyuncu terimi ve gün terimi olan bir Rasch modeli, glmmTMB ile "
      "kontrol edildi. Aralıklar %95.")),
    ("Cookie Cats", cookie,
     {"player_id": ("id", 12), "gate": ("text", 10), "game_rounds": ("int", 13), "retained_day_1": ("int", 14),
      "retained_day_7": ("int", 14), "could_reach_gate": ("int", 16), "rounds_outlier": ("int", 15)},
     ("Cookie Cats A/B test: the first progress gate at level 30 or level 40. One row per player.",
      "Cookie Cats A/B testi: ilk ilerleme kapısı 30. ya da 40. seviyede. Her satır bir oyuncu."),
     ("Loaded the public GitHub copy and checked it against its source. Renamed the columns, turned true and false into "
      "1 and 0, and added could_reach_gate and rounds_outlier. No rows removed.",
      "GitHub'daki açık kopya yüklendi ve kaynağıyla karşılaştırıldı. Sütun adları değiştirildi, doğru ve yanlış değerleri "
      "1 ve 0 yapıldı, could_reach_gate ve rounds_outlier eklendi. Hiç satır silinmedi.")),
    ("App Store charts", charts,
     {"collected_date": ("date", 14), "store": ("text", 7), "country": ("text", 16), "chart": ("text", 24),
      "rank": ("int", 7), "app_id": ("id", 12), "app_name": ("text", 34), "publisher": ("text", 30),
      "category": ("text", 12), "in_puzzle_chart": ("int", 14), "studio_in_turkiye": ("int", 16)},
     (f"Top grossing games and top grossing puzzle games in {N['stores']} App Store countries, collected {d_en(collected)}.",
      f"{N['stores']} App Store ülkesinde en çok hasılat yapan oyunlar ve bulmaca oyunları listesi, {d_tr(collected)} "
      f"tarihinde toplandı."),
     ("Read from Apple's public RSS feeds, the top 100 of each chart in each country. Added country names, "
      "in_puzzle_chart and studio_in_turkiye. No rows removed.",
      "Apple'ın açık RSS akışlarından her ülkede her listenin ilk 100 sırası okundu. Ülke adları, in_puzzle_chart ve "
      "studio_in_turkiye eklendi. Hiç satır silinmedi.")),
    ("App Store games", apps,
     {"game": ("text", 18), "studio": ("text", 12), "app_id": ("id", 12), "store": ("text", 7), "country": ("text", 16),
      "lifetime_rating": ("dec2", 14), "rating_count": ("int", 13), "version": ("text", 10), "version_date": ("date", 13),
      "release_date": ("date", 13), "seller": ("text", 36), "size_mb": ("dec1", 9), "content_rating": ("text", 14),
      "collected_date": ("date", 14)},
     ("The eight puzzle games of the review analysis in every country where they are listed: lifetime rating, "
      "version and release dates.",
      "Yorum analizindeki sekiz bulmaca oyunu, listelendikleri her ülkede: genel puan, sürüm ve çıkış tarihleri."),
     ("One lookup per game and country from the iTunes Lookup API. Sizes turned into megabytes and times into days.",
      "iTunes Lookup API ile her oyun ve ülke için bir sorgu yapıldı. Boyutlar megabayta, zamanlar güne çevrildi.")),
    ("Reviews", rv,
     {"game": ("text", 18), "studio": ("text", 12), "store": ("text", 7), "country": ("text", 15),
      "posted_date": ("date", 13), "rating": ("int", 7), "app_version": ("text", 12), "body_chars": ("int", 11),
      "vote_sum": ("int", 10), "vote_count": ("int", 11), "language": ("text", 10), "in_topic_analysis": ("int", 16),
      "no_terms_left": ("int", 14), **{c: ("pct", 15) for c in SHARE.values()}},
     ("App Store reviews of eight puzzle games from the US, UK, Canadian and Australian stores: rating, date, version, "
      "length and topic shares. No review text.",
      "Sekiz bulmaca oyununun ABD, Birleşik Krallık, Kanada ve Avustralya mağazalarındaki yorumları: puan, tarih, sürüm, "
      "uzunluk ve konu payları. Yorum metni yok."),
     (f"Read from Apple's public customer reviews feed, up to the 500 most recent reviews per game and country. A review "
      f"can appear on two pages, so duplicates were removed. The topic analysis uses the {n_en(N['analysed'])} English "
      f"reviews posted on or after {d_en(since)}. Review text, titles, review IDs and reviewer names are not in this file.",
      f"Apple'ın açık yorum akışından her oyun ve ülke için en yeni 500 yoruma kadar okundu. Aynı yorum iki sayfada "
      f"görünebildiği için tekrarlar çıkarıldı. Konu analizi, {d_tr(since)} ve sonrasında yazılmış {n_tr(N['analysed'])} "
      f"İngilizce yorumu kullanıyor. Yorum metni, başlığı, yorum kimliği ve yorumcu adı bu dosyada yok.")),
    ("Review topics", topics,
     {"topic_id": ("text", 9), "column_in_reviews": ("text", 28), "name_en": ("text", 30), "name_tr": ("text", 38),
      "top_terms": ("text", 70), "expected_stars": ("dec2", 14), "expected_stars_low": ("dec2", 14),
      "expected_stars_high": ("dec2", 14)},
     ("Result table: the eight review topics, their top words and the expected star rating of a review about each.",
      "Sonuç tablosu: sekiz yorum konusu, en belirgin kelimeleri ve her konudaki bir yorumun beklenen yıldızı."),
     ("Topic model (NMF) on weighted word counts. Eight topics chosen by stability over 20 runs. Names given by hand "
      "from the top words. Expected stars come from an ordinal regression with game and country held fixed, with 95% "
      "bootstrap intervals.",
      "Ağırlıklı kelime sayıları üzerinde konu modeli (NMF). Sekiz konu, 20 tekrardaki kararlılığa göre seçildi. Adlar en "
      "belirgin kelimelere bakılarak elle verildi. Beklenen yıldızlar, oyun ve ülke sabit tutularak kurulan sıralı "
      "regresyondan geliyor; aralıklar %95 bootstrap.")),
]

C = "Candy Crush"
COLUMNS = [  # sheet, column, meaning (EN), anlamı (TR)
    (C, "player_id", "Anonymous player ID from the source.", "Kaynaktaki anonim oyuncu kimliği."),
    (C, "date", "Day of play.", "Oyun günü."),
    (C, "level", "Level number, 1 to 15.", "Seviye numarası, 1 ile 15 arası."),
    (C, "attempts", "Tries on that level that day.", "O gün o seviyedeki deneme sayısı."),
    (C, "wins", "Tries that cleared the level that day.", "O gün seviyeyi geçen deneme sayısı."),
    (C, "quality_flag", "ok, empty_row (no tries and no wins) or wins_exceed_attempts (more wins than tries, which is "
                        "impossible).",
     "ok, empty_row (deneme ve galibiyet yok) ya da wins_exceed_attempts (denemeden fazla galibiyet, imkânsız)."),
    (C, "used_in_model", "1 if the difficulty model uses the row, else 0.", "Zorluk modeli satırı kullanıyorsa 1, yoksa 0."),
    ("Candy Crush levels", "level", "Level number.", "Seviye numarası."),
    ("Candy Crush levels", "players / attempts / wins", "Players seen on the level, their tries and wins (rows marked ok).",
     "Seviyede görülen oyuncular, denemeleri ve galibiyetleri (ok olarak işaretli satırlar)."),
    ("Candy Crush levels", "naive_win_rate", "Wins divided by attempts: the raw metric.",
     "Galibiyetlerin denemelere oranı: ham ölçü."),
    ("Candy Crush levels", "typical_player_win_chance", "Chance that a player of median skill clears the level in one try.",
     "Medyan becerideki bir oyuncunun seviyeyi tek denemede geçme olasılığı."),
    ("Candy Crush levels", "struggling_player_win_chance", "The same for a player at the 10th skill percentile.",
     "Aynı olasılık, beceride 10. yüzdelikteki oyuncu için."),
    ("Candy Crush levels", "skilled_player_win_chance", "The same for a player at the 90th skill percentile.",
     "Aynı olasılık, beceride 90. yüzdelikteki oyuncu için."),
    ("Candy Crush levels", "…_low / …_high", "Lower and upper end of the 95% interval.", "%95 aralığının alt ve üst ucu."),
    ("Candy Crush levels", "level_logit", "Log odds of a win for a player of median skill. Higher means easier.",
     "Medyan becerideki oyuncu için galibiyetin log odds değeri. Yüksek değer daha kolay demek."),
    ("Candy Crush levels", "level_logit_se", "Standard error of level_logit.", "level_logit değerinin standart hatası."),
    ("Cookie Cats", "player_id", "Anonymous player ID from the source.", "Kaynaktaki anonim oyuncu kimliği."),
    ("Cookie Cats", "gate", "gate_30: first progress gate at level 30, the control group. gate_40: the gate moved to "
                            "level 40.",
     "gate_30: ilk ilerleme kapısı 30. seviyede, kontrol grubu. gate_40: kapı 40. seviyeye taşındı."),
    ("Cookie Cats", "game_rounds", "Game rounds played in the first 14 days after install, as the source describes it.",
     "Kaynağın tanımına göre, yüklemeden sonraki ilk 14 günde oynanan tur sayısı."),
    ("Cookie Cats", "retained_day_1", "1 if the player came back and played 1 day after install.",
     "Oyuncu yüklemeden 1 gün sonra geri gelip oynadıysa 1."),
    ("Cookie Cats", "retained_day_7", "1 if the player came back and played 7 days after install.",
     "Oyuncu yüklemeden 7 gün sonra geri gelip oynadıysa 1."),
    ("Cookie Cats", "could_reach_gate", "1 if game_rounds is 29 or more. Players below that could not meet either gate, "
                                        "so this split is the same in both groups.",
     "game_rounds 29 ya da daha fazlaysa 1. Bunun altındaki oyuncular iki kapıyla da karşılaşamazdı, bu yüzden bu ayrım "
     "iki grupta aynı."),
    ("Cookie Cats", "rounds_outlier", f"1 for the one player with {n_en(N['outlier'])} rounds. The next highest is "
                                      f"{n_en(N['next'])}, so means of game_rounds are fragile.",
     f"{n_tr(N['outlier'])} tur oynayan tek oyuncu için 1. Bir sonraki en yüksek değer {n_tr(N['next'])}, bu yüzden "
     f"game_rounds ortalamaları kırılgan."),
    ("App Store charts", "collected_date", "Day the charts were collected.", "Listelerin toplandığı gün."),
    ("App Store charts", "store / country", "Two letter App Store country code and the country name.",
     "İki harfli App Store ülke kodu ve ülke adı."),
    ("App Store charts", "chart", "top grossing games (genre 6014) or top grossing puzzle games (genre 7012).",
     "top grossing games (tür 6014) ya da top grossing puzzle games (tür 7012)."),
    ("App Store charts", "rank", "Position in the chart, 1 to 100.", "Listedeki sıra, 1 ile 100 arası."),
    ("App Store charts", "app_id / app_name / publisher", "App Store ID, name and publisher as listed in that country.",
     "O ülkedeki listede görünen App Store kimliği, ad ve yayıncı."),
    ("App Store charts", "category", "Category label in the store's own language.", "Mağazanın kendi dilindeki kategori adı."),
    ("App Store charts", "in_puzzle_chart", "1 if the app is also in that country's top grossing puzzle chart.",
     "Uygulama o ülkenin bulmaca hasılat listesinde de varsa 1."),
    ("App Store charts", "studio_in_turkiye", "1 if the publisher is a studio based in Türkiye (list in python/40_market.py).",
     "Yayıncı Türkiye merkezli bir stüdyoysa 1 (liste python/40_market.py içinde)."),
    ("App Store games", "game / studio / app_id", "Game, studio and App Store ID.", "Oyun, stüdyo ve App Store kimliği."),
    ("App Store games", "lifetime_rating", "Average rating of all time in that country.",
     "O ülkedeki tüm zamanların ortalama puanı."),
    ("App Store games", "rating_count", "Number of ratings behind lifetime_rating.",
     "lifetime_rating değerinin dayandığı puan sayısı."),
    ("App Store games", "version / version_date", "Current version and the day it came out.",
     "Güncel sürüm ve çıktığı gün."),
    ("App Store games", "release_date", "Day the game first came out.", "Oyunun ilk çıktığı gün."),
    ("App Store games", "seller", "Legal seller name.", "Yasal satıcı adı."),
    ("App Store games", "size_mb", "App size in megabytes.", "Uygulama boyutu, megabayt."),
    ("App Store games", "content_rating", "Age rating.", "Yaş sınıfı."),
    ("Reviews", "store / country", "Store the review was read from: us, gb, ca or au.",
     "Yorumun okunduğu mağaza: us, gb, ca ya da au."),
    ("Reviews", "posted_date", "Date of the review as given by the feed.", "Akışta verilen yorum tarihi."),
    ("Reviews", "rating", "Star rating, 1 to 5.", "Yıldız puanı, 1 ile 5 arası."),
    ("Reviews", "app_version", "App version the review was written for.", "Yorumun yazıldığı uygulama sürümü."),
    ("Reviews", "body_chars", "Length of the review body in characters. The text itself is not in this file.",
     "Yorum metninin karakter sayısı. Metnin kendisi bu dosyada yok."),
    ("Reviews", "vote_sum / vote_count", "Helpfulness votes as published in the feed (im:voteSum and im:voteCount).",
     "Akışta yayımlanan faydalılık oyları (im:voteSum ve im:voteCount)."),
    ("Reviews", "language", "en, fr or es, found by counting common function words. The report uses the same rule.",
     "Yaygın işlev sözcükleri sayılarak bulunan dil: en, fr ya da es. Rapor da aynı kuralı kullanıyor."),
    ("Reviews", "in_topic_analysis", f"1 if the review is in the topic analysis: English and posted on or after "
                                     f"{d_en(since)}.",
     f"Yorum konu analizinde yer alıyorsa 1: İngilizce ve {d_tr(since)} ya da sonrasında yazılmış."),
    ("Reviews", "no_terms_left", "1 if no words were left after cleaning, so the review has no topic shares.",
     "Temizlikten sonra hiç kelime kalmadıysa 1. Bu yorumun konu payı yok."),
    ("Reviews", "share_…", "Share of the review's words that the topic model gives to each topic. The eight shares of "
                           "a review add up to 100%. Blank when the review is not in the analysis.",
     "Konu modelinin yorumun kelimelerinden her konuya verdiği pay. Bir yorumun sekiz payının toplamı %100. Yorum "
     "analizde değilse boş."),
    ("Review topics", "topic_id / column_in_reviews", "Topic ID and the matching share column in Reviews.",
     "Konu kimliği ve Reviews sayfasındaki karşılık gelen pay sütunu."),
    ("Review topics", "name_en / name_tr", "Topic name in English and Turkish.", "Konunun İngilizce ve Türkçe adı."),
    ("Review topics", "top_terms", "The ten words that weigh most in the topic.", "Konuda en ağır basan on kelime."),
    ("Review topics", "expected_stars", "Expected star rating of a review about this topic, with game and country held "
                                        "fixed. …_low and …_high give the 95% interval.",
     "Bu konudaki bir yorumun beklenen yıldızı; oyun ve ülke sabit tutuldu. …_low ve …_high %95 aralığını veriyor."),
]

SOURCES = [  # source, link, terms (EN), koşullar (TR)
    ("Candy Crush Saga level data, OpenML dataset 43471, credited to DataCamp",
     "https://www.openml.org/search?type=data&id=43471", "Public research dataset on OpenML.",
     "OpenML'de açık araştırma veri seti."),
    ("Cookie Cats A/B test data (Tactile Entertainment), public copy robguilarr/ab_testing_cookie_cats on GitHub",
     "https://github.com/robguilarr/ab_testing_cookie_cats", "Public teaching dataset. Checked against its source.",
     "Açık eğitim veri seti. Kaynağıyla karşılaştırıldı."),
    ("Apple App Store RSS feeds: top grossing charts and customer reviews", "",
     "Public feeds. A rank is not revenue. Reviewer names were never stored and review texts are not shared.",
     "Açık akışlar. Sıra, gelir demek değil. Yorumcu adları hiç kaydedilmedi, yorum metinleri paylaşılmıyor."),
    ("Apple iTunes Search API, lookup endpoint", "https://performance-partners.apple.com/search-api", "Public API.",
     "Açık API."),
]

ABOUT = [  # label, English, Türkçe
    ("Report", "Read the full study with charts and methods.", "Grafikler ve yöntemlerle çalışmanın tamamını okuyun."),
    ("This file", "The cleaned data behind every chart of the report, plus two small result tables. Each sheet has one "
                  "header row and filters. The Columns sheet explains every column.",
     "Raporun her grafiğinin arkasındaki temizlenmiş veri ve iki küçük sonuç tablosu. Her sayfada tek bir başlık satırı "
     "ve filtreler var. Columns sayfası her sütunu açıklıyor."),
    ("Left out", "Review texts, review titles, review IDs and reviewer names. Reviewers own their words, and the study "
                 "uses them only in aggregate.",
     "Yorum metinleri, yorum başlıkları, yorum kimlikleri ve yorumcu adları. Metinler yorumu yazanlara ait ve çalışma "
     "onları yalnızca toplu olarak kullanıyor."),
    ("Formats", "Dates show day, month and year. Rates and shares are stored as fractions and shown as percentages. "
                "1 means yes and 0 means no. A blank cell means no value.",
     "Tarihler gün, ay ve yıl olarak görünüyor. Oranlar ve paylar kesir olarak saklanıp yüzde olarak gösteriliyor. "
     "1 evet, 0 hayır demek. Boş hücre, değer yok demek."),
    ("Terms", "Each source keeps its own terms, listed below. Names and trademarks belong to their owners. This work is "
              "not affiliated with or endorsed by any company or game named here.",
     "Her kaynağın kendi koşulları geçerli, aşağıda listeleniyor. İsimler ve markalar sahiplerine aittir. Bu çalışma burada "
     "adı geçen hiçbir şirket ya da oyunla bağlantılı değildir ve onların onayını taşımaz."),
    ("Cite as", "Ünalan, D. (2026). Puzzle game data study: cleaned data [Data set]. https://duruunalan.com/puzzle/. "
                "Please cite the original sources too.",
     "Ünalan, D. (2026). Bulmaca oyunu veri çalışması: temizlenmiş veri [Veri seti]. https://duruunalan.com/puzzle/tr/. "
     "Lütfen özgün kaynakları da belirtin."),
]

# ── visible text must follow the site's writing rule: no dash characters ──────────────────────────
for item in [s[3] + s[4] for s in SHEETS] + [c[1:] for c in COLUMNS] + [(s[0], s[2], s[3]) for s in SOURCES] + ABOUT:
    for text in item:
        assert not re.search("[‐-―−-]", text), f"dash in visible text: {text[:80]}"

# ── workbook ─────────────────────────────────────────────────────────────────────────────────────
os.makedirs(os.path.dirname(OUT), exist_ok=True)
wb = xlsxwriter.Workbook(OUT, {"strings_to_numbers": False, "strings_to_formulas": False, "strings_to_urls": False})
wb.set_properties({"title": "Puzzle game data study: cleaned data", "author": "Duru Ünalan",
                   "subject": "Mobile puzzle games: App Store charts, Candy Crush levels, Cookie Cats A/B test, reviews",
                   "keywords": "puzzle games, game analytics, A/B test, App Store, Candy Crush, Cookie Cats",
                   "comments": REPORT["en"], "created": datetime.datetime(2026, 12, 3)})
PLUM, PINK, BONE = "#2A1320", "#D92A6B", "#FFF5EC"
base = {"font_name": "Arial", "font_size": 10, "valign": "top"}
fmt = lambda **k: wb.add_format({**base, **k})
HEAD = fmt(bold=True, font_color="#FFFFFF", bg_color=PLUM, text_wrap=True, valign="vcenter")
KIND = {"text": fmt(), "int": fmt(num_format="#,##0"), "id": fmt(num_format="0"), "date": fmt(num_format="d mmm yyyy"),
        "pct": fmt(num_format="0.0%"), "dec1": fmt(num_format="0.0"), "dec2": fmt(num_format="0.00"),
        "dec3": fmt(num_format="0.000")}
WRAP = fmt(text_wrap=True)
BOLD = fmt(bold=True, text_wrap=True)
LINK = fmt(font_color=PINK, underline=1)
TITLE = fmt(bold=True, font_size=16, font_color=PLUM)
SUB = fmt(bold=True, font_size=12, font_color=PLUM)
NOTE = fmt(italic=True, font_color="#6B5560")
COUNT = fmt(num_format="#,##0")


def cell(ws, r, c, v, f):
    if v is None or (isinstance(v, float) and np.isnan(v)) or v is pd.NaT:
        return
    if isinstance(v, (pd.Timestamp, datetime.datetime)):
        ws.write_datetime(r, c, v.to_pydatetime() if isinstance(v, pd.Timestamp) else v, f)
    elif isinstance(v, datetime.date):
        ws.write_datetime(r, c, datetime.datetime(v.year, v.month, v.day), f)
    elif isinstance(v, (bool, np.bool_)):
        ws.write_number(r, c, int(v), f)
    elif isinstance(v, (int, float, np.integer, np.floating)):
        ws.write_number(r, c, float(v), f)
    else:
        ws.write_string(r, c, str(v), f)


readme, columns_ws = wb.add_worksheet("README"), wb.add_worksheet("Columns")
for name, df, spec, _, _ in SHEETS:
    assert list(spec) == list(df.columns), f"{name}: column spec does not match the data"
    ws = wb.add_worksheet(name)
    for c, (col, (kind, width)) in enumerate(spec.items()):
        ws.set_column(c, c, width)
        ws.write_string(0, c, col, HEAD)
    ws.set_row(0, 30)
    kinds = [KIND[k] for k, _ in spec.values()]
    for r, row in enumerate(df.itertuples(index=False), start=1):
        for c, v in enumerate(row):
            cell(ws, r, c, v, kinds[c])
    ws.freeze_panes(1, 0)
    ws.autofilter(0, 0, len(df), len(spec) - 1)

# Columns: a dictionary of every column
for c, (h, w) in enumerate([("sheet", 20), ("column", 30), ("meaning (English)", 62), ("anlamı (Türkçe)", 62)]):
    columns_ws.set_column(c, c, w)
    columns_ws.write_string(0, c, h, HEAD)
columns_ws.set_row(0, 22)
for r, row in enumerate(COLUMNS, start=1):
    for c, v in enumerate(row):
        columns_ws.write_string(r, c, v, BOLD if c == 1 else WRAP)
columns_ws.freeze_panes(1, 0)
columns_ws.autofilter(0, 0, len(COLUMNS), 3)

# README: what the file is, what each sheet holds, how it was cleaned, where it comes from
ws = readme
for c, w in enumerate([24, 62, 62, 12]):
    ws.set_column(c, c, w)
ws.write_string(0, 0, "Puzzle game data study: cleaned data", TITLE)
ws.write_string(1, 0, "Bulmaca oyunu veri çalışması: temizlenmiş veri", SUB)
ws.write_string(2, 0, "Duru Ünalan · December 2026 · Aralık 2026", NOTE)
r = 4
for c, h in enumerate(["", "English", "Türkçe", ""]):
    ws.write_string(r, c, h, HEAD)
r += 1
for label, en, tr in ABOUT:
    ws.write_string(r, 0, label, BOLD)
    ws.write_string(r, 1, en, WRAP)
    ws.write_string(r, 2, tr, WRAP)
    if label == "Report":
        ws.write_url(r + 1, 1, REPORT["en"], LINK, string="duruunalan.com/puzzle")
        ws.write_url(r + 1, 2, REPORT["tr"], LINK, string="duruunalan.com/puzzle/tr")
        r += 1
    r += 1
r += 1
for c, h in enumerate(["sheet", "what it holds", "içeriği", "rows"]):
    ws.write_string(r, c, h, HEAD)
r += 1
ws.write_url(r, 0, "internal:'Columns'!A1", LINK, string="Columns")
ws.write_string(r, 1, "What every column means.", WRAP)
ws.write_string(r, 2, "Her sütunun anlamı.", WRAP)
ws.write_formula(r, 3, "=COUNTA('Columns'!A:A)-1", COUNT, len(COLUMNS))
r += 1
for name, df, _, holds, _ in SHEETS:
    ws.write_url(r, 0, f"internal:'{name}'!A1", LINK, string=name)
    ws.write_string(r, 1, holds[0], WRAP)
    ws.write_string(r, 2, holds[1], WRAP)
    ws.write_formula(r, 3, f"=COUNTA('{name}'!A:A)-1", COUNT, len(df))
    r += 1
r += 1
for c, h in enumerate(["sheet", "cleaning", "temizlik", ""]):
    ws.write_string(r, c, h, HEAD)
r += 1
for name, _, _, _, steps in SHEETS:
    ws.write_string(r, 0, name, BOLD)
    ws.write_string(r, 1, steps[0], WRAP)
    ws.write_string(r, 2, steps[1], WRAP)
    r += 1
r += 1
for c, h in enumerate(["source", "terms", "koşullar", "link"]):
    ws.write_string(r, c, h, HEAD)
r += 1
for name, url, en, tr in SOURCES:
    ws.write_string(r, 0, name, WRAP)
    ws.write_string(r, 1, en, WRAP)
    ws.write_string(r, 2, tr, WRAP)
    if url:
        ws.write_url(r, 3, url, LINK, string="Link")
    r += 1
ws.activate()
wb.close()

size = os.path.getsize(OUT)
print(f"{OUT} written ({size / 1e6:.1f} MB)")
for name, df, *_ in SHEETS:
    print(f"  {name:>20}: {len(df):>6,} rows x {df.shape[1]} columns")
print(f"  reviews in topic analysis: {N['analysed']:,}; outside it and not English: {N['non_en']:,}")
