from paired.eligibility import solve_joint
from paired.storage import (
    edition_index_for_proof,
    load_editions,
    read_group,
    read_issued_handoff_by_proof,
    read_issued_handoffs,
    read_receipt,
    store_issued_handoff,
)
from proof.history import read_proof
from source.database import BusinessError


def _fixed_assignments(db, pair_id):
    fixed = {}
    for entry in read_issued_handoffs(db, pair_id):
        for segment in entry['snapshot']['segments']:
            fixed[(entry['edition_index'], segment['segment_no'])] = {
                'source_id': segment['source_id'],
                'start': segment['start'],
                'end': segment['end'],
            }
    return fixed


def issue_paired_handoff(db, pair_id, proof_id):
    group = read_group(db, pair_id)
    edition_index = edition_index_for_proof(db, pair_id, proof_id)
    existing = read_issued_handoff_by_proof(db, pair_id, edition_index)
    if existing is not None:
        return 200, existing
    if not group['prepared']:
        raise BusinessError(409, 'pair_not_prepared')

    solution = solve_joint(db, pair_id, fixed=_fixed_assignments(db, pair_id))
    if solution is None:
        raise BusinessError(409, 'joint_eligibility_insufficient')

    proof = read_proof(db, proof_id)
    editions = load_editions(db, pair_id)
    segments = editions[edition_index]['segments']
    item_by_id = {item['item_id']: item for item in proof['items']}

    segment_records = []
    item_records = []
    for segment_no, segment_item_ids in enumerate(segments, start=1):
        interval = solution[(edition_index, segment_no)]
        segment_records.append({
            'segment_no': segment_no,
            'source_id': interval['source_id'],
            'start': interval['start'],
            'end': interval['end'],
        })
        for offset, item_id in enumerate(segment_item_ids):
            proof_item = item_by_id[item_id]
            item_records.append({
                'item_id': item_id,
                'sequence': proof_item['sequence'],
                'text': proof_item['text'],
                'proof_origin': proof_item['origin'],
                'source_id': interval['source_id'],
                'source_position': interval['start'] + offset,
            })

    cursor = db.execute('SELECT COALESCE(MAX(handoff_id), 0) + 1 AS next_id FROM paired_handoffs')
    handoff_id = cursor.fetchone()['next_id']
    snapshot = {
        'pair_id': pair_id,
        'proof_id': proof_id,
        'handoff_id': handoff_id,
        'receipt': f'paired-handoff:{handoff_id}',
        'segments': segment_records,
        'items': item_records,
    }
    store_issued_handoff(db, pair_id, edition_index, proof_id, snapshot)
    return 201, snapshot


def withdraw_source(db, pair_id, source_id):
    read_group(db, pair_id)
    source_row = db.execute('''
        SELECT source_id, withdrawn FROM paired_sources WHERE pair_id = ? AND source_id = ?
    ''', (pair_id, source_id)).fetchone()
    if source_row is None or source_row['withdrawn']:
        raise BusinessError(404, 'unknown_source')

    adopted = False
    for entry in read_issued_handoffs(db, pair_id):
        for segment in entry['snapshot']['segments']:
            if segment['source_id'] == source_id:
                adopted = True
                break
    if adopted:
        raise BusinessError(409, 'source_adopted')

    if solve_joint(db, pair_id, fixed=_fixed_assignments(db, pair_id),
                   excluded_sources=(source_id,)) is None:
        raise BusinessError(409, 'joint_eligibility_insufficient')

    db.execute('''
        UPDATE paired_sources SET withdrawn = 1 WHERE pair_id = ? AND source_id = ?
    ''', (pair_id, source_id))
    return {'pair_id': pair_id, 'source_id': source_id, 'withdrawn': True}


def get_receipt(db, handoff_id):
    return read_receipt(db, handoff_id)
