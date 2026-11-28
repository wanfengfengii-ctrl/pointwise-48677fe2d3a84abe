from concurrent.futures import ThreadPoolExecutor

from tests.support import HTTPCase, texts


class InitializationTests(HTTPCase):
    def test_repeated_initialization_keeps_user_state(self):
        base = self.import稿('manual', ('A', 'B'), (1,))
        anchor = base['breakpoints'][0]
        revised = self.insert(base, anchor, 'X')
        cue = self.cue('manual', anchor, 17, 'pause')
        proof = self.proof(revised)
        self.reading('batch', proof, proof['items'][0], 'A')
        before = self.get('/progress', batch_id='batch')
        self.service.restart()
        self.service.restart()
        duplicate = self.post('/manuscripts', 409, manuscript_id='manual', segments=['changed'], breakpoint_positions=[])
        self.assertEqual(duplicate, {'error': 'duplicate_manuscript'})
        self.assertEqual(self.get('/manuscripts', manuscript_id='manual')['current_version_id'], revised['version_id'])
        self.assertEqual(self.get('/versions', version_id=revised['version_id']), revised)
        self.assertEqual(self.get('/proofs', proof_id=proof['proof_id']), proof)
        self.assertEqual(self.get('/progress', batch_id='batch'), before)
        reissued = self.proof(revised)
        self.assertEqual(texts(reissued), ['A', 'pause', 'X', 'B'])
        self.assertEqual(reissued['items'][1]['origin'], cue['origin'])

    def test_only_one_edit_advances_a_shared_parent(self):
        base = self.import稿('manual', ('A',), (1,))
        body = {
            'manuscript_id': 'manual', 'parent_version_id': base['version_id'],
            'op': 'insert', 'breakpoint_id': base['breakpoints'][0]['breakpoint_id'],
        }
        with ThreadPoolExecutor(max_workers=2) as executor:
            requests = [
                executor.submit(self.service.request, 'POST', '/edits', body=dict(body, text=word))
                for word in ('X', 'Y')
            ]
            results = [request.result() for request in requests]
        self.assertEqual(sorted(status for status, _ in results), [201, 409])
        winner = next(version for status, version in results if status == 201)
        self.assertEqual(next(error for status, error in results if status == 409), {'error': 'stale_parent'})
        self.assertEqual(self.get('/manuscripts', manuscript_id='manual')['current_version_id'], winner['version_id'])
        self.assertEqual(texts(self.proof(winner)), ['A', winner['edit']['text']])
