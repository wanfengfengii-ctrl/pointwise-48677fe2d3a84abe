from paired.groups import open_paired_group, pair_status
from paired.handoffs import get_receipt, issue_paired_handoff, withdraw_source
from paired.eligibility import prepare_pair
from paired.sources import register_source
from source.database import BusinessError
from source.segments import validate_text
from urllib.parse import parse_qs
import re


def _identifier(value, field):
    if not isinstance(value, str):
        raise BusinessError(400, f'invalid_{field}')
    validate_text(value, field)
    if not value:
        raise BusinessError(400, f'invalid_{field}')
    return value


def _positive_int(value, field):
    if type(value) is not int or value < 1:
        raise BusinessError(400, f'invalid_{field}')
    return value


def _non_negative_int(value, field):
    if type(value) is not int or value < 0:
        raise BusinessError(400, f'invalid_{field}')
    return value


def _segments(value):
    if not isinstance(value, list):
        raise BusinessError(400, 'invalid_segments')
    result = []
    for segment in value:
        if not isinstance(segment, list) or not segment:
            raise BusinessError(400, 'invalid_segments')
        result.append([_identifier(item_id, 'item_id') for item_id in segment])
    return result


def _editions(value):
    if not isinstance(value, list) or len(value) != 2:
        raise BusinessError(400, 'invalid_editions')
    result = []
    for edition in value:
        if not isinstance(edition, dict):
            raise BusinessError(400, 'invalid_editions')
        result.append({
            'proof_id': _positive_int(edition.get('proof_id'), 'proof_id'),
            'segments': _segments(edition.get('segments')),
        })
    return result


def _texts(value):
    if not isinstance(value, list) or not value:
        raise BusinessError(400, 'invalid_texts')
    return [validate_text(text, 'text') for text in value]


def _authorizations(value):
    if not isinstance(value, list) or not value:
        raise BusinessError(400, 'invalid_authorizations')
    result = []
    for authorization in value:
        if not isinstance(authorization, dict):
            raise BusinessError(400, 'invalid_authorizations')
        result.append({
            'proof_id': _positive_int(authorization.get('proof_id'), 'proof_id'),
            'segment_no': _positive_int(authorization.get('segment_no'), 'segment_no'),
            'start': _non_negative_int(authorization.get('start'), 'start'),
            'end': _positive_int(authorization.get('end'), 'end'),
        })
    return result


PAIRED_READ_ROUTES = {
    '/paired-handoffs': 'pair_id',
    '/paired-handoffs/receipt': 'handoff_id',
}


def dispatch_paired_read(db, target):
    field = PAIRED_READ_ROUTES.get(target.path)
    if field is None:
        raise BusinessError(404, 'unknown_route')
    try:
        query = parse_qs(
            target.query, keep_blank_values=True, strict_parsing=True,
            encoding='utf-8', errors='strict', max_num_fields=1,
        )
    except ValueError as exc:
        raise BusinessError(400, 'invalid_query') from exc
    if set(query) != {field} or len(query[field]) != 1:
        raise BusinessError(400, 'invalid_query')
    raw = query[field][0]
    if field == 'handoff_id':
        if re.fullmatch(r'[1-9][0-9]{0,18}', raw) is None:
            raise BusinessError(400, 'invalid_handoff_id')
        return 200, get_receipt(db, int(raw))
    return 200, pair_status(db, _identifier(raw, 'pair_id'))


def dispatch_paired_write(db, path, body):
    if path == '/paired-handoffs':
        result = open_paired_group(
            db,
            _identifier(body.get('pair_id'), 'pair_id'),
            _editions(body.get('editions')),
        )
        return 201, result
    if path == '/paired-handoffs/source':
        result = register_source(
            db,
            _identifier(body.get('pair_id'), 'pair_id'),
            _identifier(body.get('source_id'), 'source_id'),
            _texts(body.get('texts')),
            _authorizations(body.get('authorizations')),
        )
        return 201, result
    if path == '/paired-handoffs/prepare':
        pair_id = _identifier(body.get('pair_id'), 'pair_id')
        prepare_pair(db, pair_id)
        return 200, pair_status(db, pair_id)
    if path == '/paired-handoffs/withdraw':
        result = withdraw_source(
            db,
            _identifier(body.get('pair_id'), 'pair_id'),
            _identifier(body.get('source_id'), 'source_id'),
        )
        return 200, result
    if path == '/paired-handoffs/issue':
        status, result = issue_paired_handoff(
            db,
            _identifier(body.get('pair_id'), 'pair_id'),
            _positive_int(body.get('proof_id'), 'proof_id'),
        )
        return status, result
    raise BusinessError(404, 'unknown_route')
