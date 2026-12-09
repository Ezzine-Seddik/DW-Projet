"""TRANSFORM: pure functions, DataFrame in -> DataFrame out. Nothing is read or written here."""
import logging
import re
import unicodedata

import pandas as pd


log = logging.getLogger(__name__)


# ---------- rules you may edit ----------
# Keys of NAME_FIXES and NAME_ALIASES are normalized names (see make_key below).
# raw column -> clean column (only these columns are kept; the rest is dropped)
GAME_LIST_COLUMNS = {
    "Game Name": "game_name",
    "Category": "category",
    "Genre": "genre",
    "Rating": "critic_score",            # 0-100
    "Release Date": "release_date",
    "Series": "series",
    "Developer": "developer",
    "Publisher": "publisher",
    "Played": "played",
    "Completed": "completion_status",    # Yes / No / Infinite
    "Own": "owned",
    "Do I Anticipate It": "anticipated",
}

DONE_GAMES_COLUMNS = {
    "GW or GM": "slot_type",             # Week / Month
    "Number": "slot_number",
    "Game Name": "game_name",
    "Series": "series",
    "Studio": "developer",               # same meaning as Game_List.Developer
    "Genre": "genre",
    "Reelase Date": "release_date_approx",   # month-rounded, not reliable
    "Rating /10": "personal_rating",     # rescaled to 0-100
    "Completed ?": "completed",
    "Hours Played": "hours_played",
    "Date Played": "date_played",
}

# typo fixes for display names in Game_List
NAME_FIXES = {
    "grand thet auto 5": "Grand Theft Auto 5",
}

# Done_Games name -> name used in Game_List (both normalized)
NAME_ALIASES = {
    "ac1": "assassin's creed 1",
    "gta vc": "grand theft auto vice city",
    "need for smeed heat": "need for speed heat",
    "hollow knight( sliksong": "hollow knight: silksong",
    "need for speed most wanted 2005": "need for speed most wanted",
    # "warcraft 3" has no match in Game_List on purpose
}

SERIES_PLACEHOLDER = "singular entry"     # means "no series"
ACRONYMS = {"FPS", "RPG", "JRPG", "MMO"}


# ---------- helpers ----------
def make_key(name: str) -> str:
    """Normalized name used to link records later: lowercase, trimmed, single spaces."""
    s = unicodedata.normalize("NFKC", str(name))
    s = s.replace("’", "'").replace("®", "").replace("™", "")
    return re.sub(r"\s+", " ", s).strip().lower()


def clean_text(s: pd.Series) -> pd.Series:
    """Trim, collapse repeated spaces, straight apostrophes, drop ®/™, empty string -> NA."""
    s = s.astype("string").str.replace("’", "'", regex=False)
    s = s.str.replace("®", "", regex=False).str.replace("™", "", regex=False)
    s = s.str.replace(r"\s+", " ", regex=True).str.strip()
    return s.mask(s == "")


def yes_no_to_bool(s: pd.Series) -> pd.Series:
    """'Yes'/'yes' -> True, 'No'/'no' -> False, anything else -> NA."""
    mapped = s.astype("string").str.strip().str.lower().map({"yes": True, "no": False})
    return mapped.astype("boolean")


def normalize_genre(value):
    """'Indie, Simulation / Strategy' -> 'Indie / Simulation / Strategy' (same separator, tidy casing)."""
    if pd.isna(value):
        return pd.NA
    parts = re.split(r"\s*[/,]\s*", str(value).replace("’", "'"))
    out = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        # capitalise the first letter of each word, keep acronyms and 'em as they are
        p = re.sub(r"(?<![\w'])([a-z])", lambda m: m.group(1).upper(), p)
        if p not in out:
            out.append(p)
    return " / ".join(out) if out else pd.NA


def drop_series_placeholder(s: pd.Series) -> pd.Series:
    is_placeholder = s.str.lower().eq(SERIES_PLACEHOLDER).fillna(False).astype(bool)
    return s.mask(is_placeholder)


