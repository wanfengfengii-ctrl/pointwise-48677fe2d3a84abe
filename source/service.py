import argparse
from http.server import ThreadingHTTPServer

from handoff.history import initialize_handoffs
from handoff.retake_review import initialize_retake_reviews
from paired.storage import initialize_paired
from proof.cues import initialize_cues
from proof.history import initialize_proofs
from recording.batches import initialize_batches
from recording.takes import initialize_takes
from revision.breakpoint_lookup import initialize_breakpoint_relations
from revision.versions import initialize_versions
from source.breakpoints import initialize_original_breakpoints
from source.database import write_transaction
from source.http_api import make_request_handler
from source.intake import initialize_manuscripts
from source.segments import initialize_segments


def initialize_database(database_path):
    with write_transaction(database_path) as db:
        for initialize in (
            initialize_manuscripts,
            initialize_segments,
            initialize_original_breakpoints,
            initialize_versions,
            initialize_breakpoint_relations,
            initialize_cues,
            initialize_proofs,
            initialize_batches,
            initialize_takes,
            initialize_retake_reviews,
            initialize_handoffs,
            initialize_paired,
        ):
            initialize(db)


def create_server(database_path, port):
    initialize_database(database_path)
    handler = make_request_handler(database_path)
    return ThreadingHTTPServer(('127.0.0.1', port), handler)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Local audio lesson proof and recording service')
    parser.add_argument('--db', required=True, help='SQLite database path')
    parser.add_argument('--port', type=int, default=8765)
    args = parser.parse_args(argv)
    if not 0 <= args.port <= 65535:
        parser.error('--port must be between 0 and 65535')
    with create_server(args.db, args.port) as server:
        host, port = server.server_address
        print(f'Listening on http://{host}:{port}', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
