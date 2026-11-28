from tests.support import HTTPCase, texts


class HandoffFlowTests(HTTPCase):
    def test_retake_wrong_item(self):
        proof = self.proof(self.import稿('manual', ('same', 'same'), ()))
        first, second = proof['items']
        other_item_take = self.reading('batch', proof, first, 'same')
        self.assertEqual(self.confirm('batch', second, other_item_take, status=422), {'error': 'foreign_retake'})
        pending = self.post('/handoffs', 409, batch_id='batch')
        self.assertEqual(pending['pending_item_ids'], [second['item_id']])
        self.assertNotIn('receipt', pending)

    def test_retake_text(self):
        proof = self.proof(self.import稿('manual', ('A',), ()))
        item = proof['items'][0]
        self.reading('batch', proof, item, 'wrong')
        candidate = self.reading('batch', proof, item, 'A ')
        self.assertEqual(self.confirm('batch', item, candidate, status=422), {'error': 'retake_text_mismatch'})
        self.assertEqual(self.post('/handoffs', 409, batch_id='batch')['pending_item_ids'], [item['item_id']])

    def test_retake_wrong_batch(self):
        proof = self.proof(self.import稿('manual', ('A',), ()))
        item = proof['items'][0]
        self.reading('one', proof, item, 'wrong')
        candidate = self.reading('two', proof, item, 'A')
        self.assertEqual(self.confirm('one', item, candidate, status=422), {'error': 'foreign_retake'})
        self.assertEqual(self.post('/handoffs', 409, batch_id='one')['pending_item_ids'], [item['item_id']])

    def test_incomplete_issue(self):
        proof = self.proof(self.import稿('manual'))
        first, second = proof['items']
        self.reading('batch', proof, first, 'A')
        self.assertEqual(self.post('/handoffs', 409, batch_id='batch'), {
            'status': 'pending', 'batch_id': 'batch', 'proof_id': proof['proof_id'],
            'pending_item_ids': [second['item_id']],
        })
        self.assertEqual(self.get('/handoffs', 404, handoff_id=1), {'error': 'unknown_handoff'})

    def test_distinct_coverage(self):
        proof = self.proof(self.import稿('manual'))
        first, second = proof['items']
        first_take = self.reading('batch', proof, first, 'A')
        self.reading('batch', proof, first, 'A')
        pending = self.post('/handoffs', 409, batch_id='batch')
        self.assertEqual(pending['pending_item_ids'], [second['item_id']])
        self.assertNotIn('handoff_id', pending)
        self.assertNotIn('receipt', pending)
        final_take = self.reading('batch', proof, second, 'B')
        handoff = self.post('/handoffs', batch_id='batch')
        self.assertEqual([item['item_id'] for item in handoff['items']], [first['item_id'], second['item_id']])
        self.assertEqual([item['adopted_from']['take_id'] for item in handoff['items']], [first_take['take_id'], final_take['take_id']])

    def test_complete_after_retake(self):
        proof = self.proof(self.import稿('manual'))
        first, second = proof['items']
        original = self.reading('batch', proof, first, 'A')
        self.reading('batch', proof, second, 'wrong')
        candidate = self.reading('batch', proof, second, 'B')
        review = self.confirm('batch', second, candidate)
        self.assertEqual(review['take']['take_id'], candidate['take_id'])
        handoff = self.post('/handoffs', batch_id='batch')
        self.assertEqual(texts(handoff), ['A', 'B'])
        self.assertEqual([item['sequence'] for item in handoff['items']], [1, 2])
        self.assertEqual([item['adopted_from']['kind'] for item in handoff['items']], ['original', 'retake'])
        self.assertEqual([item['adopted_from']['take_id'] for item in handoff['items']], [original['take_id'], candidate['take_id']])
        self.service.restart()
        self.assertEqual(self.get('/handoffs', handoff_id=handoff['handoff_id']), handoff)

    def test_confirmed_take(self):
        proof = self.proof(self.import稿('manual', ('A',), ()))
        item = proof['items'][0]
        self.reading('batch', proof, item, 'wrong')
        chosen = self.reading('batch', proof, item, 'A')
        later = self.reading('batch', proof, item, 'A')
        self.assertNotEqual(chosen['take_id'], later['take_id'])
        review = self.confirm('batch', item, chosen)
        self.assertEqual(review['take']['take_no'], 2)
        self.assertEqual(self.confirm('batch', item, later, status=409), {'error': 'retake_already_confirmed'})
        handoff = self.post('/handoffs', batch_id='batch')
        self.assertEqual(handoff['items'][0]['adopted_from']['take_id'], chosen['take_id'])
        self.assertEqual(handoff['items'][0]['adopted_from']['take_no'], 2)
        self.service.restart()
        self.assertEqual(self.get('/handoffs', handoff_id=handoff['handoff_id']), handoff)
        reissued = self.post('/handoffs', batch_id='batch')
        self.assertEqual(reissued['items'], handoff['items'])
        self.assertNotEqual(reissued['receipt'], handoff['receipt'])
