from source.database import BusinessError


def initialize_segments(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS original_segments (
            original_segment_id INTEGER PRIMARY KEY,
            manuscript_id TEXT NOT NULL REFERENCES manuscripts(manuscript_id),
            original_index INTEGER NOT NULL CHECK (original_index >= 0),
            text TEXT NOT NULL,
            UNIQUE (manuscript_id, original_index)
        )
    ''')


def validate_text(value, field):
    if not isinstance(value, str):
        raise BusinessError(400, f'invalid_{field}')
    try:
        value.encode('utf-8')
    except UnicodeEncodeError as exc:
        raise BusinessError(400, f'invalid_{field}') from exc
    return value


def validate_segments(segments):
    if not isinstance(segments, list):
        raise BusinessError(400, 'invalid_segments')
    return [validate_text(text, 'segment_text') for text in segments]


def store_original_segments(db, manuscript_id, segments):
    stored = []
    for index, text in enumerate(segments):
        cursor = db.execute('''
            INSERT INTO original_segments (manuscript_id, original_index, text)
            VALUES (?, ?, ?)
        ''', (manuscript_id, index, text))
        original_id = cursor.lastrowid
        stored.append({
            'segment_id': f'original:{original_id}',
            'original_segment_id': original_id,
            'text': text,
        })
    return stored


def read_original_segment(db, original_segment_id):
    row = db.execute('''
        SELECT original_segment_id, manuscript_id, original_index, text
        FROM original_segments WHERE original_segment_id = ?
    ''', (original_segment_id,)).fetchone()
    if row is None:
        raise BusinessError(404, 'unknown_original_segment')
    return dict(row)
