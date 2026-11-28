from handoff.retake_review import read_confirmed_retakes
from recording.progress import get_progress


def evaluate_handoff(db, batch_id):
    progress = get_progress(db, batch_id)
    retakes = read_confirmed_retakes(db, batch_id)
    originals = progress['eligible_originals']
    pending = []
    adopted = []
    for item in progress['items']:
        item_id = item['item_id']
        if item_id in retakes:
            source = retakes[item_id]
            kind = 'retake'
        elif item_id in originals:
            source = originals[item_id]
            kind = 'original'
        else:
            pending.append(item_id)
            continue
        adopted.append({
            'item_id': item_id,
            'sequence': item['sequence'],
            'text': source['text'],
            'proof_origin': item['origin'],
            'adopted_from': {
                'kind': kind,
                'batch_id': source['batch_id'],
                'item_id': source['item_id'],
                'take_id': source['take_id'],
                'take_no': source['take_no'],
            },
        })
    return {
        'batch_id': batch_id,
        'proof_id': progress['proof_id'],
        'pending_item_ids': pending,
        'items': adopted,
    }
