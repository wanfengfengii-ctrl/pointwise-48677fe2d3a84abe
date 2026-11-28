import json

from revision.breakpoint_lookup import store_breakpoint_relations
from source.database import BusinessError


def initialize_versions(db):
    db.execute('''
        CREATE TABLE IF NOT EXISTS versions (
            version_id INTEGER PRIMARY KEY,
            manuscript_id TEXT NOT NULL REFERENCES manuscripts(manuscript_id),
            parent_version_id INTEGER REFERENCES versions(version_id),
            edit_json TEXT NOT NULL,
            segments_json TEXT NOT NULL DEFAULT '[]'
        )
    ''')
    db.execute('''
        CREATE TABLE IF NOT EXISTS manuscript_heads (
            manuscript_id TEXT PRIMARY KEY REFERENCES manuscripts(manuscript_id),
            version_id INTEGER NOT NULL UNIQUE REFERENCES versions(version_id)
        )
    ''')


def _store_version(db, manuscript_id, parent_version_id, edit, segments, relations, insert_at=None):
    cursor = db.execute('''
        INSERT INTO versions (manuscript_id, parent_version_id, edit_json) VALUES (?, ?, ?)
    ''', (manuscript_id, parent_version_id, json.dumps(edit)))
    version_id = cursor.lastrowid
    if insert_at is not None:
        addition = {
            'segment_id': f'insert:{version_id}',
            'text': edit['text'],
            'origin': {
                'type': 'insertion',
                'manuscript_id': manuscript_id,
                'created_in_version_id': version_id,
                'after_breakpoint_id': edit['breakpoint_id'],
            },
        }
        segments = segments[:insert_at] + [addition] + segments[insert_at:]
    db.execute('UPDATE versions SET segments_json = ? WHERE version_id = ?', (json.dumps(segments), version_id))
    store_breakpoint_relations(db, version_id, relations)
    return version_id


def create_initial_version(db, manuscript_id, segments, original_breakpoints):
    ordered = sorted(original_breakpoints, key=lambda entry: (entry['original_position'], entry['declaration_order']))
    relations = [
        {'breakpoint_id': entry['breakpoint_id'], 'order': order, 'position': entry['original_position']}
        for order, entry in enumerate(ordered)
    ]
    version_id = _store_version(db, manuscript_id, None, {'op': 'import'}, segments, relations)
    db.execute('INSERT INTO manuscript_heads (manuscript_id, version_id) VALUES (?, ?)', (manuscript_id, version_id))
    return version_id


def read_current_version(db, manuscript_id):
    row = db.execute('SELECT version_id FROM manuscript_heads WHERE manuscript_id = ?', (manuscript_id,)).fetchone()
    if row is None:
        raise BusinessError(404, 'unknown_manuscript')
    return row['version_id']


def append_version(db, parent, edit, segments, relations, *, insert_at=None):
    manuscript_id = parent['manuscript_id']
    version_id = _store_version(
        db, manuscript_id, parent['version_id'], edit, segments, relations, insert_at,
    )
    db.execute('UPDATE manuscript_heads SET version_id = ? WHERE manuscript_id = ?', (version_id, manuscript_id))
    return version_id


def read_version_record(db, version_id):
    row = db.execute('''
        SELECT version_id, manuscript_id, parent_version_id, edit_json, segments_json
        FROM versions WHERE version_id = ?
    ''', (version_id,)).fetchone()
    if row is None:
        raise BusinessError(404, 'unknown_version')
    return {
        'version_id': row['version_id'],
        'manuscript_id': row['manuscript_id'],
        'parent_version_id': row['parent_version_id'],
        'edit': json.loads(row['edit_json']),
        'segments': json.loads(row['segments_json']),
    }
