"""
30 · What do players write about? Topic model of App Store reviews (last 12 months).

Method: TF-IDF + non-negative matrix factorisation (NMF). The number of topics is not picked by eye:
for every K we refit on 20 random 80% subsamples and measure how well the topics reproduce
(Greene, O'Callaghan & Cunningham 2014, "How many topics? Stability analysis for topic models"),
and we report NPMI coherence next to it. Game and studio names are masked so topics describe
experiences, not brands.

Outputs: results/topics.json, data/processed/review_topics.csv (doc-topic shares, for R),
         data/processed/review_terms.csv (term counts per review, for the R word analysis).
"""
import json
import os
import re
import sys

import duckdb
import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment
from sklearn.decomposition import NMF
from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS, CountVectorizer, TfidfVectorizer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
SINCE = "2025-12-03"   # 12 months before collection
K_RANGE = range(5, 15)
RUNS = 20
TOP = 10

con = duckdb.connect("data/processed/puzzle.duckdb", read_only=True)
# ORDER BY matters: DuckDB scans in parallel, so without it the row order (and with it which reviews
# land in each random subsample, and the R bootstrap) can change from one run to the next.
df = con.execute(f"""SELECT review_id, game, studio, store, rating, version, posted_at, text
                     FROM reviews WHERE posted_at >= TIMESTAMPTZ '{SINCE}' ORDER BY review_id, store""").df()
con.close()

# The Canadian store mixes in French reviews (and a few Spanish ones elsewhere). Topic models and
# word statistics are language-specific, so non-English reviews are counted and set aside.
EN_FW = set("the and to is it this of you for my in that but not have with are so be can was on they me all if too very".split())
FR_FW = set("le la les des est pas que jeu vous une dans pour avec mais très je et c'est du au sur il plus ce qui ne".split())
ES_FW = set("el los las es que juego muy pero para con por una del se mi lo y".split())


def language(text):
    toks = re.findall(r"[a-zàâçéèêëîïôûùüÿñœ']+", text.lower())
    e = sum(t in EN_FW for t in toks)
    f = sum(t in FR_FW for t in toks)
    s_ = sum(t in ES_FW for t in toks)
    if max(f, s_) >= 2 and max(f, s_) > e:
        return "fr" if f >= s_ else "es"
    return "en"


df["lang"] = df.text.map(language)
lang_counts = df.lang.value_counts().to_dict()
print("languages:", lang_counts)
df = df[df.lang == "en"].reset_index(drop=True)

BRANDS = r"\b(candy crush( soda)?( saga)?|royal (match|kingdom)|toon blast|toy blast|match factory|gardenscapes?|homescapes?|" \
         r"playrix|dream games|peak games|king robert|candy|crush|soda|saga|royal|kingdom|king|blast|factory|scapes|austin)\b"
NORMALISE = [
    (r"[’`´]", "'"),
    (r"\b(power[\s-]?ups?|powerups?)\b", " powerups "),
    (r"\bboosters?\b", " boosters "),
    # one token for every spelling of "ad" (incl. the very common typo "adds"); whether a review means
    # misleading marketing or in-game interruptions is left to the words around it
    (r"\b(adverts?|advertisements?|advertis(e|ed|es|ing)|ads|ad|adds)\b", " ads "),
    (r"\b(lives|life)\b", " lives "),
    (r"\bcoins?\b", " coins "),
    (r"\blevels?\s*#?\d+", " level "),
    (r"\blevels\b", " level "),
    (r"\bupdat(e|es|ed|ing)\b", " update "),
    (r"\bimpossib(le|ly)\b", " impossible "),
    (r"\b(teams?)\b", " team "),
    (r"\b(events?)\b", " event "),
    (r"\b(crash(es|ed|ing)?|freez(e|es|ing)|froze)\b", " crash "),
    (r"\b(\w+)n't\b", r"\1nt"),
    (r"'", ""),
    (r"\d+", " "),
]
STOP = set(ENGLISH_STOP_WORDS) | set("""
game games play playing played plays app apps just really like get got gets getting one even also would could still much many
every will want wants wanted need needs make makes made go going goes way thing things lot lots think know im ive dont cant wont didnt
doesnt isnt thats youre theyre theres ill id hes shes us said say says use used using really pretty bit thats yes ok okay oh
day days now new match time times""".split())
# Overall-verdict words are kept out of the topic model: the star rating already carries the verdict,
# and topics should say what a review is *about*. Aspect words (hard, easy, boring, relaxing...) stay.
SENTIMENT = set("""
good great love loved loves lovely like likes liked fun best better amazing awesome nice addictive addicting addicted addiction
enjoy enjoyed enjoying enjoyable favorite favourite brilliant excellent perfect cool super wonderful fantastic recommend recommended
highly absolutely definitely totally ever stars star review reviews rating rate bad terrible horrible worst hate hated stupid
happy glad thanks thank awful sucks garbage trash pathetic disappointed disappointing beautiful wow""".split())


def clean(s):
    s = s.lower()
    for pat, rep in NORMALISE[:1]:
        s = re.sub(pat, rep, s)
    s = re.sub(BRANDS, " ", s)
    for pat, rep in NORMALISE[1:]:
        s = re.sub(pat, rep, s)
    return re.sub(r"\s+", " ", s).strip()


df["clean"] = df.text.map(clean)
TOKEN = re.compile(r"\b[a-z]{2,}\b")


