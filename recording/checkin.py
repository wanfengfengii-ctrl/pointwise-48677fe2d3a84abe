from proof.history import read_proof
from recording.batches import bind_batch, read_batch
from recording.takes import append_take
from source.database import BusinessError


def register_reading(db, batch_id, proof_id, item_id, text):
    batch = read_batch(db, batch_id)
    if batch is not None and batch['proof_id'] != proof_id:
        raise BusinessError(409, 'batch_proof_conflict')

    proof = read_proof(db, proof_id)
    if not any(item['item_id'] == item_id for item in proof['items']):
        raise BusinessError(422, 'foreign_item')
    if batch is None:
        bind_batch(db, batch_id, proof_id)
    return dict(append_take(db, batch_id, item_id, text), proof_id=proof_id)
