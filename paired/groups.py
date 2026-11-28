from paired.storage import (
    load_editions,
    read_group,
    read_issued_handoffs,
)
from proof.history import read_proof
from source.database import BusinessError
import json


def open_paired_group(db, pair_id, editions):
    if db.execute('SELECT 1 FROM paired_groups WHERE pair_id = ?', (pair_id,)).fetchone():
        raise BusinessError(409, 'duplicate_pair')

    proofs = []
    for edition in editions:
        proof_id = edition['proof_id']
        proof = read_proof(db, proof_id)
        segments = edition['segments']
        proofs.append((proof, segments))

    first_manuscript = proofs[0][0]['manuscript_id']
    if any(proof['manuscript_id'] != first_manuscript for proof, _ in proofs):
        raise BusinessError(422, 'foreign_manuscript')
    if len({proof['proof_id'] for proof, _ in proofs}) != len(proofs):
        raise BusinessError(422, 'duplicate_proof')

    stored_segments = []
    for proof, segments in proofs:
        item_ids = [item['item_id'] for item in proof['items']]
        flattened = [item_id for segment in segments for item_id in segment]
        if flattened != item_ids or len(flattened) != len(set(flattened)):
            raise BusinessError(422, 'invalid_segment_coverage')
        stored_segments.append(segments)

    db.execute('INSERT INTO paired_groups (pair_id) VALUES (?)', (pair_id,))
    for edition_index, ((proof, _), segments) in enumerate(zip(proofs, stored_segments)):
        db.execute('''
            INSERT INTO paired_editions (pair_id, edition_index, proof_id, segments_json)
            VALUES (?, ?, ?, ?)
        ''', (pair_id, edition_index, proof['proof_id'], json.dumps(segments, ensure_ascii=False)))
    return pair_status(db, pair_id)


def pair_status(db, pair_id):
    group = read_group(db, pair_id)
    editions = load_editions(db, pair_id)
    issued = {entry['edition_index']: entry['handoff_id'] for entry in read_issued_handoffs(db, pair_id)}
    return {
        'pair_id': pair_id,
        'prepared': bool(group['prepared']),
        'editions': [
            {
                'proof_id': edition['proof_id'],
                'handoff_id': issued.get(edition['edition_index']),
            }
            for edition in editions
        ],
    }
