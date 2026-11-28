import json

from source.database import BusinessError


def initialize_handoffs(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS handoffs (
            handoff_id INTEGER PRIMARY KEY,
            batch_id TEXT NOT NULL REFERENCES recording_batches(batch_id),
            snapshot_json TEXT NOT NULL DEFAULT '{}'
        )
    ''')


def store_handoff(db, batch_id, proof_id, items):
    cursor = db.execute('INSERT INTO handoffs (batch_id) VALUES (?)', (batch_id,))
    handoff_id = cursor.lastrowid
    snapshot = {
        'status': 'issued',
        'handoff_id': handoff_id,
        'batch_id': batch_id,
        'proof_id': proof_id,
        'items': items,
        'receipt': f'handoff:{handoff_id}',
    }
    db.execute('UPDATE handoffs SET snapshot_json = ? WHERE handoff_id = ?', (json.dumps(snapshot), handoff_id))
    return snapshot


def read_handoff(db, handoff_id):
    row = db.execute('SELECT snapshot_json FROM handoffs WHERE handoff_id = ?', (handoff_id,)).fetchone()
    if row is None:
        raise BusinessError(404, 'unknown_handoff')
    return json.loads(row['snapshot_json'])
