# 10 · How hard is each level, really?  (King · Candy Crush Saga, episode 2)
#
# The classic way to rate difficulty is wins / attempts per level. That number mixes two things:
# how hard the level is and *who* is playing it. Players who reach level 15 within the week are
# not a random sample, and players who are stuck pile up hundreds of attempts.
#
# So we fit an item-response (Rasch-type) model, the same family used to calibrate exam questions:
#   wins_ij ~ Binomial(attempts_ij, p_ij),  logit(p_ij) = skill_i - difficulty_j,
#   skill_i ~ Normal(0, sigma^2)
# and read difficulty for a *typical* player (skill = 0) and for weak / strong players.

suppressMessages({
  library(data.table)
  library(lme4)
  library(jsonlite)
})
set.seed(2014)
args <- commandArgs(trailingOnly = FALSE)
root <- normalizePath(file.path(dirname(sub("--file=", "", args[grep("--file=", args)])), ".."))
setwd(root)

d <- fread("data/processed/candy.csv")
qc_counts <- d[, .N, by = qc]
ok <- d[qc == "ok"]
ok[, `:=`(fails = attempts - wins, level_f = factor(level), obs = .I)]

## 1 · Naive difficulty -------------------------------------------------------------------
naive <- ok[, .(attempts = sum(attempts), wins = sum(wins), players = uniqueN(player_id)), by = level][order(level)]
naive[, p_naive := wins / attempts]
naive[, `:=`(lo = p_naive - 1.96 * sqrt(p_naive * (1 - p_naive) / attempts),
             hi = p_naive + 1.96 * sqrt(p_naive * (1 - p_naive) / attempts))]

## 2 · Item-response models ----------------------------------------------------------------
ctrl <- glmerControl(optimizer = "bobyqa", optCtrl = list(maxfun = 2e5))
t0 <- Sys.time()
m1 <- glmer(cbind(wins, fails) ~ 0 + level_f + (1 | player_id), data = ok, family = binomial, control = ctrl)
fit_secs <- as.numeric(difftime(Sys.time(), t0, units = "secs"))
m2 <- glmer(cbind(wins, fails) ~ 0 + level_f + (1 | player_id) + (1 | obs), data = ok, family = binomial, control = ctrl)
m0 <- glm(cbind(wins, fails) ~ 0 + level_f, data = ok, family = binomial)   # no player effect

pearson_disp <- function(m) sum(residuals(m, type = "pearson")^2) / df.residual(m)
models <- data.table(
  model = c("level only (naive GLM)", "level + player skill (Rasch)", "Rasch + extra day-level noise"),
  aic = c(AIC(m0), AIC(m1), AIC(m2)),
  bic = c(BIC(m0), BIC(m1), BIC(m2)),
  dispersion = c(pearson_disp(m0), pearson_disp(m1), pearson_disp(m2))
)
print(models)

# Main model = m2: it has the lowest AIC/BIC and its Pearson dispersion is ~1, i.e. the extra
# player-day term soaks up what aggregated daily counts add (boosters, a good or bad day, ...).
# Level difficulty below is for a typical player on a typical day.
main <- m2
sigma_m1 <- attr(VarCorr(m1)$player_id, "stddev")[[1]]
sigma1 <- attr(VarCorr(main)$player_id, "stddev")[[1]]
sigma_day <- attr(VarCorr(main)$obs, "stddev")[[1]]
# Intervals for the two spreads: profiling the lme4 likelihood takes far too long with ~23k random
# effects, so we refit the identical model in glmmTMB (an independent implementation) and use its
# standard errors on the log-sd scale. Its level estimates double as a cross-check of lme4.
suppressMessages(library(glmmTMB))
tmb <- glmmTMB(cbind(wins, fails) ~ 0 + level_f + (1 | player_id) + (1 | obs), data = ok, family = binomial)
th <- tmb$sdr$par.fixed[names(tmb$sdr$par.fixed) == "theta"]
th_se <- sqrt(diag(tmb$sdr$cov.fixed))[names(tmb$sdr$par.fixed) == "theta"]
# glmmTMB orders the random-effect terms as written: player_id first, then obs
sigma_ci <- exp(th[1] + c(-1.96, 1.96) * th_se[1])
sigma_day_ci <- exp(th[2] + c(-1.96, 1.96) * th_se[2])
tmb_check <- list(player_sd = exp(th[1]), day_sd = exp(th[2]),
                  max_abs_diff_level_logit = max(abs(fixef(tmb)$cond - fixef(main))))
