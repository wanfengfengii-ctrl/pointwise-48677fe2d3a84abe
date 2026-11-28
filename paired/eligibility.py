from paired.sources import build_options
from paired.storage import read_group
from source.database import BusinessError


def _conflicts(first, second):
    """Two adopted intervals conflict only when they reuse the same reading item."""
    if first['source_id'] != second['source_id']:
        return False
    return first['start'] < second['end'] and second['start'] < first['end']


def solve_joint(db, pair_id, *, fixed=None, excluded_sources=()):
    """Find a joint assignment of one interval per segment across both editions.

    ``fixed`` maps (edition_index, segment_no) to the interval that must be used
    (already fixed by an issued handoff). Returns the assignment dict or None.
    """
    editions, options = build_options(db, pair_id, excluded_sources=excluded_sources)
    variables = []
    for edition in editions:
        for segment_no in range(1, len(edition['segments']) + 1):
            variables.append((edition['edition_index'], segment_no))

    fixed = dict(fixed or {})
    assignment = {}
    for variable, interval in fixed.items():
        if variable not in variables:
            return None
        matching = [candidate for candidate in options[variable] if candidate == interval]
        if not matching:
            return None
        assignment[variable] = matching[0]

    remaining = [variable for variable in variables if variable not in assignment]

    def compatible(variable, interval, current):
        for other_variable, other_interval in current.items():
            if _conflicts(interval, other_interval):
                return False
        return True

    def backtrack(current, pending):
        if not pending:
            return dict(current)
        # Minimum remaining values, then deterministic variable ordering.
        variable = min(
            pending,
            key=lambda candidate: (
                sum(1 for option in options[candidate] if compatible(candidate, option, current)),
                candidate[0], candidate[1],
            ),
        )
        next_pending = [candidate for candidate in pending if candidate != variable]
        for interval in options[variable]:
            if not compatible(variable, interval, current):
                continue
            # Forward checking: every still-open variable must retain an option.
            current[variable] = interval
            viable = True
            for other in next_pending:
                if not any(compatible(other, option, current) for option in options[other]):
                    viable = False
                    break
            if viable:
                result = backtrack(current, next_pending)
                if result is not None:
                    return result
            del current[variable]
        return None

    return backtrack(assignment, remaining)


def prepare_pair(db, pair_id):
    group = read_group(db, pair_id)
    if group['prepared']:
        return
    if solve_joint(db, pair_id) is None:
        raise BusinessError(409, 'joint_eligibility_insufficient')
    db.execute('UPDATE paired_groups SET prepared = 1 WHERE pair_id = ?', (pair_id,))
