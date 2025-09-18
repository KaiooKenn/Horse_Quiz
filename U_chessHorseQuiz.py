# Libraries
from typing import (
    List,
    Iterable,
)
import sqlite3
import pygame as pg
import threading
import time
import os
import json

pg.init()


# Restoring type functions
def key_to_tuple(key: str) -> tuple:
    return tuple(int(x) for x in key.split(","))


def tuple_to_key(value: tuple) -> str:
    return ",".join(str(x) for x in value)


# Database
class db:
    def __init__(self):
        self.conn = sqlite3.connect("chess.db", check_same_thread=False)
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
        moves = []
        for dx, dy in move_directions:
            nx, ny = x + dx, y + dy
            if 1 <= nx <= 8 and 1 <= ny <= 8 and (nx, ny) not in moveList:
                # get future count on RAM
                future_count = sum(
                    1
                    for ddx, ddy in move_directions
                    if 1 <= nx + ddx <= 8
                    and 1 <= ny + ddy <= 8
                    and (nx + ddx, ny + ddy) not in moveList
                )
                moves.append(((nx, ny), future_count))
        # Warnsdorff: Sort moves by future count
        moves.sort(key=lambda m: m[1])
        for move, _ in moves:
            yield move

    def decide(self, dict: dict) -> int | None:
        for key, value in dict.items():
            if value == 0:
                return key
        return None


class Visualizer:
    def __init__(self):
        self.screen = None
        self.square_size = 800 // 8
        self.clock = None
        self.running = False
        self.current_position = (1, 1)
        self.current_move_list = [(1, 1)]
        self.update_flag = False

    def init_pygame(self):
        """Initialize pygame components in the visualization thread"""
        self.screen = pg.display.set_mode((800, 800))
        pg.display.set_caption("Knight's Tour")
        self.clock = pg.time.Clock()
        self.running = True

    def draw_grid(self, moveList: List[tuple[int, int]]):
        # Draw an 8x8 chessboard grid
        colors = [(240, 217, 181), (181, 136, 99)]  # light and dark squares

        for row in range(8):
            for col in range(8):
                color = colors[(row + col) % 2]
                rect = pg.Rect(
                    col * self.square_size,
                    (7 - row) * self.square_size,  # Flip Y-axis to match chess board
                    self.square_size,
                    self.square_size,
                )
                pg.draw.rect(self.screen, color, rect)  # type: ignore

        # Draw visited squares
        for i, move in enumerate(moveList[:-1]):  # All except current position
            x, y = move
            rect = pg.Rect(
                (x - 1) * self.square_size,
                (8 - y) * self.square_size,  # Flip Y-axis
                self.square_size,
                self.square_size,
            )
            pg.draw.rect(self.screen, (100, 100, 100), rect)  # type: ignore

            # Draw move number
            font = pg.font.Font(None, 36)
            text = font.render(str(i + 1), True, (255, 255, 255))
            text_rect = text.get_rect(center=rect.center)
            self.screen.blit(text, text_rect)  # type: ignore

    def draw_horse(self, position: tuple[int, int], moveList: List[tuple[int, int]]):
        self.draw_grid(moveList)
        x, y = position
        rect = pg.Rect(
            (x - 1) * self.square_size,
            (8 - y) * self.square_size,  # Flip Y-axis
            self.square_size,
            self.square_size,
        )
        pg.draw.rect(self.screen, (255, 0, 0), rect)  # type: ignore

        # Draw current move number
        font = pg.font.Font(None, 36)
        text = font.render(str(len(moveList)), True, (255, 255, 255))
        text_rect = text.get_rect(center=rect.center)
        self.screen.blit(text, text_rect)  # type: ignore

        pg.display.flip()

    def update_position(
        self, position: tuple[int, int], moveList: List[tuple[int, int]]
    ):
        """Thread-safe method to update position"""
        self.current_position = position
        self.current_move_list = moveList.copy()
        self.update_flag = True

    def run_visualization(self):
        """Run in separate thread"""
        self.init_pygame()

        while self.running:
            # Handle pygame events
            for event in pg.event.get():
                if event.type == pg.QUIT:
                    self.running = False
                    return

            # Update display if needed
            if self.update_flag:
                self.draw_horse(self.current_position, self.current_move_list)
                self.update_flag = False
                time.sleep(0.05)  # Delay only in visualization thread
            else:
                # Always draw something to keep window responsive
                self.draw_horse(self.current_position, self.current_move_list)

            self.clock.tick(  # type: ignore
                20
            )  # Reduced to 20 FPS to slow down visualization

    def start_async(self):
        """Start visualization in a separate thread"""
        self.viz_thread = threading.Thread(target=self.run_visualization, daemon=True)
        self.viz_thread.start()

    def stop(self):
        """Stop visualization"""
        self.running = False


class SolutionRestorer:
    def __init__(self):
        if not os.path.exists("solutions.json"):
            self.solutions = []
            with open("solutions.json", "w") as f:
                json.dump([], f)
        else:
            with open("solutions.json", "r") as f:
                self.solutions = json.load(f)

    def restore_solution(self, moveList: List[tuple[int, int]]):
        self.solutions.append(moveList)
        with open("solutions.json", "w") as f:
            json.dump(self.solutions, f)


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
        self.solution_restorer = SolutionRestorer()

        # Start async visualization
        self.visualizer.start_async()
        time.sleep(1.0)  # Give time for pygame to initialize

    def test_(self):
        # Initial visualization update
        self.visualizer.update_position(self.moveList[-1], self.moveList)

        while True:
            # print("we have gotten this count of moves:", len(self.moveList))
            # success condition
            if len(self.moveList) == 64:
                print("Solution found!")
                print(self.moveList)
                self.solution_restorer.restore_solution(self.moveList)
                # Keep visualization running for a bit to see the final result
                time.sleep(0.5)
                self.get_back()

            children_dict = self.db.fetch_children_ids(self.id_list[-1])

            if children_dict is None:
                no_children = self.investigate()
                if no_children:  # nothing to expand -> backtrack
                    if not self.get_back():
                        print("No more moves. Search exhausted.")
                        return
                continue

            decision: int | None = self.horse.decide(children_dict)
            if decision is None:
                if not self.get_back():
                    print("No more moves. Search exhausted.")
                    return
                continue
            print(f"decided to go -> {self.db.get_position(decision)}")

            self.id_list.append(decision)
            self.moveList.append(self.db.get_position(decision))

            # Update visualization (non-blocking)
            self.visualizer.update_position(self.moveList[-1], self.moveList)

    def get_back(self):
        if len(self.id_list) <= 1:  # root reached
            return False
        last_id = self.id_list.pop()
        self.moveList.pop()
        self.db.mark_dead_end(last_id)

        # Update visualization for backtrack (no delay for faster backtracking)
        if self.moveList:
            self.visualizer.update_position(self.moveList[-1], self.moveList)

        return True

    def investigate(self):
        return self.db.investigate(
            self.horse.investigate(self.moveList),
            self.id_list[-1],
        )

    def run(self):
        try:
            self.test_()
        finally:
            self.visualizer.stop()


if __name__ == "__main__":
    puzzle = Puzzle()
    puzzle.run()
