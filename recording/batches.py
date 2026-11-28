def initialize_batches(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS recording_batches (
            batch_id TEXT PRIMARY KEY,
            proof_id INTEGER NOT NULL REFERENCES proofs(proof_id)
        )
    ''')


def bind_batch(db, batch_id, proof_id):
    db.execute('INSERT INTO recording_batches (batch_id, proof_id) VALUES (?, ?)', (batch_id, proof_id))


def read_batch(db, batch_id):
    row = db.execute('SELECT batch_id, proof_id FROM recording_batches WHERE batch_id = ?', (batch_id,)).fetchone()
    return dict(row) if row is not None else None
