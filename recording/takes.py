from source.database import BusinessError


def initialize_takes(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS takes (
            take_id INTEGER PRIMARY KEY,
            batch_id TEXT NOT NULL REFERENCES recording_batches(batch_id),
            item_id TEXT NOT NULL,
            take_no INTEGER NOT NULL CHECK (take_no > 0),
            text TEXT NOT NULL,
            UNIQUE (batch_id, take_no)
        )
    ''')


def append_take(db, batch_id, item_id, text):
    row = db.execute('SELECT COALESCE(MAX(take_no), 0) + 1 AS next_no FROM takes WHERE batch_id = ?', (batch_id,)).fetchone()
    take_no = row['next_no']
    cursor = db.execute('''
        INSERT INTO takes (batch_id, item_id, take_no, text) VALUES (?, ?, ?, ?)
    ''', (batch_id, item_id, take_no, text))
    return {'take_id': cursor.lastrowid, 'batch_id': batch_id, 'item_id': item_id, 'take_no': take_no, 'text': text}


def read_batch_takes(db, batch_id):
    return [dict(row) for row in db.execute('''
        SELECT take_id, batch_id, item_id, take_no, text
        FROM takes WHERE batch_id = ? ORDER BY take_no
    ''', (batch_id,))]


def read_take(db, take_id):
    row = db.execute('''
        SELECT take_id, batch_id, item_id, take_no, text FROM takes WHERE take_id = ?
    ''', (take_id,)).fetchone()
    if row is None:
        raise BusinessError(404, 'unknown_take')
    return dict(row)
