from source.database import BusinessError


def initialize_original_breakpoints(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS original_breakpoints (
            breakpoint_id INTEGER PRIMARY KEY,
            manuscript_id TEXT NOT NULL REFERENCES manuscripts(manuscript_id),
            declaration_order INTEGER NOT NULL CHECK (declaration_order >= 0),
            original_position INTEGER NOT NULL CHECK (original_position >= 0),
            UNIQUE (manuscript_id, declaration_order)
        )
    ''')


def validate_breakpoint_positions(positions, segment_count):
    if not isinstance(positions, list):
        raise BusinessError(400, 'invalid_breakpoint_positions')
    for position in positions:
        if type(position) is not int or not 0 <= position <= segment_count:
            raise BusinessError(400, 'invalid_breakpoint_position')
    return positions


def store_original_breakpoints(db, manuscript_id, positions):
    stored = []
    for declaration, position in enumerate(positions):
        cursor = db.execute('''
            INSERT INTO original_breakpoints
                (manuscript_id, declaration_order, original_position)
            VALUES (?, ?, ?)
        ''', (manuscript_id, declaration, position))
        stored.append({
            'breakpoint_id': cursor.lastrowid,
            'declaration_order': declaration,
            'original_position': position,
        })
    return stored


def read_original_breakpoint(db, breakpoint_id):
    row = db.execute('''
        SELECT breakpoint_id, manuscript_id, declaration_order, original_position
        FROM original_breakpoints WHERE breakpoint_id = ?
    ''', (breakpoint_id,)).fetchone()
    if row is None:
        raise BusinessError(422, 'unknown_breakpoint')
    return dict(row)
