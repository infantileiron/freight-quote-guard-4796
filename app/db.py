import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

from app.errors import Unavailable
from app.schema import SCHEMA, VERSION


class Store:
    def __init__(self, path):
        self.path = Path(path)

    def connect(self):
        db = sqlite3.connect(self.path, isolation_level=None, timeout=4)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        # WAL readers never block the writer. Committing under NORMAL skips an
        # fsync per write and keeps four concurrent clerks under the latency
        # target; a writer still reads back its own committed rows immediately.
        db.execute("PRAGMA synchronous=NORMAL")
        db.execute("PRAGMA busy_timeout=50")
        return db

    def initialize(self):
        self.path.parent.mkdir(exist_ok=True, parents=True)
        with self.transaction(write=True, prepare=True) as db:
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > VERSION:
                raise Unavailable("Database was written by a newer version")
            if version != VERSION:
                for statement in SCHEMA.split(";"):
                    if statement.strip():
                        db.execute(statement)
                db.execute(f"PRAGMA user_version={VERSION}")

    @contextmanager
    def transaction(self, write=False, prepare=False):
        deadline = time.monotonic() + 4
        while True:
            try:
                db = self.connect()
            except sqlite3.Error as error:
                raise Unavailable("Database cannot be opened") from error
            try:
                if prepare:
                    db.execute("PRAGMA journal_mode=WAL")
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                break
            except sqlite3.OperationalError as error:
                db.close()
                if "locked" not in str(error) or time.monotonic() >= deadline:
                    raise Unavailable("Database is busy or unavailable") from error
                time.sleep(0.001)
        try:
            yield db
            db.commit()
        except sqlite3.OperationalError as error:
            db.rollback()
            raise Unavailable("Database is busy or unavailable") from error
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def check(self):
        with self.transaction() as db:
            db.execute("SELECT 1 FROM live").fetchone()
            return db.execute("PRAGMA journal_mode").fetchone()[0]
