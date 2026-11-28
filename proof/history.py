import json

from source.database import BusinessError


def initialize_proofs(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS proofs (
            proof_id INTEGER PRIMARY KEY,
            version_id INTEGER NOT NULL REFERENCES versions(version_id),
            snapshot_json TEXT NOT NULL DEFAULT '{}'
        )
    ''')


def store_proof(db, version, reading):
    version_id = version['version_id']
    cursor = db.execute('INSERT INTO proofs (version_id) VALUES (?)', (version_id,))
    proof_id = cursor.lastrowid
    snapshot = {
        'proof_id': proof_id,
        'manuscript_id': version['manuscript_id'],
        'version_id': version_id,
        'receipt': f'proof:{proof_id}',
        'items': [
            dict(item, item_id=f'proof:{proof_id}:{sequence}', sequence=sequence)
            for sequence, item in enumerate(reading, start=1)
        ],
    }
    db.execute('UPDATE proofs SET snapshot_json = ? WHERE proof_id = ?', (json.dumps(snapshot), proof_id))
    return snapshot


def read_proof(db, proof_id):
    row = db.execute('SELECT snapshot_json FROM proofs WHERE proof_id = ?', (proof_id,)).fetchone()
    if row is None:
        raise BusinessError(404, 'unknown_proof')
    return json.loads(row['snapshot_json'])
