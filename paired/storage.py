import json

from source.database import BusinessError


def initialize_paired(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS paired_groups (
            pair_id TEXT PRIMARY KEY,
            prepared INTEGER NOT NULL DEFAULT 0 CHECK (prepared IN (0, 1))
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS paired_editions (
            pair_id TEXT NOT NULL REFERENCES paired_groups(pair_id),
            edition_index INTEGER NOT NULL CHECK (edition_index IN (0, 1)),
            proof_id INTEGER NOT NULL REFERENCES proofs(proof_id),
            segments_json TEXT NOT NULL,
            PRIMARY KEY (pair_id, edition_index)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS paired_sources (
            pair_id TEXT NOT NULL REFERENCES paired_groups(pair_id),
            source_id TEXT NOT NULL,
            source_order INTEGER NOT NULL,
            texts_json TEXT NOT NULL,
            withdrawn INTEGER NOT NULL DEFAULT 0 CHECK (withdrawn IN (0, 1)),
            PRIMARY KEY (pair_id, source_id)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS paired_authorizations (
            authorization_id INTEGER PRIMARY KEY,
            pair_id TEXT NOT NULL,
            source_id TEXT NOT NULL,
            source_order INTEGER NOT NULL,
            proof_id INTEGER NOT NULL,
            segment_no INTEGER NOT NULL CHECK (segment_no > 0),
            start INTEGER NOT NULL CHECK (start >= 0),
            end INTEGER NOT NULL CHECK (end > start),
            FOREIGN KEY (pair_id, source_id) REFERENCES paired_sources(pair_id, source_id)
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS paired_handoffs (
            handoff_id INTEGER PRIMARY KEY,
            pair_id TEXT NOT NULL REFERENCES paired_groups(pair_id),
            edition_index INTEGER NOT NULL,
            proof_id INTEGER NOT NULL,
            snapshot_json TEXT NOT NULL DEFAULT '{}',
            UNIQUE (pair_id, edition_index)
        )
    ''')


def read_group(db, pair_id):
    row = db.execute(
        'SELECT pair_id, prepared FROM paired_groups WHERE pair_id = ?', (pair_id,),
    ).fetchone()
    if row is None:
        raise BusinessError(404, 'unknown_pair')
    return dict(row)


def load_editions(db, pair_id):
    rows = db.execute('''
        SELECT edition_index, proof_id, segments_json
        FROM paired_editions WHERE pair_id = ? ORDER BY edition_index
    ''', (pair_id,)).fetchall()
    return [
        {
            'edition_index': row['edition_index'],
            'proof_id': row['proof_id'],
            'segments': json.loads(row['segments_json']),
        }
        for row in rows
    ]


def edition_index_for_proof(db, pair_id, proof_id):
    row = db.execute('''
        SELECT edition_index FROM paired_editions WHERE pair_id = ? AND proof_id = ?
    ''', (pair_id, proof_id)).fetchone()
    if row is None:
        raise BusinessError(422, 'foreign_proof')
    return row['edition_index']


def read_authorizations(db, pair_id, active_only=True):
    sql = '''
        SELECT a.source_id, a.source_order, a.proof_id, a.segment_no, a.start, a.end
        FROM paired_authorizations AS a
        JOIN paired_sources AS s ON s.pair_id = a.pair_id AND s.source_id = a.source_id
        WHERE a.pair_id = ?
    '''
    if active_only:
        sql += ' AND s.withdrawn = 0'
    sql += ' ORDER BY a.source_order, a.authorization_id'
    return [dict(row) for row in db.execute(sql, (pair_id,))]


def read_issued_handoffs(db, pair_id):
    rows = db.execute('''
        SELECT handoff_id, pair_id, edition_index, proof_id, snapshot_json
        FROM paired_handoffs WHERE pair_id = ? ORDER BY edition_index
    ''', (pair_id,)).fetchall()
    return [
        {
            'handoff_id': row['handoff_id'],
            'pair_id': row['pair_id'],
            'edition_index': row['edition_index'],
            'proof_id': row['proof_id'],
            'snapshot': json.loads(row['snapshot_json']),
        }
        for row in rows
    ]


def read_issued_handoff_by_proof(db, pair_id, edition_index):
    row = db.execute('''
        SELECT snapshot_json FROM paired_handoffs WHERE pair_id = ? AND edition_index = ?
    ''', (pair_id, edition_index)).fetchone()
    return json.loads(row['snapshot_json']) if row is not None else None


def store_issued_handoff(db, pair_id, edition_index, proof_id, snapshot):
    cursor = db.execute('''
        INSERT INTO paired_handoffs (pair_id, edition_index, proof_id, snapshot_json)
        VALUES (?, ?, ?, ?)
    ''', (pair_id, edition_index, proof_id, json.dumps(snapshot, ensure_ascii=False)))
    return cursor.lastrowid


def read_receipt(db, handoff_id):
    row = db.execute(
        'SELECT snapshot_json FROM paired_handoffs WHERE handoff_id = ?', (handoff_id,),
    ).fetchone()
    if row is None:
        raise BusinessError(404, 'unknown_handoff')
    return json.loads(row['snapshot_json'])
