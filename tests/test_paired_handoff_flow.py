from pathlib import Path
from tempfile import TemporaryDirectory

from tests.support import HTTPCase, LocalService


def seed_pair(request, manuscript_id='paired-lesson', pair_id='lesson-pair'):
    """Mirror the example fixture with caller-chosen ids for isolated tests."""
    def post(path, **body):
        status, result = request('POST', path, body=body)
        if status != 201:
            raise RuntimeError(f'{path} returned {status}: {result}')
        return result

    base = post('/manuscripts', manuscript_id=manuscript_id,
                segments=['甲', '乙'], breakpoint_positions=[])
    full = post('/proofs', version_id=base['version_id'])
    revision = post('/edits', manuscript_id=manuscript_id,
                    parent_version_id=base['version_id'], op='delete',
                    segment_ids=[base['segments'][0]['segment_id']])
    easy = post('/proofs', version_id=revision['version_id'])

    pair = {'pair_id': pair_id, 'editions': [
        {'proof_id': proof['proof_id'],
         'segments': [[item['item_id'] for item in proof['items']]]}
        for proof in (full, easy)]}

    def grant(proof, start, end):
        return {'proof_id': proof['proof_id'], 'segment_no': 1, 'start': start, 'end': end}

    def source(source_id, texts, *authorizations):
        return {'pair_id': pair_id, 'source_id': source_id, 'texts': texts,
                'authorizations': list(authorizations)}

    sources = [
        source('X', ['甲', '乙'], grant(full, 0, 2), grant(easy, 1, 2)),
        source('Y', ['甲', '乙'], grant(full, 0, 2)),
        source('Z', ['乙'], grant(easy, 0, 1)),
    ]
    return {
        'pair': pair,
        'sources': sources,
        'touching_source': source('S', ['甲', '乙', '乙'], grant(full, 0, 2), grant(easy, 2, 3)),
        'invalid_source': source('W', ['乙', '甲'], grant(easy, 0, 1), grant(full, 0, 2)),
    }


