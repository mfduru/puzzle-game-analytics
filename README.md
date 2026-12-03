# Puzzle game data study

**Players forgive a hard level. They punish pressure to pay.**

This study looks at four public datasets on mobile puzzle games. It uses the methods of a studio
analytics team: SQL for the data layer, R for the statistical models, and Python for the experiment
analysis, the text mining and the report. Everything ends in one page,
[`report/index.html`](report/index.html). The page works offline. It has English and Turkish text,
light and dark themes, and a table view for every chart.

The study is online at <https://duruunalan.com/puzzle/> (Turkish: <https://duruunalan.com/puzzle/tr/>).
The cleaned data behind every chart is one Excel file,
[`puzzle_game_data.xlsx`](https://duruunalan.com/puzzle/puzzle_game_data.xlsx), with a README sheet on
sources, terms and cleaning. It holds no review text.

## Findings

- **The best known mobile A/B test shrinks by more than half.** In Cookie Cats (Tactile, 90,189
  players), moving the first gate from level 30 to level 40 is usually said to cost **+0.82 pp** of
  day 7 retention. The two groups are not the same size (sample ratio mismatch, p = 0.009). The whole
  imbalance is among players who quit before they could reach a gate. After correcting for this, the
  effect is **+0.36 pp** (p = 0.08), and its 95% interval includes zero. Group mix explains 35% of the
  raw gap and placebo noise 21%. The remaining 44% is the corrected effect. The gate still acts where
  it should: among players who could reach a gate, 30 more per 1,000 in the gate 30 group stop in
  rounds 34 to 43.
- **Difficulty depends on the player.** A Rasch model fitted as a binomial mixed model covers 6,777
  Candy Crush players (levels 1 to 15, January 2014). On level 15, a player in the bottom 10% of skill
  needs about 65 tries. A typical player needs 30, and a player in the top 10% needs 15. That is a
  **4.4×** spread, and a single win rate per level hides it. The naive rate also makes late levels look
  easier, because only stronger players get there.
- **What players punish.** The study uses 9,835 English App Store reviews of eight puzzle games from
  the last 12 months. A review about pressure to pay has an expected rating of **1.8★**. A review about
  ads that show a different game gets **1.6★**. A review about hard levels still gets **2.6★**. The
  average written review is 3.0★ (ordinal regression with game and country held fixed). "impossible"
  marks unhappy reviews (z 4.9), but "challenging" is a happy word (z 6.5).
- **The market.** On 3 December 2026, puzzle games held **31.5%** of top 100 grossing game slots
  across 47 App Store countries. Studios based in Türkiye held 8.0% of those slots, and 99% of their
  slots were puzzle games. Dream Games alone held 39 of the 470 top 10 slots.

## Data

| Source | What | Size |
|---|---|---|
| King, Candy Crush Saga, [OpenML 43471](https://www.openml.org/search?type=data&id=43471) | attempts and wins per player, day and level; episode 2, 1 to 7 January 2014 | 6,777 players |
| Tactile, Cookie Cats A/B test, [public copy](https://github.com/robguilarr/ab_testing_cookie_cats) | gate at level 30 or 40, rounds played, day 1 and day 7 retention | 90,189 players |
| Apple App Store top grossing feeds (games genre 6014, puzzle genre 7012) | top 100 per country | 47 countries, 9,399 rows |
| Apple App Store lookup and customer review feeds | lifetime ratings; the 500 newest reviews per game in US, GB, CA, AU | 15,830 reviews |

The App Store data is a snapshot taken on 3 December 2026 from Apple's public JSON feeds. No login
and no HTML scraping were used. Reviewer names and profile links are dropped as the data arrives and
are never written to disk.

## Pipeline

| Step | Language | File | What it does | Writes |
|---|---|---|---|---|
| 01 | Python (standard library) | `python/01_collect_appstore.py` | charts, ratings and reviews from Apple's feeds | `data/raw/appstore/*.jsonl` |
| 02 | SQL (DuckDB) | `sql/01_build.sql`, run by `python/02_build_db.py` | typed tables; suspicious rows get a quality flag and stay in the data | `data/processed/puzzle.duckdb` |
| 10 | R | `R/10_difficulty_irt.R` | Rasch model as a mixed model in lme4, checked in glmmTMB; selection check; lives simulation | `results/difficulty.json` |
| 20 | Python | `python/20_gate_experiment.py` | group size checks, placebo group, corrected effect with bootstrap, where players stop, power | `results/gate.json` |
| 30 | Python | `python/30_reviews_topics.py` | weighted word counts and NMF; number of topics chosen by stability, with NPMI coherence | `results/topics.json` |
| 30 | R | `R/30_reviews_words.R` | Fightin' Words on document frequency; ordinal regression of stars on topics | `results/words.json` |
| 40 | Python | `python/40_market.py` | chart shares by genre, studio and country | `results/market.json` |
| 90 | Python | `python/90_build_report.py` | computes every number in the text, in both languages, and fills `report/template.html`; writes one page per language for the site, with search engine tags and every number already in the HTML | `report/index.html`, `report/site/puzzle/` |
| 91 | Python | `python/91_og_images.py` | link preview images (1200 x 630) in the site's font | `report/site/puzzle/og_*.png` |
| 92 | Python | `python/92_export_excel.py` | the cleaned data as one Excel file: README, a column dictionary, seven sheets, no review text | `report/site/puzzle/puzzle_game_data.xlsx` |

`results/*.log` keep the console output of each model run, including the model comparison tables.

## Run it

```bash
conda env create -f environment.yml
conda activate puzzle-game-analytics
./run_all.sh
```

`./run_all.sh` downloads the two game datasets if they are missing. It reuses the App Store snapshot
in `data/raw/appstore` when there is one, then rebuilds every result, the report and the Excel file.
To update the site, copy `report/site/puzzle/` to `frontend/public/puzzle/` in the site repository and deploy.
`./run_all.sh --fresh` collects today's charts and reviews instead.

## Reproducibility

- Seeds are fixed (`set.seed` in both R scripts, `random_state` for NMF, `PYTHONHASHSEED=0`, 4,000
  bootstrap resamples). A run on the same snapshot gives the same numbers.
- A `--fresh` run changes the charts, the reviews and so the topics. After one, read
  `results/topics.json` and rename the topics in `results/topic_labels.json`. The names are written by
  hand after reading each topic's top words. Then check which two topics the hero chart highlights in
  `report/template.html`. Also reread the Turkish text, because a few case endings after numbers are
  matched by hand to the current values.

## Limits

- Candy Crush covers one episode in one week of 2014. Cookie Cats is a single test from one studio.
- App Store reviews overrepresent strong feelings. The feed returns at most 500 reviews per game and
  country.
- Chart ranks show revenue position. They do not show revenue.

## Methods

| Method | Used for | Reference |
|---|---|---|
| Rasch model fitted as a binomial mixed model | level difficulty and player skill | Rasch 1960; De Boeck et al. 2011; Bates et al. 2015 |
| Random effect for each observation | overdispersion: good and bad days | Harrison 2014 |
| Second fit in another package | checking the difficulty model | Brooks et al. 2017 |
| Simulation of the lives rule | waiting time for lives | own model, see Limits |
| Sample ratio test (chi squared and binomial tests) | group sizes in Cookie Cats | Fabijan et al. 2019 |
| Triggered analysis: effect among exposed players, scaled to all players | corrected gate effect | Deng and Hu 2015; Kohavi et al. 2020 |
| Negative control group | players who never met a gate (placebo) | Lipsitch et al. 2010 |
| Bootstrap intervals | gate effect and expected stars | Efron and Tibshirani 1993 |
| Beta binomial model | chance that gate 30 is better | Gelman et al. 2013 |
| Power and minimum detectable effect | size of a new test | Kohavi et al. 2020 |
| Term weighting and nonnegative matrix factorisation (NMF) | review topics | Salton and Buckley 1988; Lee and Seung 1999 |
| Number of topics by stability, runs matched with the Hungarian algorithm | choosing K | Greene et al. 2014; Kuhn 1955 |
| Topic coherence (NPMI) | a second check on K | Bouma 2009; Lau et al. 2014 |
| Fightin' Words: log odds with an informative Dirichlet prior | words of unhappy and happy reviews | Monroe et al. 2008 |
| Ordinal regression (proportional odds) | expected stars by topic | McCullagh 1980; Venables and Ripley 2002 |

## References

Paper and book titles are given as published.

**Data**

- Apple. App Store RSS feeds: top grossing games (genre 6014), Puzzle chart (genre 7012) and customer
  reviews. Collected 3 December 2026.
- Apple. *iTunes Search API*. Lookup endpoint for ratings, versions and release dates.
  <https://performance-partners.apple.com/search-api>
- Candy Crush Saga level data. OpenML dataset 43471, credited to DataCamp.
  <https://www.openml.org/search?type=data&id=43471>
- Cookie Cats A/B test data (Tactile Entertainment). Public copy used here:
  <https://github.com/robguilarr/ab_testing_cookie_cats>
- Vanschoren, J., van Rijn, J. N., Bischl, B. & Torgo, L. (2013). *OpenML: networked science in
  machine learning*. SIGKDD Explorations 15(2). <https://doi.org/10.1145/2641190.2641198>

**Methods**

- Bates, D., Mächler, M., Bolker, B. & Walker, S. (2015). *Fitting Linear Mixed-Effects Models Using
  lme4*. Journal of Statistical Software 67(1). <https://doi.org/10.18637/jss.v067.i01>
- Bouma, G. (2009). *Normalized (Pointwise) Mutual Information in Collocation Extraction*. Proceedings
  of GSCL 2009.
- Brooks, M. E. et al. (2017). *glmmTMB Balances Speed and Flexibility Among Packages for
  Zero-inflated Generalized Linear Mixed Modeling*. The R Journal 9(2).
  <https://doi.org/10.32614/RJ-2017-066>
- De Boeck, P. et al. (2011). *The Estimation of Item Response Models with the lmer Function from the
  lme4 Package in R*. Journal of Statistical Software 39(12). <https://doi.org/10.18637/jss.v039.i12>
- Deng, A. & Hu, V. (2015). *Diluted Treatment Effect Estimation for Trigger Analysis in Online
  Controlled Experiments*. Proceedings of WSDM 2015. <https://doi.org/10.1145/2684822.2685307>
- Efron, B. & Tibshirani, R. J. (1993). *An Introduction to the Bootstrap*. Chapman & Hall.
  <https://doi.org/10.1201/9780429246593>
- Fabijan, A. et al. (2019). *Diagnosing Sample Ratio Mismatch in Online Controlled Experiments: A
  Taxonomy and Rules of Thumb for Practitioners*. Proceedings of KDD 2019.
  <https://doi.org/10.1145/3292500.3330722>
- Gelman, A. et al. (2013). *Bayesian Data Analysis*, 3rd edition. CRC Press.
  <https://doi.org/10.1201/b16018>
- Greene, D., O'Callaghan, D. & Cunningham, P. (2014). *How Many Topics? Stability Analysis for Topic
  Models*. ECML PKDD 2014, Lecture Notes in Computer Science 8724.
  <https://doi.org/10.1007/978-3-662-44848-9_32>
- Harrison, X. A. (2014). *Using observation-level random effects to model overdispersion in count
  data in ecology and evolution*. PeerJ 2, e616. <https://doi.org/10.7717/peerj.616>
- Kohavi, R., Tang, D. & Xu, Y. (2020). *Trustworthy Online Controlled Experiments: A Practical Guide
  to A/B Testing*. Cambridge University Press. <https://doi.org/10.1017/9781108653985>
- Kuhn, H. W. (1955). *The Hungarian method for the assignment problem*. Naval Research Logistics
  Quarterly 2. <https://doi.org/10.1002/nav.3800020109>
- Lau, J. H., Newman, D. & Baldwin, T. (2014). *Machine Reading Tea Leaves: Automatically Evaluating
  Topic Coherence and Topic Model Quality*. Proceedings of EACL 2014.
  <https://doi.org/10.3115/v1/E14-1056>
- Lee, D. D. & Seung, H. S. (1999). *Learning the parts of objects by non-negative matrix
  factorization*. Nature 401. <https://doi.org/10.1038/44565>
- Lipsitch, M., Tchetgen Tchetgen, E. & Cohen, T. (2010). *Negative Controls: A Tool for Detecting
  Confounding and Bias in Observational Studies*. Epidemiology 21(3).
  <https://doi.org/10.1097/EDE.0b013e3181d61eeb>
- McCullagh, P. (1980). *Regression Models for Ordinal Data*. Journal of the Royal Statistical
  Society, Series B 42(2). <https://doi.org/10.1111/j.2517-6161.1980.tb01109.x>
- Monroe, B. L., Colaresi, M. P. & Quinn, K. M. (2008). *Fightin' Words: Lexical Feature Selection
  and Evaluation for Identifying the Content of Political Conflict*. Political Analysis 16(4).
  <https://doi.org/10.1093/pan/mpn018>
- Rasch, G. (1960). *Probabilistic Models for Some Intelligence and Attainment Tests*. Danish
  Institute for Educational Research, Copenhagen.
- Salton, G. & Buckley, C. (1988). *Term-weighting approaches in automatic text retrieval*.
  Information Processing & Management 24(5). <https://doi.org/10.1016/0306-4573(88)90021-0>
- Venables, W. N. & Ripley, B. D. (2002). *Modern Applied Statistics with S*, 4th edition. Springer.
  <https://doi.org/10.1007/978-0-387-21706-2>

**Software**

- Harris, C. R. et al. (2020). *Array programming with NumPy*. Nature 585.
  <https://doi.org/10.1038/s41586-020-2649-2>
- McKinney, W. (2010). *Data Structures for Statistical Computing in Python*. Proceedings of the 9th
  Python in Science Conference. <https://doi.org/10.25080/Majora-92bf1922-00a>
- Pedregosa, F. et al. (2011). *Scikit-learn: Machine Learning in Python*. Journal of Machine Learning
  Research 12. <https://jmlr.org/papers/v12/pedregosa11a.html>
- Python Software Foundation (2023). *Python 3.12*. <https://www.python.org/>
- R Core Team (2024). *R: A Language and Environment for Statistical Computing*. R Foundation for
  Statistical Computing, Vienna. <https://www.R-project.org/>
- Raasveldt, M. & Mühleisen, H. (2019). *DuckDB: an Embeddable Analytical Database*. Proceedings of
  SIGMOD 2019. <https://doi.org/10.1145/3299869.3320212>
- Virtanen, P. et al. (2020). *SciPy 1.0: fundamental algorithms for scientific computing in Python*.
  Nature Methods 17. <https://doi.org/10.1038/s41592-019-0686-2>
- R packages [data.table](https://CRAN.R-project.org/package=data.table) and
  [jsonlite](https://CRAN.R-project.org/package=jsonlite) (CRAN).

Not affiliated with King, Tactile, Dream Games, Apple or any other company named here. Names only
identify public data.

---

## License

The code is under the MIT License (`LICENSE`). The fonts in `report/fonts` are under the SIL Open Font License (`report/fonts/OFL.txt`). The data keeps the terms of each source, listed under Data and in the README sheet of the Excel file. Raw data and review texts are not part of this repository: `./run_all.sh` downloads or collects them.

## Türkçe özet

**Oyuncu zor seviyeyi affediyor, ödeme baskısını affetmiyor.** Bu çalışma dört açık veri setini bir
stüdyo analitik ekibinin yöntemleriyle inceliyor. Veri katmanı SQL (DuckDB) ile, istatistik modeller R
ile, deney analizi, metin madenciliği ve rapor Python ile yapıldı. Sonuç, iki dilli tek bir sayfa:
`report/index.html`. Çalışma <https://duruunalan.com/puzzle/tr/> adresinde yayında. Grafiklerin arkasındaki temizlenmiş veri
tek bir Excel dosyasında: `puzzle_game_data.xlsx`. Dosyada yorum metni yok.

- En bilinen mobil A/B testi (Cookie Cats) yarıdan fazla küçülüyor. Yaygın analizdeki +0,82 puanlık
  7. gün farkı, grup dengesizliği düzeltilince +0,36 puana iniyor. Bu tahminin %95 aralığı sıfırı da
  içeriyor.
- Zorluk oyuncuya göre değişiyor. Candy Crush'ta 15. seviye için beceride en alt %10 yaklaşık 65, en
  üst %10 yaklaşık 15 deneme gerektiriyor (4,4 kat).
- Ödeme baskısından söz eden bir yorumun beklenen puanı 1,8 yıldız. Zor seviyelerden söz eden bir
  yorumunki 2,6 yıldız.
- 3 Aralık 2026'da 47 ülkede ilk 100 hasılat sırasında bulmaca oyunlarının payı %31,5. Dream Games
  ilk 10 sıralarının 470'te 39'unu tutuyor.

Çalıştırmak için `conda env create -f environment.yml`, `conda activate puzzle-game-analytics` ve
`./run_all.sh` yeterli. Yorum yapanların adları hiçbir zaman kaydedilmiyor. Ham yorum metni de sürüm
kontrolüne girmiyor (`.gitignore`). Kullanılan yöntemler ve kaynakça için yukarıdaki Methods ve
References bölümlerine bakın.

Lisans: kod MIT lisansıyla açık. Yazı tipleri SIL Open Font License ile. Veriler kendi kaynaklarının koşullarına tabi.
