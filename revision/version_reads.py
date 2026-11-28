from revision.breakpoint_lookup import read_breakpoint_relations
from revision.versions import read_version_record


def read_version(db, version_id):
    record = read_version_record(db, version_id)
    record['breakpoints'] = read_breakpoint_relations(db, version_id)
    return record
