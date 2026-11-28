from http.server import BaseHTTPRequestHandler
import json
import re
from urllib.parse import parse_qs, urlsplit

from handoff.history import read_handoff
from handoff.issue import issue_handoff
from handoff.retake_review import confirm_retake
from paired.http_routes import dispatch_paired_read, dispatch_paired_write
from proof.cues import register_cue
from proof.history import read_proof
from proof.issue import issue_proof
from recording.checkin import register_reading
from recording.progress import get_progress
from revision.edits import apply_edit
from revision.version_reads import read_version
from source.database import BusinessError, read_transaction, write_transaction
from source.intake import import_manuscript, read_manuscript
from source.segments import validate_text


MAX_BODY_BYTES = 1024 * 1024
SQLITE_INT_MAX = 2**63 - 1


def _identifier(value, field):
    value = validate_text(value, field)
    if not value:
        raise BusinessError(400, f'invalid_{field}')
    return value


def _integer(value, field, minimum=1):
    if type(value) is not int or not minimum <= value <= SQLITE_INT_MAX:
        raise BusinessError(400, f'invalid_{field}')
    return value


def _segment_ids(values):
    if not isinstance(values, list) or not values:
        raise BusinessError(400, 'invalid_segment_ids')
    ids = [_identifier(value, 'segment_id') for value in values]
    if len(ids) != len(set(ids)):
        raise BusinessError(400, 'duplicate_segment_ids')
    return ids


def _edit_body(body):
    op = body.get('op')
    if op == 'delete':
        return {'op': 'delete', 'segment_ids': _segment_ids(body.get('segment_ids'))}
    if op == 'insert':
        return {
            'op': 'insert',
            'breakpoint_id': _integer(body.get('breakpoint_id'), 'breakpoint_id'),
            'text': validate_text(body.get('text'), 'text'),
        }
    raise BusinessError(400, 'invalid_op')


READ_ROUTES = {
    '/manuscripts': ('manuscript_id', _identifier, read_manuscript),
    '/versions': ('version_id', _integer, read_version),
    '/proofs': ('proof_id', _integer, read_proof),
    '/progress': ('batch_id', _identifier, get_progress),
    '/handoffs': ('handoff_id', _integer, read_handoff),
}


def _dispatch_read(db, target):
    route = READ_ROUTES.get(target.path)
    if route is None:
        raise BusinessError(404, 'unknown_route')
    field, validate, read = route
    try:
        query = parse_qs(
            target.query, keep_blank_values=True, strict_parsing=True,
            encoding='utf-8', errors='strict', max_num_fields=1,
        )
    except ValueError as exc:
        raise BusinessError(400, 'invalid_query') from exc
    if set(query) != {field} or len(query[field]) != 1:
        raise BusinessError(400, 'invalid_query')
    value = query[field][0]
    if validate is _integer:
        if re.fullmatch(r'[1-9][0-9]{0,18}', value) is None:
            raise BusinessError(400, f'invalid_{field}')
        value = int(value)
    return 200, read(db, validate(value, field))


def _dispatch_write(db, path, body):
    if path == '/manuscripts':
        return 201, import_manuscript(
            db, _identifier(body.get('manuscript_id'), 'manuscript_id'),
            body.get('segments'), body.get('breakpoint_positions'),
        )
    if path == '/edits':
        return 201, apply_edit(
            db, _identifier(body.get('manuscript_id'), 'manuscript_id'),
            _integer(body.get('parent_version_id'), 'parent_version_id'), _edit_body(body),
        )
    if path == '/cues':
        return 201, register_cue(
            db, _identifier(body.get('manuscript_id'), 'manuscript_id'),
            _integer(body.get('breakpoint_id'), 'breakpoint_id'),
            _integer(body.get('occurrence'), 'occurrence', minimum=-(2**63)),
            validate_text(body.get('text'), 'text'),
        )
    if path == '/proofs':
        return 201, issue_proof(db, _integer(body.get('version_id'), 'version_id'))
    if path == '/readings':
        return 201, register_reading(
            db, _identifier(body.get('batch_id'), 'batch_id'), _integer(body.get('proof_id'), 'proof_id'),
            _identifier(body.get('item_id'), 'item_id'), validate_text(body.get('text'), 'text'),
        )
    if path == '/retakes':
        return 201, confirm_retake(
            db, _identifier(body.get('batch_id'), 'batch_id'), _identifier(body.get('item_id'), 'item_id'),
            _integer(body.get('take_id'), 'take_id'),
        )
    if path == '/handoffs':
        result = issue_handoff(db, _identifier(body.get('batch_id'), 'batch_id'))
        return (409 if result['status'] == 'pending' else 201), result
    raise BusinessError(404, 'unknown_route')


def dispatch_request(db, method, path, body=None):
    try:
        target = urlsplit(path)
    except ValueError as exc:
        raise BusinessError(400, 'invalid_target') from exc
    if target.scheme or target.netloc or target.fragment:
        raise BusinessError(400, 'invalid_target')
    if method == 'GET':
        if target.path.startswith('/paired-handoffs'):
            return dispatch_paired_read(db, target)
        return _dispatch_read(db, target)
    if method == 'POST':
        if target.query or not isinstance(body, dict):
            raise BusinessError(400, 'invalid_request')
        if target.path.startswith('/paired-handoffs'):
            return dispatch_paired_write(db, target.path, body)
        return _dispatch_write(db, target.path, body)
    raise BusinessError(405, 'method_not_allowed')


def _reject_constant(value):
    raise ValueError(value)


def make_request_handler(database_path):
    class RequestHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            self._handle('GET')

        def do_POST(self):
            self._handle('POST')

        def log_message(self, format, *args):
            pass

        def _read_json(self):
            length_header = self.headers.get('Content-Length', '')
            if self.headers.get_content_type() != 'application/json':
                raise BusinessError(400, 'expected_json_content_type')
            if re.fullmatch(r'[0-9]{1,10}', length_header) is None:
                raise BusinessError(400, 'invalid_content_length')
            length = int(length_header)
            if not 0 < length <= MAX_BODY_BYTES:
                raise BusinessError(400, 'invalid_content_length')
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise BusinessError(400, 'incomplete_request_body')
            try:
                return json.loads(raw.decode('utf-8'), parse_constant=_reject_constant)
            except (ValueError, RecursionError) as exc:
                raise BusinessError(400, 'invalid_json') from exc

        def _handle(self, method):
            try:
                body = self._read_json() if method == 'POST' else None
                transaction = write_transaction if method == 'POST' else read_transaction
                with transaction(database_path) as db:
                    status, value = dispatch_request(db, method, self.path, body)
            except BusinessError as exc:
                status, value = exc.status, {'error': exc.code}
            self._send_json(status, value)

        def _send_json(self, status, value):
            data = json.dumps(value, ensure_ascii=False).encode('utf-8')
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return RequestHandler
