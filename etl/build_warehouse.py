"""BUILD THE WAREHOUSE TABLES: reads data/clean, returns dimensions and facts as DataFrames."""
import logging
from pathlib import Path

import pandas as pd

log = logging.getLogger(__name__)

GAME_LIST_CLEAN = Path("./data/clean/game_list_clean.csv")
DONE_GAMES_CLEAN = Path("./data/clean/done_games_clean.csv")

# raw genre -> final genres ([] = dropped: not a real genre). Anything not listed is kept as is.
GENRE_MAP = {
    "Action-Adventure": ["Action", "Adventure"],
    "Action RPG": ["Action", "RPG"],
    "Action Roguelike": ["Action", "Roguelike"],
    "Action Platformer": ["Action", "Platformer"],
    "Puzzle Platformer": ["Puzzle", "Platformer"],
    "Art Platformer": ["Platformer"],
    "Indie RPG": ["RPG"],
    "Narrative Adventure": ["Adventure"],
    "City-Building": ["City Builder"],
    "Twin-Stick Shooter": ["Shooter"],
    "FPS": ["Shooter"],
    "Psychological Horror": ["Horror"],
    "Colony Sim": ["Simulation"],
    "Isometric": [],      # a perspective, not a genre
    "Indie": [],          # a business label, not a genre
}


# ---------- helpers ----------
def read_clean():
    games = pd.read_csv(GAME_LIST_CLEAN, parse_dates=["release_date"])
    done = pd.read_csv(DONE_GAMES_CLEAN, parse_dates=["release_date_approx", "date_played", "play_month"])
    return games, done


def to_flag(s: pd.Series) -> pd.Series:
    """True/False/NaN -> 1/0/NULL"""
    return s.astype("boolean").astype("Int64")


def make_dim(values: pd.Series, id_col: str, name_col: str) -> pd.DataFrame:
    names = sorted(values.dropna().unique())
    return pd.DataFrame({id_col: range(1, len(names) + 1), name_col: names})


def id_for(values: pd.Series, dim: pd.DataFrame, id_col: str, name_col: str) -> pd.Series:
    return values.map(dict(zip(dim[name_col], dim[id_col]))).astype("Int64")


def split_genres(value) -> list:
    if pd.isna(value):
        return []
    out = []
    for token in str(value).split(" / "):
        for g in GENRE_MAP.get(token, [token]):
            if g not in out:
                out.append(g)
    return out


def resolve_completion(list_status, done_completed) -> str:
    """Done_Games wins. 'Infinite' is kept when Done_Games says not completed (the game has no end)."""
    if pd.isna(done_completed):
        return list_status
    if done_completed:
        return "Yes"
    return "Infinite" if str(list_status) == "Infinite" else "No"


