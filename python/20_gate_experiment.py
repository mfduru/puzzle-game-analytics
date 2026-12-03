"""
20 · Does moving the first progress gate from level 30 to level 40 change retention?
     (Tactile · Cookie Cats, 90,189 players, randomised at install)

What makes this harder than the textbook version:
  1. The arms are not 50/50 (sample ratio mismatch, p < 0.01). We locate where the missing
     players are before trusting any effect.
  2. A gate can only touch players who reach it. Reaching level 30 needs >= 29 finished levels,
     so "played fewer than 29 rounds" is a split the treatment cannot move. That gives us
     a placebo group (the effect there must be zero) and a clean exposed group.
  3. Engagement (rounds) is heavy-tailed with one extreme outlier, so means are fragile;
     we look at the whole distribution instead.
"""
import json
import os

import duckdb
import numpy as np
from scipy import stats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
rng = np.random.default_rng(30_40)
B = 4000  # bootstrap resamples

con = duckdb.connect("data/processed/puzzle.duckdb", read_only=True)
df = con.execute("SELECT arm, rounds, d1, d7, could_reach_gate FROM cookie").df()
con.close()

A, T = "gate_30", "gate_40"
a = df[df.arm == A]
t = df[df.arm == T]
out = {"n": {A: int(len(a)), T: int(len(t))}}


def diff_ci(x, y):
    """difference in proportions x - y with a Wald CI, z-test p, and relative change"""
    p1, p2 = x.mean(), y.mean()
    se = np.sqrt(p1 * (1 - p1) / len(x) + p2 * (1 - p2) / len(y))
    pooled = (x.sum() + y.sum()) / (len(x) + len(y))
    se0 = np.sqrt(pooled * (1 - pooled) * (1 / len(x) + 1 / len(y)))
    z = (p1 - p2) / se0
    return {"p_control": p1, "p_treatment": p2, "diff": p1 - p2,
            "ci": [p1 - p2 - 1.96 * se, p1 - p2 + 1.96 * se],
            "p_value": 2 * stats.norm.sf(abs(z)), "relative": (p2 - p1) / p1,
            "n_control": int(len(x)), "n_treatment": int(len(y))}


def bayes(x, y, draws=200_000):
    """Beta(1,1) priors; probability that control (gate 30) retains better"""
    pa = rng.beta(1 + x.sum(), 1 + len(x) - x.sum(), draws)
    pt = rng.beta(1 + y.sum(), 1 + len(y) - y.sum(), draws)
    d = pa - pt
    return {"prob_gate30_better": float((d > 0).mean()), "cri": np.percentile(d, [2.5, 97.5]).tolist()}


# ── 1 · Sample ratio mismatch: is the 50/50 split real, and where are the missing players? ──
srm = {"chi2_p": float(stats.chisquare([len(a), len(t)]).pvalue),
       "gap": int(len(t) - len(a)), "share_gate30": len(a) / len(df)}
strata = []
for reach in (False, True):
    na, nt = int((a.could_reach_gate == reach).sum()), int((t.could_reach_gate == reach).sum())
    strata.append({"could_reach_gate": reach, "n_gate30": na, "n_gate40": nt, "gap": nt - na,
                   "binom_p": float(stats.binomtest(na, na + nt, 0.5).pvalue)})
srm["by_stratum"] = strata
bands = [(0, 0), (1, 9), (10, 19), (20, 28), (29, 39), (40, 49), (50, 99), (100, 199), (200, 10**7)]
srm["by_rounds"] = []
for lo, hi in bands:
    na = int(((a.rounds >= lo) & (a.rounds <= hi)).sum())
    nt = int(((t.rounds >= lo) & (t.rounds <= hi)).sum())
    srm["by_rounds"].append({"band": f"{lo}-{hi}" if hi < 10**6 else f"{lo}+", "n_gate30": na, "n_gate40": nt,
                             "share_gate30": na / (na + nt)})
out["srm"] = srm

# ── 2 · The gate's fingerprint in the rounds distribution ────────────────────────────────
MAXR = 150
ca = np.bincount(np.minimum(a.rounds, MAXR + 1), minlength=MAXR + 2)[: MAXR + 1] / len(a)
ct = np.bincount(np.minimum(t.rounds, MAXR + 1), minlength=MAXR + 2)[: MAXR + 1] / len(t)
# 3-round moving window so single-round noise does not dominate; per 1,000 players
k = 3
def smooth(v):
    return np.convolve(v, np.ones(k) / k, mode="same")
diff = (ca - ct) * 1000
se = np.sqrt(ca * (1 - ca) / len(a) + ct * (1 - ct) / len(t)) * 1000
out["fingerprint"] = {"rounds": list(range(MAXR + 1)),
                      "gate30_per_1000": (ca * 1000).round(4).tolist(),
                      "gate40_per_1000": (ct * 1000).round(4).tolist(),
                      "diff_per_1000_smoothed": smooth(diff).round(4).tolist(),
                      "se_smoothed": (np.sqrt(np.convolve(se**2, np.ones(k), mode="same")) / k).round(4).tolist()}
