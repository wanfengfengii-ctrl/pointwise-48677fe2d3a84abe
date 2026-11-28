from revision.breakpoint_lookup import resolve_edit_breakpoint
from revision.version_reads import read_version
from revision.versions import append_version, read_current_version
from source.database import BusinessError


def _delete_segments(parent, segment_ids):
    requested = set(segment_ids)
    known = {segment['segment_id'] for segment in parent['segments']}
    if not requested <= known:
        raise BusinessError(422, 'invalid_delete_segments')

    surviving = []
    removed_before = [0]
    for segment in parent['segments']:
        is_removed = segment['segment_id'] in requested
        removed_before.append(removed_before[-1] + is_removed)
        if not is_removed:
            surviving.append(segment)
    relations = [
        dict(relation, position=relation['position'] - removed_before[relation['position']])
        for relation in parent['breakpoints']
    ]
    return surviving, relations


def _insert_positions(relations, selected):
    return [
        dict(relation, position=relation['position'] + (relation['order'] > selected['order']))
        for relation in relations
    ]


def apply_edit(db, manuscript_id, parent_version_id, edit):
    parent = read_version(db, parent_version_id)
    if parent['manuscript_id'] != manuscript_id:
        raise BusinessError(422, 'foreign_parent')
    if read_current_version(db, manuscript_id) != parent_version_id:
        raise BusinessError(409, 'stale_parent')

    if edit['op'] == 'delete':
        segments, relations = _delete_segments(parent, edit['segment_ids'])
        version_id = append_version(db, parent, edit, segments, relations)
    elif edit['op'] == 'insert':
        selected = resolve_edit_breakpoint(db, parent, edit['breakpoint_id'])
        relations = _insert_positions(parent['breakpoints'], selected)
        version_id = append_version(
            db, parent, edit, parent['segments'], relations, insert_at=selected['position'],
        )
    else:
        raise BusinessError(400, 'invalid_op')
    return read_version(db, version_id)
