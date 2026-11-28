from source.breakpoints import read_original_breakpoint
from source.database import BusinessError


def initialize_breakpoint_relations(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS version_breakpoints (
            version_id INTEGER NOT NULL REFERENCES versions(version_id),
            breakpoint_id INTEGER NOT NULL REFERENCES original_breakpoints(breakpoint_id),
            reading_order INTEGER NOT NULL CHECK (reading_order >= 0),
            reading_position INTEGER NOT NULL CHECK (reading_position >= 0),
            PRIMARY KEY (version_id, breakpoint_id),
            UNIQUE (version_id, reading_order)
        )
    ''')


def store_breakpoint_relations(db, version_id, relations):
    db.executemany('''
        INSERT INTO version_breakpoints (version_id, breakpoint_id, reading_order, reading_position)
        VALUES (?, ?, ?, ?)
    ''', (
        (version_id, relation['breakpoint_id'], relation['order'], relation['position'])
        for relation in relations
    ))


def read_breakpoint_relations(db, version_id):
    rows = db.execute('''
        SELECT breakpoint_id, reading_order, reading_position
        FROM version_breakpoints WHERE version_id = ? ORDER BY reading_order
    ''', (version_id,))
    return [
        {
            'breakpoint_id': row['breakpoint_id'],
            'order': row['reading_order'],
            'position': row['reading_position'],
        }
        for row in rows
    ]


def resolve_edit_breakpoint(db, version, breakpoint_id):
    original = read_original_breakpoint(db, breakpoint_id)
    if original['manuscript_id'] != version['manuscript_id']:
        raise BusinessError(422, 'foreign_breakpoint')
    for relation in version['breakpoints']:
        if relation['breakpoint_id'] == breakpoint_id:
            return relation
    raise BusinessError(422, 'breakpoint_unavailable')