# cumulative view: share of players still playing past r rounds
sa = np.array([(a.rounds > r).mean() for r in range(MAXR + 1)])
st = np.array([(t.rounds > r).mean() for r in range(MAXR + 1)])
out["fingerprint"]["survival_gate30"] = sa.round(5).tolist()
out["fingerprint"]["survival_gate40"] = st.round(5).tolist()

# ── 3 · Retention effects ────────────────────────────────────────────────────────────────
eff = {}
for m in ("d1", "d7"):
    eff[m] = {"all": diff_ci(a[m], t[m]) | bayes(a[m], t[m])}
    for reach, name in ((True, "exposed"), (False, "placebo")):
        x, y = a[a.could_reach_gate == reach][m], t[t.could_reach_gate == reach][m]
        eff[m][name] = diff_ci(x, y) | bayes(x, y)
out["effects"] = eff

# SRM-robust whole-population effect. The gate cannot act on the placebo group, so the true
# population effect is (share of players who could reach the gate) x (effect among them).
# We estimate the share from gate 40, whose arm is complete, and bootstrap everything.
def robust_itt(a_, t_):
    ea, et = a_[a_[:, 2] == 1], t_[t_[:, 2] == 1]
    share = et.shape[0] / t_.shape[0]
    return share * (ea[:, 1].mean() - et[:, 1].mean())

arr_a = np.column_stack([a.d1, a.d7, a.could_reach_gate.astype(int)])
arr_t = np.column_stack([t.d1, t.d7, t.could_reach_gate.astype(int)])
point = robust_itt(arr_a, arr_t)
boots, boots_naive, boots_exp = [], [], []
for _ in range(B):
    ra = arr_a[rng.integers(0, len(arr_a), len(arr_a))]
    rt = arr_t[rng.integers(0, len(arr_t), len(arr_t))]
    boots.append(robust_itt(ra, rt))
    boots_naive.append(ra[:, 1].mean() - rt[:, 1].mean())
    ea, et = ra[ra[:, 2] == 1], rt[rt[:, 2] == 1]
    boots_exp.append(ea[:, 1].mean() - et[:, 1].mean())
boots = np.array(boots)
out["robust_itt_d7"] = {
    "estimate": point, "ci": np.percentile(boots, [2.5, 97.5]).tolist(),
    "p_value_bootstrap": float(2 * min((boots <= 0).mean(), (boots >= 0).mean())),
    "exposed_share": float(t.could_reach_gate.mean()),
    "naive_bootstrap_ci": np.percentile(boots_naive, [2.5, 97.5]).tolist(),
    "exposed_bootstrap_ci": np.percentile(boots_exp, [2.5, 97.5]).tolist(),
}

# Worst case: the 789-player gap was lost from gate 30 and could have any outcome at all.
gap = len(t) - len(a)
r30 = a.d7.sum()
lo_ = r30 / (len(a) + gap) - t.d7.mean()             # every missing player churned
hi_ = (r30 + gap) / (len(a) + gap) - t.d7.mean()     # every missing player retained
# plausible case: they look like gate-40 players who could not reach the gate
plaus_rate = t[~t.could_reach_gate].d7.mean()
mid_ = (r30 + gap * plaus_rate) / (len(a) + gap) - t.d7.mean()
out["worst_case_d7"] = {"gap": int(gap), "lower": lo_, "upper": hi_, "plausible": mid_,
                        "plausible_missing_rate": plaus_rate}

# Where does the textbook +0.82 pp go?  (a waterfall the report draws)
#   naive gap
#   - composition: gate 30 is missing low-engagement players, which lifts its average
#   - placebo noise: whatever gap remains among players who never met a gate (truly 0 by design)
#   = robust effect
share40 = t.could_reach_gate.mean()
exp_a, exp_t = a[a.could_reach_gate].d7.mean(), t[t.could_reach_gate].d7.mean()
plc_a, plc_t = a[~a.could_reach_gate].d7.mean(), t[~t.could_reach_gate].d7.mean()
reweighted = share40 * exp_a + (1 - share40) * plc_a - t.d7.mean()
out["waterfall_d7"] = {
    "naive": eff["d7"]["all"]["diff"],
    "composition": eff["d7"]["all"]["diff"] - reweighted,
    "reweighted": reweighted,
    "placebo_noise": (1 - share40) * (plc_a - plc_t),
    "robust": share40 * (exp_a - exp_t),
}

# How big would a clean re-run need to be to detect the robust effect with 80% power?
p_e = (exp_a + exp_t) / 2
d_e = exp_a - exp_t
n_exposed_per_arm = (stats.norm.ppf(0.975) + stats.norm.ppf(0.8)) ** 2 * 2 * p_e * (1 - p_e) / d_e**2
out["rerun"] = {"exposed_per_arm": float(n_exposed_per_arm),
                "installs_total": float(2 * n_exposed_per_arm / share40),
                "vs_original": float(2 * n_exposed_per_arm / share40 / len(df))}

