from tests.support import HTTPCase, texts


class ProofFlowTests(HTTPCase):
    def test_original_cues(self):
        version = self.import稿('manual', ('A', 'B', 'C'), (1, 3))
        first, second = version['breakpoints']
        self.cue('manual', second, 20, 'pause')
        self.cue('manual', first, 10, 'pause')
        proof = self.proof(version)
        self.assertEqual(texts(proof), ['A', 'pause', 'B', 'C', 'pause'])
        cue_origins = [item['origin'] for item in proof['items'] if item['kind'] == 'cue']
        self.assertEqual([cue['occurrence'] for cue in cue_origins], [10, 20])
        self.assertEqual([cue['breakpoint_id'] for cue in cue_origins], [first['breakpoint_id'], second['breakpoint_id']])

    def test_import_occurrences(self):
        version = self.import稿('repeat', ('same', 'same'), (2, 0))
        first, second = version['segments']
        self.assertNotEqual(first['segment_id'], second['segment_id'])
        self.assertEqual([point['position'] for point in version['breakpoints']], [0, 2])
        proof = self.proof(version)
        self.assertEqual(texts(proof), ['same', 'same'])
        origins = [item['origin'] for item in proof['items']]
        self.assertEqual([origin['original_index'] for origin in origins], [0, 1])
        self.assertEqual([origin['original_segment_id'] for origin in origins], [first['original_segment_id'], second['original_segment_id']])
        self.assertEqual(self.get('/manuscripts', manuscript_id='repeat')['import_order'], version['import_order'])

    def test_cue_occurrences(self):
        version = self.import稿('manual', ('A',), (0,))
        anchor = version['breakpoints'][0]
        self.cue('manual', anchor, 20, 'same')
        self.cue('manual', anchor, 10, 'same')
        self.assertEqual(self.cue('manual', anchor, 10, 'changed', status=409), {'error': 'duplicate_cue_occurrence'})
        proof = self.proof(version)
        self.assertEqual(texts(proof), ['same', 'same', 'A'])
        self.assertEqual([item['origin']['occurrence'] for item in proof['items'][:2]], [10, 20])

    def test_cue_only(self):
        version = self.import稿('cue-only', (), (0,))
        cue = self.cue('cue-only', version['breakpoints'][0], 1, 'ready')
        proof = self.proof(version)
        self.assertEqual(texts(proof), ['ready'])
        self.assertEqual(proof['items'][0]['origin'], cue['origin'])

    def test_insert_at_original_breakpoint(self):
        base = self.import稿('manual', ('A', 'B'), (1,))
        anchor = base['breakpoints'][0]
        self.cue('manual', anchor, 10, 'pause')
        old = self.proof(base)
        revised = self.insert(base, anchor, 'X')
        proof = self.proof(revised)
        self.assertEqual(texts(proof), ['A', 'pause', 'X', 'B'])
        self.assertEqual(proof['items'][2]['origin'], {
            'type': 'insertion', 'manuscript_id': 'manual',
            'created_in_version_id': revised['version_id'], 'after_breakpoint_id': anchor['breakpoint_id'],
        })
        self.assertEqual(texts(old), ['A', 'pause', 'B'])
        self.assertEqual(self.get('/proofs', proof_id=old['proof_id']), old)

    def test_linear_delete(self):
        base = self.import稿('manual', ('A', 'B', 'C'), (1, 3))
        revised = self.delete(base, base['segments'][1])
        self.assertEqual(revised['parent_version_id'], base['version_id'])
        self.assertEqual(revised['edit'], {'op': 'delete', 'segment_ids': [base['segments'][1]['segment_id']]})
        self.assertEqual(revised['segments'], [base['segments'][0], base['segments'][2]])
        self.assertEqual([point['position'] for point in revised['breakpoints']], [1, 2])
        proof = self.proof(revised)
        self.assertEqual([item['origin']['original_index'] for item in proof['items']], [0, 2])
        newer = self.insert(revised, base['breakpoints'][0], 'X')
        self.assertEqual(texts(self.proof(newer)), ['A', 'X', 'C'])
        self.assertEqual(self.get('/versions', version_id=base['version_id'])['segments'], base['segments'])

    def test_stale_parent(self):
        base = self.import稿('manual', ('A', 'B'), (1,))
        revised = self.insert(base, base['breakpoints'][0], 'X')
        self.assertEqual(self.delete(base, base['segments'][1], status=409), {'error': 'stale_parent'})
        self.assertEqual(self.get('/manuscripts', manuscript_id='manual')['current_version_id'], revised['version_id'])
        current = self.delete(revised, base['segments'][1])
        self.assertEqual(texts(self.proof(current)), ['A', 'X'])

    def test_requested_version(self):
        base = self.import稿('manual', ('A',), (1,))
        old = self.proof(base)
        self.insert(base, base['breakpoints'][0], 'X')
        self.cue('manual', base['breakpoints'][0], 2, 'late')
        reissued = self.proof(base)
        self.assertEqual(reissued['version_id'], base['version_id'])
        self.assertNotEqual(reissued['proof_id'], old['proof_id'])
        self.assertEqual(texts(reissued), ['A', 'late'])
        self.assertEqual(self.get('/proofs', proof_id=old['proof_id']), old)
        self.assertEqual(self.post('/proofs', 404, version_id=999), {'error': 'unknown_version'})
        self.assertEqual(self.get('/proofs', 404, proof_id=999), {'error': 'unknown_proof'})

    def test_foreign_breakpoint(self):
        base = self.import稿('manual', ('A',), (1,))
        other = self.import稿('other', ('B',), (0,))
        frozen = self.proof(base)
        foreign = other['breakpoints'][0]
        self.assertEqual(self.insert(base, foreign, 'X', status=422), {'error': 'foreign_breakpoint'})
        self.assertEqual(self.cue('manual', foreign, 1, 'bad', status=422), {'error': 'foreign_breakpoint'})
        self.assertEqual(self.get('/manuscripts', manuscript_id='manual')['current_version_id'], base['version_id'])
        version = self.get('/versions', version_id=base['version_id'])
        self.assertEqual(version['segments'], base['segments'])
        self.assertEqual(version['breakpoints'], base['breakpoints'])
        self.assertEqual(self.get('/proofs', proof_id=frozen['proof_id']), frozen)
        self.assertEqual(texts(self.proof(base)), ['A'])

    def test_invalid_import_and_delete_are_atomic(self):
        for bad_position in (None, True, -1, 2):
            with self.subTest(position=bad_position):
                self.post('/manuscripts', 400, manuscript_id='manual', segments=['A'], breakpoint_positions=[bad_position])
                self.get('/manuscripts', 404, manuscript_id='manual')
        base = self.import稿('manual', ('A',), (0,))
        other = self.import稿('other', ('B',), (1,))
        self.assertEqual(self.delete(base, base['segments'][0], other['segments'][0], status=422), {'error': 'invalid_delete_segments'})
        self.assertEqual(self.get('/manuscripts', manuscript_id='manual')['current_version_id'], base['version_id'])
        self.assertEqual(texts(self.proof(base)), ['A'])