cat("player skill sd (logit):", round(sigma1, 3), " CI:", round(sigma_ci, 3),
    " | day-level sd:", round(sigma_day, 3), " CI:", round(sigma_day_ci, 3), "\n")
cat("glmmTMB cross-check:", unlist(lapply(tmb_check, round, 4)), "\n")

z10 <- qnorm(0.10); z90 <- qnorm(0.90)
fe <- fixef(main); se <- sqrt(diag(vcov(main)))
lvl <- data.table(level = 1:15, b = as.numeric(fe), se = as.numeric(se))
lvl[, `:=`(p50 = plogis(b), p50_lo = plogis(b - 1.96 * se), p50_hi = plogis(b + 1.96 * se),
           p10 = plogis(b + z10 * sigma1), p90 = plogis(b + z90 * sigma1))]

# uncertainty for the weak/strong-player curves: draw fixed effects and sigma together
# (sigma from its profile interval, treated as roughly normal on the log scale)
draws <- 4000
B <- MASS::mvrnorm(draws, fe, as.matrix(vcov(main)))
log_sig_sd <- if (all(is.finite(sigma_ci))) (log(sigma_ci[2]) - log(sigma_ci[1])) / (2 * 1.96) else 0.05
S <- exp(rnorm(draws, log(sigma1), log_sig_sd))
q <- function(x) quantile(x, c(0.025, 0.975))
lvl[, c("p10_lo", "p10_hi") := as.data.table(t(sapply(1:15, function(j) q(plogis(B[, j] + z10 * S)))))]
lvl[, c("p90_lo", "p90_hi") := as.data.table(t(sapply(1:15, function(j) q(plogis(B[, j] + z90 * S)))))]
lvl <- merge(lvl, naive[, .(level, p_naive, naive_lo = lo, naive_hi = hi, attempts, wins, players)], by = "level")

# the simpler Rasch model (no day term), kept as a robustness check
fe1 <- fixef(m1)
lvl[, p50_m1 := plogis(as.numeric(fe1))]

## 3 · Who reaches the late levels? (selection the naive number ignores) --------------------
re <- ranef(main, condVar = FALSE)$player_id
skills <- data.table(player_id = rownames(re), skill = re[, 1])
pl <- ok[, .(max_level = max(level), levels_seen = uniqueN(level)), by = player_id]
skills <- merge(skills, pl, by = "player_id")
# group by the furthest level the player was seen on this week
skills[, band := cut(max_level, c(0, 4, 8, 12, 14, 15), labels = c("1-4", "5-8", "9-12", "13-14", "15"))]
by_band <- skills[, .(players = .N, mean_skill = mean(skill), se = sd(skill) / sqrt(.N)), by = band][order(band)]
# translate skill into "chance to beat an average level-difficulty" for readability
by_band[, p_at_median_level := plogis(median(lvl$b) + mean_skill)]
print(by_band)