# ---------- build ----------
def build() -> dict:
    games, done = read_clean()
    assert done["game_key"].is_unique, "a game appears twice in done_games_clean"

    # catalog = every game of the list + played games missing from the list (e.g. Warcraft 3)
    extra = done.loc[~done["game_key"].isin(games["game_key"])]
    if len(extra):
        log.info("added to dim_game from Done_Games only: %s", extra["game_name"].tolist())
    extra_rows = pd.DataFrame({
        "game_key": extra["game_key"], "game_name": extra["game_name"],
        "release_date": extra["release_date_approx"],   # approximate: only used when the list has no date
        "series": extra["series"], "developer": extra["developer"],
        "publisher": pd.NA, "category": pd.NA, "genre": extra["genre"],
    })
    base_cols = ["game_key", "game_name", "release_date", "series", "developer", "publisher", "category", "genre"]
    catalog = pd.concat([games[base_cols], extra_rows], ignore_index=True)

    # a missing catalog genre falls back to the genre written in Done_Games
    done_genre = catalog["game_key"].map(done.set_index("game_key")["genre"])
    catalog["genre"] = catalog["genre"].fillna(done_genre)
    catalog["game_id"] = range(1, len(catalog) + 1)

    # ----- dimensions -----
    dim_series = make_dim(catalog["series"], "series_id", "series_name")
    dim_developer = make_dim(catalog["developer"], "developer_id", "developer_name")
    dim_publisher = make_dim(catalog["publisher"], "publisher_id", "publisher_name")
    dim_category = make_dim(catalog["category"], "category_id", "category_name")

    dim_game = pd.DataFrame({
        "game_id": catalog["game_id"],
        "game_key": catalog["game_key"],
        "game_name": catalog["game_name"],
        "release_date": catalog["release_date"].dt.strftime("%Y-%m-%d"),
        "series_id": id_for(catalog["series"], dim_series, "series_id", "series_name"),
        "developer_id": id_for(catalog["developer"], dim_developer, "developer_id", "developer_name"),
        "publisher_id": id_for(catalog["publisher"], dim_publisher, "publisher_id", "publisher_name"),
        "category_id": id_for(catalog["category"], dim_category, "category_id", "category_name"),
    })

    months = pd.date_range(done["play_month"].min(), done["play_month"].max(), freq="MS")
    dim_date = pd.DataFrame({
        "date_id": months.year * 100 + months.month,
        "month_start": months.strftime("%Y-%m-%d"),
        "year": months.year, "quarter": months.quarter, "month": months.month,
        "month_name": months.strftime("%B"),
    })

    # ----- genres + bridge (many-to-many, weight = 1 / number of genres) -----
    catalog["genres"] = catalog["genre"].map(split_genres)
    dim_genre = make_dim(pd.Series([g for gl in catalog["genres"] for g in gl]), "genre_id", "genre_name")
    genre_id = dict(zip(dim_genre["genre_name"], dim_genre["genre_id"]))
    bridge_rows = [
        {"game_id": gid, "genre_id": genre_id[g], "weight": 1 / len(gl)}
        for gid, gl in zip(catalog["game_id"], catalog["genres"]) for g in gl
    ]
    bridge = pd.DataFrame(bridge_rows)

    # ----- fact_library: one row per game, Done_Games wins on played/completed -----
    lib = catalog[["game_id", "game_key"]].merge(
        games[["game_key", "critic_score", "played", "completion_status", "owned", "anticipated"]],
        on="game_key", how="left")
    in_done = lib["game_key"].isin(done["game_key"])
    done_completed = lib["game_key"].map(done.set_index("game_key")["completed"])
    new_status = [resolve_completion(a, b) for a, b in zip(lib["completion_status"], done_completed)]
    changed = (pd.Series(new_status).astype("string") != lib["completion_status"].astype("string")) & in_done
    log.info("fact_library: %s game(s) corrected by Done_Games: %s", changed.sum(),
             lib.loc[changed.values, "game_key"].tolist())
    lib["completion_status"] = new_status
    lib["played"] = to_flag(lib["played"].where(~in_done, True))
    fact_library = pd.DataFrame({
        "game_id": lib["game_id"], "critic_score": lib["critic_score"], "played": lib["played"],
        "completion_status": lib["completion_status"], "owned": to_flag(lib["owned"]),
        "anticipated": to_flag(lib["anticipated"]),
    })

    # ----- fact_play: one row per played entry -----
    gid_by_key = dict(zip(catalog["game_key"], catalog["game_id"]))
    fact_play = pd.DataFrame({
        "play_id": range(1, len(done) + 1),
        "game_id": done["game_key"].map(gid_by_key).astype("Int64"),
        "play_month_id": done["play_month"].dt.year * 100 + done["play_month"].dt.month,
        "slot_type": done["slot_type"], "slot_number": done["slot_number"],
        "hours_played": done["hours_played"], "personal_rating": done["personal_rating"],
        "completed": to_flag(done["completed"]),
        "date_played": done["date_played"].dt.strftime("%Y-%m-%d"),
    })

    tables = {
        "dim_series": dim_series, "dim_developer": dim_developer, "dim_publisher": dim_publisher,
        "dim_category": dim_category, "dim_genre": dim_genre, "dim_date": dim_date,
        "dim_game": dim_game, "bridge_game_genre": bridge,
        "fact_library": fact_library, "fact_play": fact_play,
    }
    check_tables(tables, done)
    return tables


def check_tables(t: dict, done: pd.DataFrame) -> None:
    assert t["dim_game"]["game_key"].is_unique
    assert t["fact_play"]["game_id"].notna().all(), "a played game has no dim_game row"
    assert len(t["fact_library"]) == len(t["dim_game"]), "fact_library must have one row per game"
    assert t["fact_play"]["play_month_id"].isin(t["dim_date"]["date_id"]).all()
    # the weights of each game must add up to 1, otherwise genre totals would not match the real totals
    w = t["bridge_game_genre"].groupby("game_id")["weight"].sum()
    assert ((w - 1).abs() < 1e-9).all(), "genre weights of a game do not sum to 1"
    assert abs(t["fact_play"]["hours_played"].sum() - done["hours_played"].sum()) < 1e-9
    log.info("warehouse tables checked: %s", {k: len(v) for k, v in t.items()})
