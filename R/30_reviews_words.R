# 30 · Which words separate angry players from happy ones, and what does each game get blamed for?
#
# "Fightin' Words" (Monroe, Colaresi & Quinn 2008, Political Analysis): log-odds ratios with an
# informative Dirichlet prior. Raw frequency lists are dominated by common words and raw log-odds by
# rare ones; the prior shrinks both, and the z-score says how sure we are a word belongs to one side.
#
# Then an ordinal (proportional-odds) regression: how many stars is a review about each topic worth,
# holding the game and the storefront fixed?

suppressMessages({
  library(data.table)
  library(MASS)
  library(jsonlite)
})
args <- commandArgs(trailingOnly = FALSE)
root <- normalizePath(file.path(dirname(sub("--file=", "", args[grep("--file=", args)])), ".."))
setwd(root)

docs <- fread("data/processed/review_topics.csv")
terms <- fread("data/processed/review_terms.csv")
terms <- merge(terms, docs[, .(review_id, game, rating)], by = "review_id")
# Document frequency: a review votes once per word. Raw counts let one review that repeats
# "download" 381 times become Royal Match's top complaint; presence counts cannot be gamed that way.
terms[, n := 1L]

## 1 · Fightin' words -----------------------------------------------------------------------
# one-vs-rest log-odds with the pooled counts as an empirical-Bayes prior
fightin <- function(dt, group_col) {
  counts <- dt[, .(y = sum(n)), by = c("term", group_col)]
  setnames(counts, group_col, "g")
  wide <- dcast(counts, term ~ g, value.var = "y", fill = 0)
  groups <- setdiff(names(wide), "term")
  alpha <- rowSums(wide[, ..groups])
  a0 <- sum(alpha)
  res <- rbindlist(lapply(groups, function(g) {
    y1 <- wide[[g]]; y2 <- alpha - y1
    n1 <- sum(y1); n2 <- sum(y2)
    d <- log((y1 + alpha) / (n1 + a0 - y1 - alpha)) - log((y2 + alpha) / (n2 + a0 - y2 - alpha))
    v <- 1 / (y1 + alpha) + 1 / (y2 + alpha)
    data.table(group = g, term = wide$term, n = y1, total = alpha, log_odds = d, z = d / sqrt(v))
  }))
  res[order(group, -z)]
}

terms[, side := fifelse(rating <= 2, "low", fifelse(rating >= 4, "high", NA_character_))]
lh <- fightin(terms[!is.na(side)], "side")
low_words <- lh[group == "low" & total >= 25][order(-z)][1:40]
high_words <- lh[group == "high" & total >= 25][order(-z)][1:40]
print(low_words[1:25, .(term, n, z = round(z, 1))])
print(high_words[1:25, .(term, n, z = round(z, 1))])

# what each game's *unhappy* players say that other games' unhappy players do not
by_game <- fightin(terms[rating <= 2], "game")
game_words <- by_game[total >= 15 & n >= 8][order(group, -z)][, head(.SD, 12), by = group]
print(game_words[, .(words = paste(term, collapse = ", ")), by = group])

## 2 · Stars per topic: proportional-odds regression ---------------------------------------
tcols <- grep("^t[0-9]+$", names(docs), value = TRUE)
labels <- fromJSON("results/topic_labels.json")
d <- docs[is_empty == 0]
d[, `:=`(rating_f = factor(rating, ordered = TRUE), game = factor(game), store = factor(store))]
ref <- labels$reference                         # shares sum to 1: one topic is the baseline
rhs <- paste(c(setdiff(tcols, ref), "game", "store"), collapse = " + ")
fit <- polr(as.formula(paste("rating_f ~", rhs)), data = d, Hess = TRUE)
co <- coef(summary(fit))

# expected stars for a review entirely about topic k, averaged over the real game/store mix
expected_stars <- function(k) {
  nd <- copy(d)
  for (tc in tcols) nd[[tc]] <- 0
  nd[[k]] <- 1
  pr <- predict(fit, newdata = nd, type = "probs")
  mean(pr %*% 1:5)
}
stars <- data.table(topic = tcols, expected_stars = sapply(tcols, expected_stars))
# simple bootstrap for intervals (refit on resampled reviews)
set.seed(5)
boot <- replicate(200, {
  b <- d[sample(.N, .N, replace = TRUE)]
  f <- try(polr(as.formula(paste("rating_f ~", rhs)), data = b), silent = TRUE)
  if (inherits(f, "try-error")) return(rep(NA, length(tcols)))
  sapply(tcols, function(k) {
    nd <- copy(b); for (tc in tcols) nd[[tc]] <- 0; nd[[k]] <- 1
    mean(predict(f, newdata = nd, type = "probs") %*% 1:5)
  })
})
stars[, `:=`(lo = apply(boot, 1, quantile, 0.025, na.rm = TRUE), hi = apply(boot, 1, quantile, 0.975, na.rm = TRUE))]
stars <- merge(stars, data.table(topic = names(labels$names), label = unlist(labels$names)), by = "topic")
print(stars[order(expected_stars)])

# prevalence of each topic by game, with standard errors
prev <- melt(d[, c("game", tcols), with = FALSE], id.vars = "game", variable.name = "topic", value.name = "share")
prev <- prev[, .(share = mean(share), se = sd(share) / sqrt(.N), n = .N), by = .(game, topic)]

write_json(list(low_words = low_words, high_words = high_words, game_words = game_words,
                stars = stars, prevalence = prev, n_reviews_model = nrow(d),
                polr = data.table(term = rownames(co), estimate = co[, 1], se = co[, 2])),
           "results/words.json", auto_unbox = TRUE, digits = NA, pretty = TRUE)
cat("saved results/words.json\n")
