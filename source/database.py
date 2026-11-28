from contextlib import contextmanager
import sqlite3


class BusinessError(Exception):
    def __init__(self, status, code):
        super().__init__(code)
        self.status = status
        self.code = code


def open_database(path):
    connection = sqlite3.connect(path, timeout=10, isolation_level=None)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute('PRAGMA foreign_keys = ON')
    except BaseException:
        connection.close()
        raise
    return connection


@contextmanager
def _transaction(path, begin):
    connection = open_database(path)
    try:
        connection.execute(begin)
        yield connection
        connection.commit()
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()


def read_transaction(path):
    return _transaction(path, 'BEGIN')


def write_transaction(path):
    return _transaction(path, 'BEGIN IMMEDIATE')
