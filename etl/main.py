"""Run the pipeline from inside the src/ folder:   python main.py"""
import logging

import extract
import load
import transform


def run() -> None:
    games_raw = extract.read_game_list()
    done_raw = extract.read_done_games()

    games = transform.clean_game_list(games_raw)
    done = transform.clean_done_games(done_raw)
    transform.check_clean(games, done)

    load.save_clean(games, load.GAME_LIST_CLEAN)
    load.save_clean(done, load.DONE_GAMES_CLEAN)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    run()
