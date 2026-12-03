-- 01 · Build the analysis database (DuckDB).
-- Every table keeps the raw rows and adds a quality flag instead of silently deleting anything.

------------------------------------------------------------------------------------------
-- King · Candy Crush Saga, episode 2 (levels 1-15), 1-7 Jan 2014, one row per player/day/level
------------------------------------------------------------------------------------------
CREATE OR REPLACE TABLE candy AS
SELECT
    player_id,
    CAST(dt AS DATE)                     AS dt,
    CAST(level AS INTEGER)               AS level,
    CAST(num_attempts AS INTEGER)        AS attempts,
    CAST(num_success AS INTEGER)         AS wins,
    CASE
        WHEN num_attempts = 0 AND num_success = 0 THEN 'empty_row'
        WHEN num_success > num_attempts           THEN 'wins_exceed_attempts'
        ELSE 'ok'
    END                                  AS qc
FROM read_parquet('data/raw/candy_crush_openml_43471.pq');

-- one row per player: how far did they get this week, how many levels did we see them on
CREATE OR REPLACE TABLE candy_players AS
SELECT
    player_id,
    min(dt)                              AS first_day,
    max(level)                           AS max_level_seen,
    count(DISTINCT level)                AS levels_seen,
    sum(attempts)                        AS attempts,
    sum(wins)                            AS wins
FROM candy
WHERE qc = 'ok'
GROUP BY player_id;

------------------------------------------------------------------------------------------
-- Tactile · Cookie Cats, first progress gate at level 30 (control) vs level 40 (treatment)
------------------------------------------------------------------------------------------
CREATE OR REPLACE TABLE cookie AS
SELECT
    userid,
    version                              AS arm,
    sum_gamerounds                       AS rounds,
    CAST(retention_1 AS INTEGER)         AS d1,
    CAST(retention_7 AS INTEGER)         AS d7,
    -- Reaching level 30 needs at least 29 finished levels, so a player with fewer than
    -- 29 rounds can never have seen either gate. This split is therefore identical under
    -- both arms: it behaves like a pre-treatment covariate.
    sum_gamerounds >= 29                 AS could_reach_gate
FROM read_csv('data/raw/cookie_cats.csv',
              types = {'userid': 'BIGINT', 'version': 'VARCHAR', 'sum_gamerounds': 'BIGINT',
                       'retention_1': 'BOOLEAN', 'retention_7': 'BOOLEAN'});

------------------------------------------------------------------------------------------
-- App Store (public Apple feeds, collected by python/01_collect_appstore.py)
------------------------------------------------------------------------------------------
CREATE OR REPLACE TABLE charts AS
SELECT * FROM read_json('data/raw/appstore/charts.jsonl', format = 'newline_delimited');

CREATE OR REPLACE TABLE app_lookup AS
SELECT * FROM read_json('data/raw/appstore/lookup.jsonl', format = 'newline_delimited');

-- the same review can show up on two pages if a new review lands while we page through
CREATE OR REPLACE TABLE reviews AS
SELECT
    review_id, app_id, game, studio, store, rating, version,
    CAST(updated AS TIMESTAMPTZ)         AS posted_at,
    title, content,
    title || '. ' || content             AS text,
    length(content)                      AS chars,
    vote_sum, vote_count
FROM read_json('data/raw/appstore/reviews.jsonl', format = 'newline_delimited')
QUALIFY row_number() OVER (PARTITION BY review_id, store ORDER BY updated DESC) = 1;