class PairedHandoffTests(HTTPCase):
    def _seeded(self, manuscript_id='paired-lesson', pair_id='lesson-pair'):
        inputs = seed_pair(self.service.request, manuscript_id, pair_id)
        pair = inputs['pair']
        full_id = pair['editions'][0]['proof_id']
        easy_id = pair['editions'][1]['proof_id']
        return inputs, pair, full_id, easy_id

    def _open(self, pair):
        actual, response = self.service.request('POST', '/paired-handoffs', body=pair)
        self.assertEqual(actual, 201, response)
        return response

    def _write(self, path, body, status):
        actual, response = self.service.request('POST', path, body=body)
        self.assertEqual(actual, status, response)
        return response

    def _source(self, body):
        actual, response = self.service.request('POST', '/paired-handoffs/source', body=body)
        self.assertEqual(actual, 201, response)
        return response

    def _prepare(self, pair_id, status=200):
        actual, response = self.service.request(
            'POST', '/paired-handoffs/prepare', body={'pair_id': pair_id})
        self.assertEqual(actual, status, response)
        return response

    def _issue(self, pair_id, proof_id, status=None):
        expected = status if status is not None else None
        actual, response = self.service.request(
            'POST', '/paired-handoffs/issue', body={'pair_id': pair_id, 'proof_id': proof_id})
        if expected is not None:
            self.assertEqual(actual, expected, response)
        return actual, response

    def _withdraw(self, pair_id, source_id, status=200):
        actual, response = self.service.request(
            'POST', '/paired-handoffs/withdraw',
            body={'pair_id': pair_id, 'source_id': source_id})
        self.assertEqual(actual, status, response)
        return response

    def test_only_x_cannot_prepare_and_invalid_batch_is_atomic(self):
        inputs, pair, full_id, easy_id = self._seeded()
        opened = self._open(pair)
        self.assertFalse(opened['prepared'])
        self.assertEqual([edition['handoff_id'] for edition in opened['editions']], [None, None])
        self._source(inputs['sources'][0])
        self.assertEqual(self._prepare('lesson-pair', status=409),
                         {'error': 'joint_eligibility_insufficient'})
        # The whole invalid registration is rejected, so X alone still cannot prepare.
        self.assertEqual(self._write('/paired-handoffs/source', inputs['invalid_source'], 422),
                         {'error': 'authorization_text_mismatch'})
        self._prepare('lesson-pair', status=409)
        state = self.get('/paired-handoffs', pair_id='lesson-pair')
        self.assertEqual([edition['handoff_id'] for edition in state['editions']], [None, None])

    def _issue_order_chooses_y_full_and_x_easy(self, inputs, first, second):
        pair_id = inputs['pair']['pair_id']
        pair = inputs['pair']
        full_id = pair['editions'][0]['proof_id']
        easy_id = pair['editions'][1]['proof_id']
        self._open(pair)
        for source in inputs['sources'][:2]:
            self._source(source)
        ready = self._prepare(pair_id)
        self.assertTrue(ready['prepared'])
        # New recordings are no longer accepted once prepared.
        self.assertEqual(self._write('/paired-handoffs/source', inputs['sources'][2], 409),
                         {'error': 'pair_prepared'})
        status, first_h = self._issue(pair_id, first)
        self.assertEqual(status, 201)
        status, second_h = self._issue(pair_id, second)
        self.assertEqual(status, 201)
        full_h = first_h if first == full_id else second_h
        easy_h = first_h if first == easy_id else second_h
        self.assertEqual(full_h['segments'],
                         [{'segment_no': 1, 'source_id': 'Y', 'start': 0, 'end': 2}])
        self.assertEqual(easy_h['segments'],
                         [{'segment_no': 1, 'source_id': 'X', 'start': 1, 'end': 2}])
        self.assertEqual([item['text'] for item in full_h['items']], ['甲', '乙'])
        self.assertEqual([item['source_position'] for item in full_h['items']], [0, 1])
        self.assertEqual(easy_h['items'][0]['source_position'], 1)
        self.assertTrue(full_h['receipt'] and easy_h['receipt'])
        # Re-issue returns the original receipt with 200.
        status, replay = self._issue(pair_id, first)
        self.assertEqual(status, 200)
        self.assertEqual(replay, first_h)

    def test_issue_full_first_chooses_y_full_and_x_easy(self):
        pair_id = 'order-full-first'
        inputs = seed_pair(self.service.request, manuscript_id=f'm-{pair_id}', pair_id=pair_id)
        ids = (inputs['pair']['editions'][0]['proof_id'],
               inputs['pair']['editions'][1]['proof_id'])
        self._issue_order_chooses_y_full_and_x_easy(inputs, ids[0], ids[1])

    def test_issue_easy_first_chooses_y_full_and_x_easy(self):
        pair_id = 'order-easy-first'
        inputs = seed_pair(self.service.request, manuscript_id=f'm-{pair_id}', pair_id=pair_id)
        ids = (inputs['pair']['editions'][0]['proof_id'],
               inputs['pair']['editions'][1]['proof_id'])
        self._issue_order_chooses_y_full_and_x_easy(inputs, ids[1], ids[0])

    def test_withdraw_rulings_and_restart_receipts(self):
        inputs, pair, full_id, easy_id = self._seeded()
        self._open(pair)
        for source in inputs['sources']:
            self._source(source)
        self._prepare('lesson-pair')
        self.assertEqual(self._withdraw('lesson-pair', 'Z'),
                         {'pair_id': 'lesson-pair', 'source_id': 'Z', 'withdrawn': True})
        self.assertEqual(self._withdraw('lesson-pair', 'Z', status=404),
                         {'error': 'unknown_source'})
        _, full_h = self._issue('lesson-pair', full_id)
        self.assertEqual(full_h['segments'][0]['source_id'], 'Y')
        self.assertEqual(self._withdraw('lesson-pair', 'Y', status=409),
                         {'error': 'source_adopted'})
        self.assertEqual(self._withdraw('lesson-pair', 'X', status=409),
                         {'error': 'joint_eligibility_insufficient'})
        status, easy_h = self._issue('lesson-pair', easy_id)
        self.assertEqual(status, 201)
        self.assertEqual(easy_h['segments'][0]['source_id'], 'X')

        state = self.get('/paired-handoffs', pair_id='lesson-pair')
        self.assertEqual([edition['handoff_id'] for edition in state['editions']],
                         [full_h['handoff_id'], easy_h['handoff_id']])
        self.service.restart()
        self.assertEqual(self.get('/paired-handoffs', pair_id='lesson-pair'), state)
        self.assertEqual(self.get('/paired-handoffs/receipt',
                                  handoff_id=full_h['handoff_id']), full_h)
        self.assertEqual(self.get('/paired-handoffs/receipt',
                                  handoff_id=easy_h['handoff_id']), easy_h)
        # Repeated issue after restart still returns the original handoff.
        status, replay = self._issue('lesson-pair', easy_id)
        self.assertEqual(status, 200)
        self.assertEqual(replay, easy_h)

    def test_touching_intervals_share_one_source(self):
        inputs, pair, full_id, easy_id = self._seeded()
        self._open(pair)
        self._source(inputs['touching_source'])
        self.assertTrue(self._prepare('lesson-pair')['prepared'])
        _, full_h = self._issue('lesson-pair', full_id)
        _, easy_h = self._issue('lesson-pair', easy_id)
        self.assertEqual(full_h['segments'],
                         [{'segment_no': 1, 'source_id': 'S', 'start': 0, 'end': 2}])
        self.assertEqual(easy_h['segments'],
                         [{'segment_no': 1, 'source_id': 'S', 'start': 2, 'end': 3}])

    def test_split_segments_use_distinct_recordings(self):
        inputs, pair, full_id, easy_id = self._seeded()
        split_pair = {
            'pair_id': 'split-pair',
            'editions': [
                {'proof_id': full_id, 'segments': [['proof:1:1'], ['proof:1:2']]},
                {'proof_id': easy_id, 'segments': [['proof:2:1']]},
            ],
        }
        self._open(split_pair)
        self._source({
            'pair_id': 'split-pair', 'source_id': 'X', 'texts': ['甲', '乙'],
            'authorizations': [
                {'proof_id': full_id, 'segment_no': 1, 'start': 0, 'end': 1},
                {'proof_id': full_id, 'segment_no': 2, 'start': 1, 'end': 2},
                {'proof_id': easy_id, 'segment_no': 1, 'start': 1, 'end': 2},
            ],
        })
        self._source({
            'pair_id': 'split-pair', 'source_id': 'Y', 'texts': ['甲', '乙'],
            'authorizations': [
                {'proof_id': full_id, 'segment_no': 2, 'start': 1, 'end': 2},
            ],
        })
        self.assertTrue(self._prepare('split-pair')['prepared'])
        _, full_h = self._issue('split-pair', full_id)
        _, easy_h = self._issue('split-pair', easy_id)
        self.assertEqual(
            {(segment['segment_no']): (segment['source_id'], segment['start'], segment['end'])
             for segment in full_h['segments']},
            {1: ('X', 0, 1), 2: ('Y', 1, 2)},
        )
        self.assertEqual(easy_h['segments'],
                         [{'segment_no': 1, 'source_id': 'X', 'start': 1, 'end': 2}])

    def test_open_group_validation(self):
        inputs, pair, full_id, easy_id = self._seeded()
        # Malformed shapes are 400.
        for bad_body in (
            {},
            {'pair_id': 'p'},
            {'pair_id': 'p', 'editions': [pair['editions'][0]]},
            {'pair_id': '', 'editions': pair['editions']},
            {'pair_id': 9, 'editions': pair['editions']},
        ):
            self._write('/paired-handoffs', bad_body, 400)
        self._open(pair)
        self.assertEqual(self._write('/paired-handoffs', pair, 409),
                         {'error': 'duplicate_pair'})
        # Coverage mistakes and duplicated proofs are 422.
        wrong_order = {'pair_id': 'wrong', 'editions': [
            {'proof_id': full_id, 'segments': [['proof:1:2', 'proof:1:1']]},
            pair['editions'][1]]}
        self.assertEqual(self._write('/paired-handoffs', wrong_order, 422),
                         {'error': 'invalid_segment_coverage'})
        duplicate_proof = {'pair_id': 'dup', 'editions': [
            pair['editions'][0],
            {'proof_id': full_id, 'segments': pair['editions'][0]['segments']}]}
        self.assertEqual(self._write('/paired-handoffs', duplicate_proof, 422),
                         {'error': 'duplicate_proof'})
        # A segment that borrows another proof's item id fails coverage.
        foreign_item = {'pair_id': 'foreign-item', 'editions': [
            pair['editions'][0],
            {'proof_id': easy_id, 'segments': [['proof:1:2']]}]}
        self.assertEqual(self._write('/paired-handoffs', foreign_item, 422),
                         {'error': 'invalid_segment_coverage'})
        # Proofs from different manuscripts cannot be paired.
        other_base = self.post('/manuscripts', manuscript_id='other-manuscript',
                               segments=['Q'], breakpoint_positions=[])
        other_proof = self.proof(other_base)
        cross_manuscript = {'pair_id': 'cross', 'editions': [
            pair['editions'][0],
            {'proof_id': other_proof['proof_id'],
             'segments': [[item['item_id'] for item in other_proof['items']]]}]}
        self.assertEqual(self._write('/paired-handoffs', cross_manuscript, 422),
                         {'error': 'foreign_manuscript'})
        # Unknown resources are 404.
        self.assertEqual(self.get('/paired-handoffs', 404, pair_id='missing'),
                         {'error': 'unknown_pair'})
        self.assertEqual(self.get('/paired-handoffs/receipt', 404, handoff_id=999),
                         {'error': 'unknown_handoff'})

    def test_authorization_validation_and_issue_before_prepare(self):
        inputs, pair, full_id, easy_id = self._seeded()
        self._open(pair)
        x_body = inputs['sources'][0]
        # Request shape/type problems are 400 and leave no state behind.
        self.assertEqual(self._write('/paired-handoffs/source',
                                     dict(x_body, texts=[]), 400)['error'], 'invalid_texts')
        self.assertEqual(self._write('/paired-handoffs/source',
                                     dict(x_body, authorizations=[]), 400)['error'],
                         'invalid_authorizations')
        # Failed batches never register their source id, so the same id is still free.
        self.assertEqual(self._write('/paired-handoffs/source',
                                     dict(x_body, source_id='R', authorizations=[
                                         {'proof_id': full_id, 'segment_no': 1,
                                          'start': 1, 'end': 3}]), 422)['error'],
                         'authorization_out_of_range')
        self.assertEqual(self._write('/paired-handoffs/source',
                                     dict(x_body, source_id='R2', authorizations=[
                                         {'proof_id': full_id, 'segment_no': 9,
                                          'start': 0, 'end': 2}]), 422)['error'],
                         'foreign_segment')
        self._source(x_body)
        self.assertEqual(self._write('/paired-handoffs/source', x_body, 409),
                         {'error': 'duplicate_source'})
        # Issuing before the pair is prepared is rejected.
        self.assertEqual(
            self._issue('lesson-pair', full_id, status=409)[1],
            {'error': 'pair_not_prepared'})

    def test_withdraw_ruling_before_prepare_protects_coverage(self):
        inputs, pair, full_id, easy_id = self._seeded()
        self._open(pair)
        self._source(inputs['sources'][0])
        self._source(inputs['sources'][1])
        # Removing Y leaves only X, whose full and easy intervals overlap, so the
        # unsigned segments could no longer all be delivered: withdrawal is refused.
        self._withdraw('lesson-pair', 'Y', status=409)
        # X alone never satisfies both editions either, so removing X is refused too.
        self._withdraw('lesson-pair', 'X', status=409)
        # Both recordings remain available and the pair can still be prepared.
        self.assertTrue(self._prepare('lesson-pair')['prepared'])

    def test_empty_proof_pair_issues_empty_handoff(self):
        base = self.post('/manuscripts', manuscript_id='empty-lesson',
                         segments=['补'], breakpoint_positions=[])
        deleted = self.post(
            '/edits', manuscript_id='empty-lesson', parent_version_id=base['version_id'],
            op='delete', segment_ids=[base['segments'][0]['segment_id']])
        empty_proof = self.proof(deleted)
        full_proof = self.proof(base)
        self.assertEqual(empty_proof['items'], [])
        body = {'pair_id': 'empty-pair', 'editions': [
            {'proof_id': empty_proof['proof_id'], 'segments': []},
            {'proof_id': full_proof['proof_id'],
             'segments': [[item['item_id'] for item in full_proof['items']]]}]}
        self._open(body)
        self._prepare('empty-pair', status=409)
        self._source({
            'pair_id': 'empty-pair', 'source_id': 'S', 'texts': ['补'],
            'authorizations': [{'proof_id': full_proof['proof_id'],
                                'segment_no': 1, 'start': 0, 'end': 1}],
        })
        self._prepare('empty-pair')
        status, empty_h = self._issue('empty-pair', empty_proof['proof_id'])
        self.assertEqual(status, 201)
        self.assertEqual(empty_h['segments'], [])
        self.assertEqual(empty_h['items'], [])
        self.assertTrue(empty_h['receipt'])

    def test_same_text_different_recordings_are_separate_sources(self):
        inputs, pair, full_id, easy_id = self._seeded()
        self._open(pair)
        # Two distinct recordings carry identical texts; each may serve an edition.
        self._source(inputs['sources'][0])
        duplicate_text = dict(inputs['sources'][1], source_id='Y2')
        self._source(duplicate_text)
        # A source id stays unique even when texts match (checked while still open).
        self.assertEqual(self._write('/paired-handoffs/source', duplicate_text, 409),
                         {'error': 'duplicate_source'})
        self.assertTrue(self._prepare('lesson-pair')['prepared'])
        _, full_h = self._issue('lesson-pair', full_id)
        _, easy_h = self._issue('lesson-pair', easy_id)
        # The full edition can take either full-edition source; the easy edition keeps X.
        self.assertIn(full_h['segments'][0]['source_id'], {'Y', 'Y2'})
        self.assertEqual(easy_h['segments'][0]['source_id'], 'X')

    def test_overlapping_candidate_intervals_force_disjoint_adoption(self):
        # A single source authorizes both editions to overlapping ranges; without a
        # second full-edition source the pair cannot be prepared.
        inputs, pair, full_id, easy_id = self._seeded()
        self._open(pair)
        self._source(inputs['sources'][0])
        # Add an easy-only alternative so the easy edition can move off X, but the
        # full edition still has only X's [0,2) while easy could use Z's [0,1).
        self._source(inputs['sources'][2])
        # X full [0,2), X easy [1,2) overlap; Z easy [0,1). Solver must pick X full +
        # Z easy (disjoint) rather than reusing X's overlapping reading item.
        self.assertTrue(self._prepare('lesson-pair')['prepared'])
        _, full_h = self._issue('lesson-pair', full_id)
        _, easy_h = self._issue('lesson-pair', easy_id)
        self.assertEqual(full_h['segments'][0],
                         {'segment_no': 1, 'source_id': 'X', 'start': 0, 'end': 2})
        self.assertEqual(easy_h['segments'][0],
                         {'segment_no': 1, 'source_id': 'Z', 'start': 0, 'end': 1})
        # No reading item position is shared between the two handoffs.
        full_positions = {(item['source_id'], item['source_position'])
                          for item in full_h['items']}
        easy_positions = {(item['source_id'], item['source_position'])
                          for item in easy_h['items']}
        self.assertTrue(full_positions.isdisjoint(easy_positions))


class FreshServicePairedTests(HTTPCase):
    def test_each_scenario_uses_isolated_database_helper(self):
        # Sanity check that a brand-new service starts with an empty paired registry.
        with TemporaryDirectory(prefix='paired-isolated-') as directory:
            service = LocalService(Path(directory) / 'studio.sqlite3')
            service.start()
            try:
                status, response = service.request('GET', '/paired-handoffs',
                                                   query={'pair_id': 'anything'})
                self.assertEqual((status, response), (404, {'error': 'unknown_pair'}))
            finally:
                service.stop()
