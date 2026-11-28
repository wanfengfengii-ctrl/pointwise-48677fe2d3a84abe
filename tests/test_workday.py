import json
from pathlib import Path
import unittest

from tests.support import HTTPCase, texts


class WorkdayTests(HTTPCase):
    def test_workday_restart_same_db(self):
        fixture_path = Path(__file__).resolve().parent.parent / 'examples' / 'workday.json'
        script = json.loads(fixture_path.read_text(encoding='utf-8'))
        manuscript = script['manuscript_id']
        original = self.import稿(manuscript, script['segments'], script['breakpoint_positions'])
        shortened = self.delete(original, original['segments'][1])
        left, end = shortened['breakpoints']
        for anchor, cue in zip((left, end), script['cues']):
            self.cue(manuscript, anchor, cue['occurrence'], cue['text'])
        early = self.proof(shortened)
        self.assertEqual(texts(early), ['请戴好耳机', '停一拍', '按下播放键', '停一拍'])
        revised = self.insert(shortened, left, script['insertion'])
        fixed = self.proof(revised)
        expected_texts = ['请戴好耳机', '停一拍', '调低音量', '按下播放键', '停一拍']
        self.assertEqual(texts(fixed), expected_texts)
        self.assertEqual([item['origin']['occurrence'] for item in fixed['items'] if item['kind'] == 'cue'], [10, 20])
        self.assertEqual(self.get('/proofs', proof_id=fixed['proof_id']), fixed)

        batch_id = script['batch_id']
        reading_texts = ['请戴好耳机', '停一拍', script['misread'], '按下播放键', '停一拍']
        takes = [self.reading(batch_id, fixed, item, text) for item, text in zip(fixed['items'], reading_texts)]
        self.assertEqual([take['take_no'] for take in takes], [1, 2, 3, 4, 5])
        insertion = fixed['items'][2]
        progress = self.get('/progress', batch_id=batch_id)
        expected_difference = [{
            'item_id': insertion['item_id'], 'take_id': takes[2]['take_id'],
            'expected': '调低音量', 'actual': '调高音量',
        }]
        self.assertEqual(progress['text_differences'], expected_difference)
        self.assertEqual(progress['sequence_differences'], [])
        self.assertEqual(progress['missing_item_ids'], [])
        blocked = self.post('/handoffs', 409, batch_id=batch_id)
        self.assertEqual(blocked['pending_item_ids'], [insertion['item_id']])
        self.assertNotIn('receipt', blocked)
        retake = self.reading(batch_id, fixed, insertion, script['insertion'])
        self.assertEqual(retake['take_no'], 6)
        review = self.confirm(batch_id, insertion, retake)
        self.assertEqual(review['take']['take_id'], retake['take_id'])
        delivered = self.post('/handoffs', batch_id=batch_id)
        expected_sources = [takes[0]['take_id'], takes[1]['take_id'], retake['take_id'], takes[3]['take_id'], takes[4]['take_id']]
        self.assertEqual(texts(delivered), expected_texts)
        self.assertEqual([item['item_id'] for item in delivered['items']], [item['item_id'] for item in fixed['items']])
        self.assertEqual([item['adopted_from']['take_id'] for item in delivered['items']], expected_sources)
        self.assertEqual([item['adopted_from']['kind'] for item in delivered['items']], ['original', 'original', 'retake', 'original', 'original'])
        self.assertEqual([item['proof_origin'] for item in delivered['items']], [item['origin'] for item in fixed['items']])
        self.assertTrue(delivered['receipt'])

        self.service.restart()
        reopened = self.get('/handoffs', handoff_id=delivered['handoff_id'])
        self.assertEqual(reopened, delivered)
        self.assertEqual(self.get('/proofs', proof_id=early['proof_id']), early)
        self.assertEqual(self.get('/manuscripts', manuscript_id=manuscript)['current_version_id'], revised['version_id'])
        replay = self.post('/manuscripts', 409, manuscript_id=manuscript, segments=script['segments'], breakpoint_positions=script['breakpoint_positions'])
        self.assertEqual(replay, {'error': 'duplicate_manuscript'})
        self.assertEqual(self.get('/versions', version_id=revised['version_id']), revised)
        self.assertEqual(self.get('/progress', batch_id=batch_id), progress)

        record = {
            'case_id': 'V8.restart_same_db',
            'input': script,
            'expected': {'proof': expected_texts, 'text_differences': expected_difference},
            'actual': {'proof': texts(fixed), 'text_differences': progress['text_differences']},
            'downstream_expected': {'text': expected_texts, 'take_ids': expected_sources, 'receipt': delivered['receipt']},
            'downstream_actual': {
                'text': texts(reopened),
                'take_ids': [item['adopted_from']['take_id'] for item in reopened['items']],
                'receipt': reopened['receipt'],
            },
            'code_paths': [
                'revision/edits.py', 'proof/reading_order.py', 'recording/comparison.py',
                'handoff/retake_review.py', 'handoff/eligibility.py', 'handoff/history.py',
            ],
            'oracle': '手算正文和提示次序及唯一文字差异。采用号码取自独立实读回执，按校样项目手工排列，与重开后按号读取的首执和逐项采用比较。',
        }
        print('POINTWISE_SCENARIO ' + json.dumps(record, ensure_ascii=False, sort_keys=True), flush=True)


if __name__ == '__main__':
    unittest.main()