# The gate's fingerprint, exposed players only (both arms complete here), 5-round bins
edges = list(range(29, 151, 5)) + [10**9]
ea_r = a[a.could_reach_gate].rounds.to_numpy()
et_r = t[t.could_reach_gate].rounds.to_numpy()
ha, _ = np.histogram(ea_r, edges)
ht, _ = np.histogram(et_r, edges)
fa, ft = ha / len(ea_r), ht / len(et_r)
se_b = np.sqrt(fa * (1 - fa) / len(ea_r) + ft * (1 - ft) / len(et_r))
out["fingerprint_exposed"] = {
    "bins": [f"{edges[i]}-{edges[i + 1] - 1}" if edges[i + 1] < 10**8 else f"{edges[i]}+" for i in range(len(edges) - 1)],
    "start": edges[:-1],
    "gate30_per_1000": (fa * 1000).round(2).tolist(), "gate40_per_1000": (ft * 1000).round(2).tolist(),
    "diff_per_1000": ((fa - ft) * 1000).round(2).tolist(), "ci95": (1.96 * se_b * 1000).round(2).tolist(),
}

# ── 4 · Engagement (rounds) ──────────────────────────────────────────────────────────────
qs = np.array([0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95])
ga, gt = a.rounds.to_numpy(), t.rounds.to_numpy()
qte = np.quantile(ga, qs) - np.quantile(gt, qs)
qb = np.empty((1000, len(qs)))
for i in range(1000):
    qb[i] = np.quantile(rng.choice(ga, len(ga)), qs) - np.quantile(rng.choice(gt, len(gt)), qs)
out["engagement"] = {
    "mean": {A: float(ga.mean()), T: float(gt.mean())},
    "mean_without_top_outlier": {A: float(np.sort(ga)[:-1].mean()), T: float(gt.mean())},
    "median": {A: float(np.median(ga)), T: float(np.median(gt))},
    "max": {A: int(ga.max()), T: int(gt.max())},
    "mann_whitney_p": float(stats.mannwhitneyu(ga, gt).pvalue),
    "qte": {"q": qs.tolist(), "diff": qte.tolist(), "lo": np.percentile(qb, 2.5, axis=0).tolist(),
            "hi": np.percentile(qb, 97.5, axis=0).tolist()},
}

# ── 5 · Power: what could this test have detected? ──────────────────────────────────────
def mde(p, n1, n2, alpha=0.05, power=0.8):
    return (stats.norm.ppf(1 - alpha / 2) + stats.norm.ppf(power)) * np.sqrt(p * (1 - p) * (1 / n1 + 1 / n2))
out["power"] = {
    "mde_d1_all": mde(a.d1.mean(), len(a), len(t)), "mde_d7_all": mde(a.d7.mean(), len(a), len(t)),
    "mde_d7_exposed": mde(a[a.could_reach_gate].d7.mean(), int(a.could_reach_gate.sum()), int(t.could_reach_gate.sum())),
}

# ── 6 · Business translation ─────────────────────────────────────────────────────────────
per = 100_000
out["per_100k_installs"] = {"d7_players_lost_naive": eff["d7"]["all"]["diff"] * per,
                            "d7_players_lost_robust": point * per,
                            "d7_players_lost_robust_ci": [x * per for x in out["robust_itt_d7"]["ci"]]}

os.makedirs("results", exist_ok=True)
with open("results/gate.json", "w") as f:
    json.dump(out, f, indent=2, default=float)

# ── console summary ──────────────────────────────────────────────────────────────────────
pp = lambda x: f"{100 * x:+.2f} pp"
print(f"SRM p={srm['chi2_p']:.4f} gap={srm['gap']}  by stratum:", [(s['could_reach_gate'], s['gap'], round(s['binom_p'], 4)) for s in strata])
for m in ("d1", "d7"):
    for g in ("all", "exposed", "placebo"):
        e = eff[m][g]
        print(f"{m} {g:>8}: {e['p_control']:.4f} vs {e['p_treatment']:.4f}  diff {pp(e['diff'])} "
              f"CI [{pp(e['ci'][0])}, {pp(e['ci'][1])}] p={e['p_value']:.4f}  P(30 better)={e['prob_gate30_better']:.3f}  n={e['n_control']}/{e['n_treatment']}")
r = out["robust_itt_d7"]
print(f"robust ITT d7: {pp(r['estimate'])} CI [{pp(r['ci'][0])}, {pp(r['ci'][1])}] p_boot={r['p_value_bootstrap']:.4f}  exposed share={r['exposed_share']:.3f}")
w = out["worst_case_d7"]
print(f"worst case d7 diff: [{pp(w['lower'])}, {pp(w['upper'])}]  plausible {pp(w['plausible'])}")
print("QTE:", dict(zip(qs.round(2), np.round(qte, 1))))
print("power:", {k: round(v * 100, 2) for k, v in out["power"].items()})
print("per 100k:", out["per_100k_installs"])
