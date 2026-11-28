import json

from paired.storage import (
    load_editions,
    read_authorizations,
    read_group,
)
from proof.history import read_proof
from source.database import BusinessError


def _edition_segments(db, pair_id):
    """Return {proof_id: {segment_no: [item_id, ...]}} for the pair."""
    result = {}
    for edition in load_editions(db, pair_id):
        result[edition['proof_id']] = {
            segment_no: segment
            for segment_no, segment in enumerate(edition['segments'], start=1)
        }
    return result


def register_source(db, pair_id, source_id, texts, authorizations):
    group = read_group(db, pair_id)
    if group['prepared']:
        raise BusinessError(409, 'pair_prepared')
    if db.execute('''
        SELECT 1 FROM paired_sources WHERE pair_id = ? AND source_id = ?
    ''', (pair_id, source_id)).fetchone():
        raise BusinessError(409, 'duplicate_source')

    segments_by_proof = _edition_segments(db, pair_id)
    proofs_cache = {}

    def proof_snapshot(proof_id):
        if proof_id not in proofs_cache:
            proofs_cache[proof_id] = read_proof(db, proof_id)
        return proofs_cache[proof_id]

    checked = []
    for authorization in authorizations:
        proof_id = authorization['proof_id']
        segment_no = authorization['segment_no']
        start = authorization['start']
        end = authorization['end']
        if proof_id not in segments_by_proof:
            raise BusinessError(422, 'foreign_proof')
        edition_segments = segments_by_proof[proof_id]
        if segment_no not in edition_segments:
            raise BusinessError(422, 'foreign_segment')
        if not 0 <= start < end <= len(texts):
            raise BusinessError(422, 'authorization_out_of_range')
        segment_item_ids = edition_segments[segment_no]
        proof = proof_snapshot(proof_id)
        item_by_id = {item['item_id']: item for item in proof['items']}
        expected_texts = [item_by_id[item_id]['text'] for item_id in segment_item_ids]
        if texts[start:end] != expected_texts:
            raise BusinessError(422, 'authorization_text_mismatch')
        checked.append((proof_id, segment_no, start, end))

    next_order_row = db.execute('''
        SELECT COALESCE(MAX(source_order), 0) + 1 AS next_order FROM paired_sources WHERE pair_id = ?
    ''', (pair_id,)).fetchone()
    source_order = next_order_row['next_order']
    db.execute('''
        INSERT INTO paired_sources (pair_id, source_id, source_order, texts_json)
        VALUES (?, ?, ?, ?)
    ''', (pair_id, source_id, source_order, json.dumps(texts, ensure_ascii=False)))
    for proof_id, segment_no, start, end in checked:
        db.execute('''
            INSERT INTO paired_authorizations
                (pair_id, source_id, source_order, proof_id, segment_no, start, end)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        ''', (pair_id, source_id, source_order, proof_id, segment_no, start, end))
    return {'pair_id': pair_id, 'source_id': source_id}


def build_options(db, pair_id, excluded_sources=()):
    """Build candidate intervals for every edition segment from active sources."""
    excluded = set(excluded_sources)
    editions = load_editions(db, pair_id)
    options = {}
    for edition in editions:
        proof_id = edition['proof_id']
        for segment_no in range(1, len(edition['segments']) + 1):
            key = (edition['edition_index'], segment_no)
            candidates = []
            for authorization in read_authorizations(db, pair_id):
                source_id = authorization['source_id']
                if source_id in excluded:
                    continue
                if authorization['proof_id'] != proof_id or authorization['segment_no'] != segment_no:
                    continue
                candidates.append({
                    'source_id': source_id,
                    'start': authorization['start'],
                    'end': authorization['end'],
                })
            candidates.sort(key=lambda candidate: (candidate['source_id'], candidate['start'], candidate['end']))
            options[key] = candidates
    return editions, options
