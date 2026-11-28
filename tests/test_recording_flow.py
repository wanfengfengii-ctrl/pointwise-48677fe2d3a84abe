from tests.support import HTTPCase, texts


class RecordingFlowTests(HTTPCase):
    def test_reading_comparison(self):
        proof = self.proof(self.import稿('manual'))
        first, second = proof['items']
        take = self.reading('batch', proof, second, 'different')
        progress = self.get('/progress', batch_id='batch')
        self.assertEqual(progress['read_item_ids'], [second['item_id']])
        self.assertEqual(progress['missing_item_ids'], [first['item_id']])
        self.assertEqual(progress['sequence_differences'], [{
            'item_id': second['item_id'], 'take_id': take['take_id'],
            'observed_sequence': 1, 'expected_sequence': 2, 'expected_item_at_observed_sequence': first['item_id'],
        }])
        self.assertEqual(progress['text_differences'], [{
            'item_id': second['item_id'], 'take_id': take['take_id'], 'expected': 'B', 'actual': 'different',
        }])
        self.assertEqual(progress['eligible_originals'], {})

    def test_fixed_batch(self):
        base = self.import稿('manual', ('A', 'B'), (1,))
        proof = self.proof(base)
        first, second = proof['items']
        self.reading('batch', proof, first, 'A')
        newer = self.proof(self.insert(base, base['breakpoints'][0], 'X'))
        self.assertEqual(texts(newer), ['A', 'X', 'B'])
        self.assertEqual(self.reading('batch', newer, newer['items'][0], 'A', status=409), {'error': 'batch_proof_conflict'})
        self.reading('batch', proof, second, 'B')
        progress = self.get('/progress', batch_id='batch')
        self.assertEqual(progress['proof_id'], proof['proof_id'])
        self.assertEqual(progress['items'], proof['items'])
        self.assertEqual(progress['missing_item_ids'], [])
        self.assertEqual(progress['sequence_differences'], [])
        self.assertEqual(progress['text_differences'], [])

    def test_reversed_reads(self):
        proof = self.proof(self.import稿('manual'))
        first, second = proof['items']
        self.reading('batch', proof, second, 'B')
        self.reading('batch', proof, first, 'A')
        progress = self.get('/progress', batch_id='batch')
        self.assertEqual(progress['read_item_ids'], [second['item_id'], first['item_id']])
        self.assertEqual(progress['missing_item_ids'], [])
        self.assertEqual(progress['text_differences'], [])
        self.assertEqual([entry['item_id'] for entry in progress['sequence_differences']], [second['item_id'], first['item_id']])

    def test_verbatim_text(self):
        proof = self.proof(self.import稿('manual', ('A', ''), ()))
        first, second = proof['items']
        take = self.reading('batch', proof, first, 'A ')
        before = self.get('/progress', batch_id='batch')
        self.assertEqual(before['text_differences'], [{
            'item_id': first['item_id'], 'take_id': take['take_id'], 'expected': 'A', 'actual': 'A ',
        }])
        self.assertEqual(before['sequence_differences'], [])
        self.assertEqual(self.reading('batch', proof, second, None, status=400), {'error': 'invalid_text'})
        self.assertEqual(self.get('/progress', batch_id='batch'), before)
        accepted = self.reading('batch', proof, second, '')
        self.assertEqual(accepted['take_no'], 2)
        progress = self.get('/progress', batch_id='batch')
        self.assertEqual(progress['eligible_originals'][second['item_id']]['text'], '')
        self.assertEqual(progress['text_differences'], before['text_differences'])

    def test_foreign_item(self):
        base = self.import稿('manual')
        proof = self.proof(base)
        other = self.proof(base)
        first = proof['items'][0]
        self.reading('batch', proof, first, 'A')
        before = self.get('/progress', batch_id='batch')
        self.assertEqual(self.reading('batch', proof, other['items'][0], 'A', status=422), {'error': 'foreign_item'})
        self.assertEqual(self.get('/progress', batch_id='batch'), before)

    def test_first_checkin_rejected(self):
        base = self.import稿('manual')
        proof = self.proof(base)
        other = self.proof(base)
        self.reading('fresh', proof, other['items'][0], 'A', status=422)
        self.assertEqual(self.get('/progress', 404, batch_id='fresh'), {'error': 'unknown_batch'})
        accepted = self.reading('fresh', other, other['items'][0], 'A')
        self.assertEqual(accepted['take_no'], 1)
        self.assertEqual(accepted['proof_id'], other['proof_id'])
