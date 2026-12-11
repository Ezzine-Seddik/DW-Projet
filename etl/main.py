"""Run the whole pipeline from inside the src/ folder:   python main.py"""
import logging

import build_warehouse
import extract
import load
import transform


def run() -> None:
    # 1. raw -> clean
    games_raw = extract.read_game_list()
    done_raw = extract.read_done_games()
    games = transform.clean_game_list(games_raw)
    done = transform.clean_done_games(done_raw)
    transform.check_clean(games, done)
    load.save_csv(games, load.GAME_LIST_CLEAN)
    load.save_csv(done, load.DONE_GAMES_CLEAN)

    # 2. clean -> marts (dimensions and facts as CSV)
    tables = build_warehouse.build()
    load.save_marts(tables)

    # 3. marts -> SQLite (schema.sql creates the tables and relations first)
    load.create_database()
    load.load_marts_to_sqlite()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    run()