# ---------- Game_List ----------
def clean_game_list(raw: pd.DataFrame) -> pd.DataFrame:
    df = raw[list(GAME_LIST_COLUMNS)].rename(columns=GAME_LIST_COLUMNS)

    # rows that only have a name/category are unfinished entries (e.g. Dredge)
    attrs = [c for c in df.columns if c not in ("game_name", "category")]
    empty = df[attrs].isna().all(axis=1)
    if empty.any():
        log.info("game_list: dropping %s empty row(s): %s", empty.sum(), df.loc[empty, "game_name"].tolist())
    df = df.loc[~empty].copy()

    for col in ["game_name", "category", "series", "developer", "publisher"]:
        df[col] = clean_text(df[col])

    df["game_name"] = [NAME_FIXES.get(make_key(n), n) for n in df["game_name"]]
    df["game_key"] = df["game_name"].map(make_key)

    df["series"] = drop_series_placeholder(df["series"])
    df["genre"] = df["genre"].map(normalize_genre).astype("string")

    df["played"] = yes_no_to_bool(df["played"])
    df["owned"] = yes_no_to_bool(df["owned"])
    df["completion_status"] = (
        df["completion_status"].astype("string").str.strip().str.lower()
        .map({"yes": "Yes", "no": "No", "infinite": "Infinite"}).astype("string")
    )
    # 'Done' means "already finished": it is not an anticipation answer -> NA
    df["anticipated"] = yes_no_to_bool(df["anticipated"])

    df["critic_score"] = pd.to_numeric(df["critic_score"], errors="coerce")
    df["release_date"] = pd.to_datetime(df["release_date"], errors="coerce")

    cols = ["game_key", "game_name", "category", "genre", "critic_score", "release_date",
            "series", "developer", "publisher", "played", "completion_status", "owned", "anticipated"]
    return df[cols].reset_index(drop=True)


# ---------- Done_Games ----------
def clean_done_games(raw: pd.DataFrame) -> pd.DataFrame:
    # selecting only the mapped columns drops 'Unnamed: x' and the Genres/count/AVG side table
    df = raw[list(DONE_GAMES_COLUMNS)].rename(columns=DONE_GAMES_COLUMNS).copy()

    for col in ["slot_type", "game_name", "series", "developer"]:
        df[col] = clean_text(df[col])

    keys = df["game_name"].map(make_key)
    df["game_key"] = keys.map(lambda k: NAME_ALIASES.get(k, k))

    df["series"] = drop_series_placeholder(df["series"])
    df["genre"] = df["genre"].map(normalize_genre).astype("string")

    df["completed"] = yes_no_to_bool(df["completed"])
    df["personal_rating"] = (pd.to_numeric(df["personal_rating"], errors="coerce") * 10).round(1)  # /10 -> /100
    df["hours_played"] = pd.to_numeric(df["hours_played"], errors="coerce")
    df["slot_number"] = pd.to_numeric(df["slot_number"], errors="coerce").astype("Int64")

    df["release_date_approx"] = pd.to_datetime(df["release_date_approx"], errors="coerce")
    df["date_played"] = pd.to_datetime(df["date_played"], errors="coerce")
    df["play_month"] = df["date_played"].dt.to_period("M").dt.to_timestamp()

    cols = ["slot_type", "slot_number", "game_key", "game_name", "series", "developer", "genre",
            "release_date_approx", "personal_rating", "completed", "hours_played", "date_played", "play_month"]
    return df[cols].reset_index(drop=True)


# ---------- sanity checks (fail loudly instead of writing bad data) ----------
def check_clean(games: pd.DataFrame, done: pd.DataFrame) -> None:
    assert games["game_key"].is_unique, "duplicate game_key in game_list"
    assert not done.duplicated(["slot_type", "slot_number"]).any(), "duplicate (slot_type, slot_number) in done_games"
    assert games["critic_score"].dropna().between(0, 100).all(), "critic_score out of 0-100"
    assert done["personal_rating"].dropna().between(0, 100).all(), "personal_rating out of 0-100"
    assert set(games["completion_status"].dropna()) <= {"Yes", "No", "Infinite"}
    assert set(done["slot_type"].dropna()) <= {"Week", "Month"}
    log.info("sanity checks passed")
