import http.client
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from urllib.parse import urlencode

from source.service import create_server


class LocalService:
    def __init__(self, path):
        self.path = path
        self.server = None
        self.thread = None

    def start(self):
        self.server = create_server(self.path, port=0)
        self.thread = Thread(target=self.server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
        self.thread.start()

    def stop(self):
        if self.server is not None:
            self.server.shutdown()
            self.server.server_close()
            self.thread.join(timeout=5)
            if self.thread.is_alive():
                raise RuntimeError('HTTP service thread did not terminate')
            self.server = None
            self.thread = None

    def restart(self):
        self.stop()
        self.start()

    def request(self, method, path, *, query=None, body=None):
        if query is not None:
            path = f'{path}?{urlencode(query)}'
        host, port = self.server.server_address
        connection = http.client.HTTPConnection(host, port, timeout=10)
        try:
            if body is None:
                connection.request(method, path)
            else:
                encoded = json.dumps(body).encode('utf-8')
                connection.request(method, path, encoded, {'Content-Type': 'application/json'})
            reply = connection.getresponse()
            return reply.status, json.loads(reply.read())
        finally:
            connection.close()


def texts(result):
    return [item['text'] for item in result['items']]


class HTTPCase(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix='lesson-studio-')
        self.addCleanup(temporary.cleanup)
        self.service = LocalService(Path(temporary.name) / 'studio.sqlite3')
        self.service.start()
        self.addCleanup(self.service.stop)

    def get(self, path, status=200, **query):
        actual, response = self.service.request('GET', path, query=query)
        self.assertEqual(actual, status, response)
        return response

    def post(self, path, status=201, **body):
        actual, response = self.service.request('POST', path, body=body)
        self.assertEqual(actual, status, response)
        return response

    def import稿(self, manuscript_id, segments=('A', 'B'), breakpoints=()):
        return self.post(
            '/manuscripts', manuscript_id=manuscript_id,
            segments=list(segments), breakpoint_positions=list(breakpoints),
        )

    def proof(self, version):
        return self.post('/proofs', version_id=version['version_id'])

    def cue(self, manuscript_id, breakpoint, occurrence, text, status=201):
        return self.post(
            '/cues', status, manuscript_id=manuscript_id,
            breakpoint_id=breakpoint['breakpoint_id'], occurrence=occurrence, text=text,
        )

    def insert(self, parent, breakpoint, text, status=201):
        return self.post(
            '/edits', status, manuscript_id=parent['manuscript_id'], parent_version_id=parent['version_id'],
            op='insert', breakpoint_id=breakpoint['breakpoint_id'], text=text,
        )

    def delete(self, parent, *segments, status=201):
        return self.post(
            '/edits', status, manuscript_id=parent['manuscript_id'], parent_version_id=parent['version_id'],
            op='delete', segment_ids=[segment['segment_id'] for segment in segments],
        )

    def reading(self, batch_id, proof, item, text, status=201):
        return self.post(
            '/readings', status, batch_id=batch_id, proof_id=proof['proof_id'], item_id=item['item_id'], text=text,
        )

    def confirm(self, batch_id, item, take, status=201):
        return self.post('/retakes', status, batch_id=batch_id, item_id=item['item_id'], take_id=take['take_id'])
