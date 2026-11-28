from recording.comparison import texts_match
from recording.progress import get_progress
from recording.takes import read_take
from source.database import BusinessError


def initialize_retake_reviews(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS retake_reviews (
            batch_id TEXT NOT NULL REFERENCES recording_batches(batch_id),
            item_id TEXT NOT NULL,
            take_id INTEGER NOT NULL REFERENCES takes(take_id),
            PRIMARY KEY (batch_id, item_id)
        )
    ''')


def confirm_retake(db, batch_id, item_id, take_id):
    progress = get_progress(db, batch_id)
    expected = next((item for item in progress['items'] if item['item_id'] == item_id), None)
    if expected is None:
        raise BusinessError(422, 'foreign_item')

    candidate = read_take(db, take_id)
    if candidate['batch_id'] != batch_id or candidate['item_id'] != item_id:
        raise BusinessError(422, 'foreign_retake')
    if not texts_match(expected['text'], candidate['text']):
        raise BusinessError(422, 'retake_text_mismatch')
    if item_id in progress['eligible_originals']:
        raise BusinessError(409, 'item_not_pending')
    if any(take['take_id'] == take_id for take in progress['first_takes']):
        raise BusinessError(422, 'retake_is_first_reading')
    if db.execute('''
        SELECT 1 FROM retake_reviews WHERE batch_id = ? AND item_id = ?
    ''', (batch_id, item_id)).fetchone():
        raise BusinessError(409, 'retake_already_confirmed')

    db.execute('INSERT INTO retake_reviews (batch_id, item_id, take_id) VALUES (?, ?, ?)', (batch_id, item_id, take_id))
    return {'batch_id': batch_id, 'proof_id': progress['proof_id'], 'item_id': item_id, 'take': candidate}


def read_confirmed_retakes(db, batch_id):
    rows = db.execute('''
        SELECT t.take_id, t.batch_id, t.item_id, t.take_no, t.text
        FROM retake_reviews AS r JOIN takes AS t ON t.take_id = r.take_id
        WHERE r.batch_id = ?
    ''', (batch_id,))
    return {row['item_id']: dict(row) for row in rows}