## 4 · Sensitivity: the 124 impossible rows and replays of already-won levels ----------------
d_fix <- copy(d[qc != "empty_row"])
d_fix[wins > attempts, attempts := wins]
d_fix[, `:=`(fails = attempts - wins, level_f = factor(level))]
d_fix[, obs := .I]
m_fix <- glmer(cbind(wins, fails) ~ 0 + level_f + (1 | player_id) + (1 | obs), data = d_fix, family = binomial, control = ctrl)
no_rep <- ok[wins <= 1]
no_rep[, obs := .I]
m_norep <- glmer(cbind(wins, fails) ~ 0 + level_f + (1 | player_id) + (1 | obs), data = no_rep, family = binomial, control = ctrl)
sens <- data.table(
  check = c("repair impossible rows (attempts := wins)", "drop rows with 2+ wins (replays)", "drop the day-level term (plain Rasch)"),
  rows = c(nrow(d_fix), nrow(no_rep), nrow(ok)),
  max_abs_diff_pp = c(max(abs(plogis(fixef(m_fix)) - lvl$p50)), max(abs(plogis(fixef(m_norep)) - lvl$p50)),
                      max(abs(lvl$p50_m1 - lvl$p50))) * 100,
  rank_corr = c(cor(fixef(m_fix), fe, method = "spearman"), cor(fixef(m_norep), fe, method = "spearman"),
                cor(fe1, fe, method = "spearman"))
)
print(sens)

## 5 · What the curve means for a player with 5 lives ----------------------------------------
# Classic Candy Crush rules: 5 lives, one lost per failed attempt, one regenerates every 30 min.
# We assume a player resumes the moment a life is back, so this is a *lower bound* on waiting.
sim_episode <- function(p, n = 20000, minutes_per_try = 3, max_lives = 5, regen = 30) {
  out <- matrix(NA_real_, n, 3)
  for (k in seq_len(n)) {
    t <- 0; lives <- max_lives; pending <- numeric(0); tries <- 0; wait <- 0
    for (j in seq_along(p)) {
      repeat {
        # regenerate lives whose timers have run out
        if (length(pending)) { back <- pending <= t; lives <- min(max_lives, lives + sum(back)); pending <- pending[!back] }
        if (lives == 0) { nxt <- min(pending); wait <- wait + (nxt - t); t <- nxt; next }
        tries <- tries + 1; t <- t + minutes_per_try
        if (runif(1) < p[j]) break
        lives <- lives - 1
        pending <- c(pending, if (length(pending)) max(max(pending), t) + regen else t + regen)
      }
    }
    out[k, ] <- c(tries, wait / 60, t / 60)
  }
  colnames(out) <- c("tries", "wait_h", "total_h")
  out
}
pct <- c(0.10, 0.25, 0.50, 0.75, 0.90)
lives <- rbindlist(lapply(pct, function(pp) {
  p <- plogis(lvl$b + qnorm(pp) * sigma1)
  s <- sim_episode(p, n = 4000)
  data.table(skill_percentile = pp * 100,
             expected_tries = sum(1 / p),
             tries_median = median(s[, "tries"]),
             wait_h_median = median(s[, "wait_h"]), wait_h_p90 = quantile(s[, "wait_h"], 0.9),
             total_h_median = median(s[, "total_h"]),
             hardest_level = which.min(p), hardest_p = min(p))
}))
print(lives)

## 6 · Save -----------------------------------------------------------------------------------
out <- list(
  data = list(rows = nrow(d), rows_used = nrow(ok), players = uniqueN(ok$player_id),
              attempts = sum(ok$attempts), wins = sum(ok$wins),
              qc = setNames(as.list(qc_counts$N), qc_counts$qc),
              days = as.character(range(d$dt))),
  models = models,
  sigma = list(estimate = sigma1, ci = sigma_ci, day_sd = sigma_day, day_sd_ci = sigma_day_ci,
               plain_rasch_estimate = sigma_m1),
  fit_seconds = fit_secs,
  glmmtmb_check = tmb_check,
  levels = lvl,
  selection = by_band,
  sensitivity = sens,
  lives = lives
)
dir.create("results", showWarnings = FALSE)
write_json(out, "results/difficulty.json", auto_unbox = TRUE, digits = NA, pretty = TRUE)
cat("saved results/difficulty.json\n")