def analyzer(text, drop=STOP | SENTIMENT):
    """tokens -> drop stop/verdict words -> collapse 'ads ads ads' -> unigrams + bigrams"""
    toks = [w for w in TOKEN.findall(text) if w not in drop]
    toks = [w for i, w in enumerate(toks) if i == 0 or w != toks[i - 1]]
    return toks + [f"{a} {b}" for a, b in zip(toks, toks[1:])]


tfidf = TfidfVectorizer(analyzer=analyzer, min_df=8, max_df=0.30, sublinear_tf=True)
X = tfidf.fit_transform(df.clean)
vocab = tfidf.get_feature_names_out()
keep = np.asarray(X.sum(axis=1)).ravel() > 0
print(f"{len(df)} reviews, {X.shape[1]} terms, {int((~keep).sum())} reviews empty after cleaning")

# binary doc-term matrix for coherence
Xb = (X > 0).astype(np.int8).tocsc()
df_counts = np.asarray(Xb.sum(axis=0)).ravel()
N = Xb.shape[0]


def npmi(top_idx):
    vals = []
    for i in range(len(top_idx)):
        for j in range(i + 1, len(top_idx)):
            a, b = top_idx[i], top_idx[j]
            co = Xb[:, a].multiply(Xb[:, b]).sum()
            if co == 0:
                vals.append(-1.0)
                continue
            p_ab, p_a, p_b = co / N, df_counts[a] / N, df_counts[b] / N
            vals.append(np.log(p_ab / (p_a * p_b)) / -np.log(p_ab))
    return float(np.mean(vals))


def top_terms(H, n=TOP):
    return [np.argsort(-h)[:n] for h in H]


def fit(Xm, k, seed, init):
    m = NMF(n_components=k, init=init, random_state=seed, max_iter=800, tol=1e-4)
    W = m.fit_transform(Xm)
    return m, W


rng = np.random.default_rng(7)
Xk = X[keep]
selection = []
for k in K_RANGE:
    ref, _ = fit(Xk, k, 0, "nndsvda")
    ref_top = [set(t) for t in top_terms(ref.components_)]
    scores = []
    for r in range(RUNS):
        idx = rng.choice(Xk.shape[0], int(0.8 * Xk.shape[0]), replace=False)
        m, _ = fit(Xk[idx], k, 100 + r, "random")
        run_top = [set(t) for t in top_terms(m.components_)]
        J = np.array([[len(a & b) / len(a | b) for b in run_top] for a in ref_top])
        ri, ci = linear_sum_assignment(-J)
        scores.append(J[ri, ci].mean())
    coh = np.mean([npmi(list(t)) for t in top_terms(ref.components_)])
    selection.append({"k": k, "stability": float(np.mean(scores)), "stability_sd": float(np.std(scores)), "npmi": float(coh)})
    print(f"K={k:>2}  stability={np.mean(scores):.3f} ±{np.std(scores):.3f}  NPMI={coh:.3f}")

if len(sys.argv) > 1:
    K = int(sys.argv[1])
else:
    best = max(selection, key=lambda s: s["stability"])
    K = best["k"]
print("chosen K =", K)

model, W = fit(Xk, K, 0, "nndsvda")
H = model.components_
topics = []
for i, idx in enumerate(top_terms(H, 15)):
    topics.append({"id": i, "terms": [vocab[j] for j in idx], "weights": [float(H[i, j]) for j in idx]})
    print(i, ", ".join(vocab[j] for j in idx[:12]))

shares = np.zeros((len(df), K))
row = W / np.maximum(W.sum(axis=1, keepdims=True), 1e-12)
shares[keep] = row
docs = df[["review_id", "game", "studio", "store", "rating"]].copy()
docs["is_empty"] = (~keep).astype(int)
for i in range(K):
    docs[f"t{i}"] = shares[:, i]
os.makedirs("data/processed", exist_ok=True)
docs.to_csv("data/processed/review_topics.csv", index=False)

# term counts per review (unigrams, same cleaning) for the R "fightin' words" analysis
cv = CountVectorizer(analyzer=lambda t: [w for w in TOKEN.findall(t) if w not in STOP], min_df=5)
C = cv.fit_transform(df.clean).tocoo()
terms = cv.get_feature_names_out()
pd.DataFrame({"review_id": df.review_id.values[C.row], "term": terms[C.col], "n": C.data}).to_csv(
    "data/processed/review_terms.csv", index=False)

prev_game = docs[docs.is_empty == 0].groupby("game")[[f"t{i}" for i in range(K)]].mean()
prev_rating = docs[docs.is_empty == 0].groupby("rating")[[f"t{i}" for i in range(K)]].mean()
summary = df.groupby("game").agg(n=("rating", "size"), mean_rating=("rating", "mean"),
                                 low_share=("rating", lambda r: (r <= 2).mean())).reset_index()
with open("results/topics.json", "w") as f:
    json.dump({"since": SINCE, "n_reviews": int(len(df)), "languages": lang_counts, "n_terms": int(X.shape[1]), "k": K,
               "selection": selection, "topics": topics,
               "prevalence_by_game": prev_game.reset_index().to_dict(orient="records"),
               "prevalence_by_rating": prev_rating.reset_index().to_dict(orient="records"),
               "games": summary.to_dict(orient="records")}, f, indent=1)
print("saved results/topics.json")
