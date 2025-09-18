"""
This is a puzzle where i can use my coding skills to solve it
In a chess board there is an horse at positions a1 which means bottomleft corner
That horse must travel around all cells exactly ONE time

My mission is:
Make that with a .db (data base) file
and bactracking
Restore solutions in another file
Visualize the solution
"""

# Libraries
from typing import (
    List,
    Iterable,
)
import sqlite3
import asyncio
import pygame as pg

pg.init()


# Restoring type functions
def key_to_tuple(key: str) -> tuple:
    return tuple(int(x) for x in key.split(","))


def tuple_to_key(value: tuple) -> str:
    return ",".join(str(x) for x in value)


# TODO: Make the visualization async


# Database
class db:
    def __init__(self):
        self.conn = sqlite3.connect("chess.db")
        self.c = self.conn.cursor()
        self.c.execute(
            """CREATE TABLE IF NOT EXISTS chess_board (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                position TEXT,
                parent_id INTEGER,
                child_ids TEXT,
                dead_end INTEGER
                )"""
        )
        self.c.execute("SELECT * FROM chess_board")
        if not self.c.fetchone():
            self.c.execute(
                "INSERT INTO chess_board (position, parent_id, child_ids, dead_end) VALUES ('1,1', NULL, NULL, 0)",
            )
        self.conn.commit()

    def __del__(self):
        self.conn.close()

    def fetch_children_ids(self, parent_id: int) -> dict | None:
        self.c.execute(
            "SELECT child_ids FROM chess_board WHERE id = ?",
            (parent_id,),
        )

        child_ids = self.c.fetchone()

        if not child_ids or not child_ids[0]:
            return None

        dead_end_list = []
        for child_id in key_to_tuple(child_ids[0]):
            self.c.execute(
                "SELECT dead_end FROM chess_board WHERE id = ?",
                (child_id,),
            )

            dead_end = self.c.fetchone()

            dead_end_list.append(dead_end[0])

        child_id_list = list(key_to_tuple(child_ids[0]))

        return dict(zip(child_id_list, dead_end_list))

    def investigate(self, possible_moves: Iterable[tuple], parent_move_id: int) -> bool:
        child_ids = []
        for move in possible_moves:
            self.c.execute(
                "INSERT INTO chess_board (position, parent_id, child_ids, dead_end) VALUES (?, ?, NULL, 0)",
                (tuple_to_key(move), parent_move_id),
            )
            child_ids.append(self.c.lastrowid)
        if not child_ids:
            return True

        self.conn.commit()

        self.c.execute(
            "UPDATE chess_board SET child_ids = ? WHERE id = ?",
            (tuple_to_key(tuple(child_ids)), parent_move_id),
        )
        self.conn.commit()

        return False

    def get_position(self, id: int) -> tuple:
        self.c.execute(
            "SELECT position FROM chess_board WHERE id = ?",
            (id,),
        )
        return key_to_tuple(self.c.fetchone()[0])

    def mark_dead_end(self, move_id: int) -> None:
        self.c.execute(
            "UPDATE chess_board SET dead_end = 1 WHERE id = ?",
            (move_id,),
        )
        self.conn.commit()


# Determines decision for horse
class Horse:
    def investigate(self, moveList: List[tuple]):
        current_move = moveList[-1]
        x, y = current_move
        move_directions = [
            (1, 2),
            (2, 1),
            (2, -1),
            (1, -2),
            (-1, -2),
            (-2, -1),
            (-2, 1),
            (-1, 2),
        ]

        for direction in move_directions:
            new_x = x + direction[0]
            new_y = y + direction[1]
            if (
                new_x < 1
                or new_x > 8
                or new_y < 1
                or new_y > 8
                or (new_x, new_y) in moveList
            ):
                continue
            yield new_x, new_y

    def decide(self, dict: dict):
        for key, value in dict.items():
            if value == 0:
                return key
        return None


class Visualizer:
    def __init__(self):
        self.screen = pg.display.set_mode((800, 800))
        self.square_size = 800 // 8
        self.clock = pg.time.Clock()

    def draw_grid(self, moveList: List[tuple[int, int]]):
        # Draw an 8x8 chessboard grid
        colors = [(240, 217, 181), (181, 136, 99)]  # light and dark squares

        for row in range(8):
            for col in range(8):
                color = colors[(row + col) % 2]
                rect = pg.Rect(
                    col * self.square_size,
                    row * self.square_size,
                    self.square_size,
                    self.square_size,
                )
                pg.draw.rect(self.screen, color, rect)

        for move in moveList:
            x, y = move
            rect = pg.Rect(
                (x - 1) * self.square_size,
                (y - 1) * self.square_size,
                self.square_size,
                self.square_size,
            )
            pg.draw.rect(self.screen, (0, 0, 0), rect)
        pg.display.flip()

    async def draw_horse(
        self, position: tuple[int, int], moveList: List[tuple[int, int]]
    ):
        self.draw_grid(moveList)
        x, y = position
        rect = pg.Rect(
            (x - 1) * self.square_size,
            (y - 1) * self.square_size,
            self.square_size,
            self.square_size,
        )
        pg.draw.rect(self.screen, (255, 0, 0), rect)
        pg.display.flip()

    async def run(
        self, position: tuple[int, int], moveList: List[tuple[int, int]] = []
    ):
        for event in pg.event.get():
            if event.type == pg.QUIT:
                pg.quit()
                return
        await self.draw_horse(position, moveList)
        self.clock.tick(1)


# Puzzle itself
class Puzzle:
    def __init__(self):
        # move lists
        self.moveList: List[tuple[int, int]] = [(1, 1)]
        self.id_list: List[int] = [1]

        # other classes
        self.db = db()
        self.horse = Horse()
        self.visualizer = Visualizer()

    def test_(self):
        while True:
            print("we have gotten this count of moves:", len(self.moveList))
            # success condition
            if len(self.moveList) == 64:
                print("Solution found!")
                print(self.moveList)
                return

            children_dict = self.db.fetch_children_ids(self.id_list[-1])

            if children_dict is None:
                no_children = self.investigate()
                if no_children:  # nothing to expand -> backtrack
                    if not self.get_back():
                        print("No more moves. Search exhausted.")
                        return
                continue

            decision = self.horse.decide(children_dict)
            # print("decided to go -> ", decision)
            if decision is None:  # instead of "if not decision"
                if not self.get_back():
                    print("No more moves. Search exhausted.")
                    return
                continue

            self.id_list.append(decision)
            self.moveList.append(self.db.get_position(decision))
            asyncio.run(self.visualizer.run(self.moveList[-1], self.moveList))

    def get_back(self):
        # print("getting back")
        if len(self.id_list) <= 1:  # root reached
            return False
        last_id = self.id_list.pop()
        self.moveList.pop()
        self.db.mark_dead_end(last_id)
        return True

    def investigate(self):
        return self.db.investigate(
            self.horse.investigate(self.moveList),
            self.id_list[-1],
        )

    def run(self):
        self.test_()


if __name__ == "__main__":
    puzzle = Puzzle()
    puzzle.run()
