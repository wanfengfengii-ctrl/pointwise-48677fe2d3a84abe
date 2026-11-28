from revision.version_reads import read_version
from revision.versions import create_initial_version, read_current_version
from source.breakpoints import store_original_breakpoints, validate_breakpoint_positions
from source.database import BusinessError
from source.segments import store_original_segments, validate_segments


def initialize_manuscripts(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS manuscripts (
            import_order INTEGER PRIMARY KEY,
            manuscript_id TEXT NOT NULL UNIQUE
        )
    ''')


def read_manuscript(db, manuscript_id):
    row = db.execute('''
        SELECT manuscript_id, import_order FROM manuscripts WHERE manuscript_id = ?
    ''', (manuscript_id,)).fetchone()
    if row is None:
        raise BusinessError(404, 'unknown_manuscript')
    return dict(row, current_version_id=read_current_version(db, manuscript_id))


def import_manuscript(db, manuscript_id, segments, breakpoint_positions):
    segments = validate_segments(segments)
    positions = validate_breakpoint_positions(breakpoint_positions, len(segments))
    if db.execute('SELECT 1 FROM manuscripts WHERE manuscript_id = ?', (manuscript_id,)).fetchone():
        raise BusinessError(409, 'duplicate_manuscript')

    cursor = db.execute('INSERT INTO manuscripts (manuscript_id) VALUES (?)', (manuscript_id,))
    import_order = cursor.lastrowid
    original_segments = store_original_segments(db, manuscript_id, segments)
    original_breakpoints = store_original_breakpoints(db, manuscript_id, positions)
    version_id = create_initial_version(db, manuscript_id, original_segments, original_breakpoints)
    return dict(read_version(db, version_id), import_order=import_order)
