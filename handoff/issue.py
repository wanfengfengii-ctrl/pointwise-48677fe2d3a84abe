from handoff.eligibility import evaluate_handoff
from handoff.history import store_handoff


def issue_handoff(db, batch_id):
    eligibility = evaluate_handoff(db, batch_id)
    if eligibility['pending_item_ids']:
        return {
            'status': 'pending',
            'batch_id': batch_id,
            'proof_id': eligibility['proof_id'],
            'pending_item_ids': eligibility['pending_item_ids'],
        }
    return store_handoff(db, batch_id, eligibility['proof_id'], eligibility['items'])
