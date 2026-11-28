from proof.history import read_proof
from recording.batches import read_batch
from recording.comparison import compare_takes
from recording.takes import read_batch_takes
from source.database import BusinessError


def get_progress(db, batch_id):
    batch = read_batch(db, batch_id)
    if batch is None:
        raise BusinessError(404, 'unknown_batch')
    proof = read_proof(db, batch['proof_id'])
    comparisons = compare_takes(proof['items'], read_batch_takes(db, batch_id))
    return dict(batch, items=proof['items'], **comparisons)
