"""Anonymous local top tens. Times are integer milliseconds."""

import os
from pathlib import Path
import sqlite3
from contextlib import closing
from game import SCORE, QUEST


def clock_text(ms):
    return f'{ms//60000:02}:{ms//1000%60:02}.{ms%1000:03}'


def default_path():
    root = os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_DATA_HOME')
    return (Path(root) if root else Path.home() / '.local' / 'share') / 'ToothSplash' / 'records.db'


LIMIT = 10
ORDERS = {SCORE: 'DESC', QUEST: 'ASC'}


class Ranks:
    """One numeric top ten per mode. Older local databases can keep extra columns."""

    def __init__(self, path=None):
        self.path = Path(path) if path else default_path()
        self.offline = False
        self.rows = {SCORE: [], QUEST: []}
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self.path, timeout=1)) as db, db:
                db.execute(
                    'CREATE TABLE IF NOT EXISTS results '
                    '(id INTEGER PRIMARY KEY, mode TEXT, value INTEGER)'
                )
                for mode in ORDERS:
                    self.rows[mode] = [value for _, value in self._top(db, mode)]
        except (OSError, sqlite3.Error):
            self.offline = True

    @staticmethod
    def _top(db, mode):
        # Keep older results ahead of newer ones when the values tie.
        return db.execute(
            'SELECT id, value FROM results WHERE mode=? '
            f'ORDER BY value {ORDERS[mode]}, id ASC LIMIT ?',
            (mode, LIMIT),
        ).fetchall()

    def record(self, mode, value):
        if value <= 0:
            return None
        try:
            with closing(sqlite3.connect(self.path, timeout=1)) as db, db:
                new_id = db.execute(
                    'INSERT INTO results(mode,value) VALUES(?,?)', (mode, value)
                ).lastrowid
                top = self._top(db, mode)
                ids = [row_id for row_id, _ in top]
                placeholders = ','.join('?' for _ in ids)
                db.execute(
                    f'DELETE FROM results WHERE mode=? AND id NOT IN ({placeholders})',
                    (mode, *ids),
                )
            self.rows[mode] = [v for _, v in top]
            self.offline = False
            return 1 + ids.index(new_id) if new_id in ids else None
        except sqlite3.Error:
            self.offline = True
            return None

    def comparison(self, mode, rank):
        """Return the preceding place, or the last qualifying place for a missed entry."""
        rows = self.rows[mode]
        if self.offline or rank == 1 or not rows:
            return None
        place = rank - 1 if rank is not None else len(rows)
        return place, rows[place - 1]
