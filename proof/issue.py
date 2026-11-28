from proof.cues import read_manuscript_cues
from proof.history import store_proof
from proof.reading_order import assemble_reading_order
from revision.version_reads import read_version


def issue_proof(db, version_id):
    version = read_version(db, version_id)
    cues = read_manuscript_cues(db, version['manuscript_id'])
    reading = assemble_reading_order(db, version, cues)
    return store_proof(db, version, reading)
