from source.database import BusinessError
from source.provenance import original_breakpoint_origin


def initialize_cues(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS cues (
            manuscript_id TEXT NOT NULL REFERENCES manuscripts(manuscript_id),
            occurrence INTEGER NOT NULL,
            breakpoint_id INTEGER NOT NULL REFERENCES original_breakpoints(breakpoint_id),
            text TEXT NOT NULL,
            PRIMARY KEY (manuscript_id, occurrence)
        )
    ''')


def _cue_with_origin(values, original):
    return dict(values, origin=dict(original, type='cue', occurrence=values['occurrence']))


def register_cue(db, manuscript_id, breakpoint_id, occurrence, text):
    original = original_breakpoint_origin(db, breakpoint_id)
    if original['manuscript_id'] != manuscript_id:
        raise BusinessError(422, 'foreign_breakpoint')
    if db.execute('''
        SELECT 1 FROM cues WHERE manuscript_id = ? AND occurrence = ?
    ''', (manuscript_id, occurrence)).fetchone():
        raise BusinessError(409, 'duplicate_cue_occurrence')
    db.execute('''
        INSERT INTO cues (manuscript_id, occurrence, breakpoint_id, text) VALUES (?, ?, ?, ?)
    ''', (manuscript_id, occurrence, breakpoint_id, text))
    return _cue_with_origin({'breakpoint_id': breakpoint_id, 'occurrence': occurrence, 'text': text}, original)


def read_manuscript_cues(db, manuscript_id):
    rows = db.execute('''
        SELECT c.breakpoint_id, c.occurrence, c.text, b.declaration_order, b.original_position
        FROM cues AS c JOIN original_breakpoints AS b ON b.breakpoint_id = c.breakpoint_id
        WHERE c.manuscript_id = ? ORDER BY c.occurrence
    ''', (manuscript_id,))
    return [
        _cue_with_origin(
            {'breakpoint_id': row['breakpoint_id'], 'occurrence': row['occurrence'], 'text': row['text']},
            {
                'manuscript_id': manuscript_id,
                'breakpoint_id': row['breakpoint_id'],
                'declaration_order': row['declaration_order'],
                'original_position': row['original_position'],
            },
        )
        for row in rows
    ]
