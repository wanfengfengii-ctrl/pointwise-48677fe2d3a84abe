"""End-to-end paired handoff demonstration over real HTTP.

Running this module prints the actual recording selection, withdrawal rulings and
receipt lookups for every scenario in PAIRED_HANDOFFS.md. ``run_verified`` runs
the same HTTP workflow with explicit assertions and returns a non-zero exit code
on any mismatch, which the repository's verify entry uses.
"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from tests.support import LocalService


def _seed(request, manuscript_id, pair_id):
    """seed_inputs uses fixed ids; rebuild its fixture under caller-chosen ids."""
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

    return {
        'pair': pair,
        'sources': [
            source('X', ['甲', '乙'], grant(full, 0, 2), grant(easy, 1, 2)),
            source('Y', ['甲', '乙'], grant(full, 0, 2)),
            source('Z', ['乙'], grant(easy, 0, 1)),
        ],
        'touching_source': source('S', ['甲', '乙', '乙'],
                                  grant(full, 0, 2), grant(easy, 2, 3)),
        'invalid_source': source('W', ['乙', '甲'],
                                 grant(easy, 0, 1), grant(full, 0, 2)),
    }


def _line(title):
    print(f'\n=== {title} ===')


def run_demo(verify=False):
    failures = []

    def check(label, condition, detail=''):
        if verify and not condition:
            failures.append(f'{label} {detail}'.strip())
        marker = 'OK ' if condition else 'FAIL'
        print(f'[{marker}] {label}{(" — " + detail) if detail else ""}')

    with TemporaryDirectory(prefix='paired-handoff-demo-') as directory:
        service = LocalService(Path(directory) / 'studio.sqlite3')
        service.start()
        try:
            request = service.request
            inputs = _seed(request, 'manuscript-one', 'pair-one')
            pair = inputs['pair']
            full_id = pair['editions'][0]['proof_id']
            easy_id = pair['editions'][1]['proof_id']
            pair_id = 'pair-one'
            x_body, y_body, z_body = inputs['sources']

            def post(path, body):
                return request('POST', path, body=body)

            def get(path, **query):
                return request('GET', path, query=query)

            _line('场景一：仅登记 X，两版区间相交，无法备妥；错录整笔退回 422')
            status, opened = post('/paired-handoffs', pair)
            print('开组状态:', json.dumps(opened, ensure_ascii=False))
            check('开组返回 201 且两版件号为空', status == 201
                  and opened['editions'][0]['handoff_id'] is None
                  and opened['editions'][1]['handoff_id'] is None)
            print('登记 X:', post('/paired-handoffs/source', x_body))
            status, prep = post('/paired-handoffs/prepare', {'pair_id': pair_id})
            print('仅 X 备妥:', status, prep)
            check('仅 X 备妥被联合资格驳回 (409)', status == 409
                  and prep['error'] == 'joint_eligibility_insufficient')
            status, invalid = post('/paired-handoffs/source', inputs['invalid_source'])
            print('错序原录登记:', status, invalid)
            check('错录整笔 422 且不入库', status == 422
                  and invalid['error'] == 'authorization_text_mismatch')
            status, prep2 = post('/paired-handoffs/prepare', {'pair_id': pair_id})
            check('退回后仍无法备妥', status == 409)

            _line('场景二：补登 Y 后备妥；先签完整本，再签易读本')
            print('登记 Y:', post('/paired-handoffs/source', y_body))
            status, ready = post('/paired-handoffs/prepare', {'pair_id': pair_id})
            print('备妥状态:', json.dumps(ready, ensure_ascii=False))
            check('X+Y 后备妥', status == 200 and ready['prepared'] is True)
            status, closed = post('/paired-handoffs/source', z_body)
            print('备妥后再登记 Z:', status, closed)
            check('备妥后停止收录 (409 pair_prepared)',
                  status == 409 and closed['error'] == 'pair_prepared')
            status, full_h = post('/paired-handoffs/issue',
                                  {'pair_id': pair_id, 'proof_id': full_id})
            print('完整本签件段:', json.dumps(full_h['segments'], ensure_ascii=False))
            check('完整本采用 Y 的 [0,2)（先签不占错录）',
                  full_h['segments'] == [
                      {'segment_no': 1, 'source_id': 'Y', 'start': 0, 'end': 2}])
            status, easy_h = post('/paired-handoffs/issue',
                                  {'pair_id': pair_id, 'proof_id': easy_id})
            print('易读本签件段:', json.dumps(easy_h['segments'], ensure_ascii=False))
            check('易读本采用 X 的 [1,2)',
                  easy_h['segments'] == [
                      {'segment_no': 1, 'source_id': 'X', 'start': 1, 'end': 2}])
            print('完整本逐项来源:', json.dumps(
                [{'item_id': item['item_id'], 'source_id': item['source_id'],
                  'source_position': item['source_position'], 'text': item['text']}
                 for item in full_h['items']], ensure_ascii=False))
            status, replay = post('/paired-handoffs/issue',
                                  {'pair_id': pair_id, 'proof_id': full_id})
            check('重复签交返回原件 (200)', status == 200 and replay == full_h)
            status, state = get('/paired-handoffs', pair_id=pair_id)
            print('组状态（两件号）:', json.dumps(state, ensure_ascii=False))
            check('组状态含两个成对件号',
                  state['editions'][0]['handoff_id'] == full_h['handoff_id']
                  and state['editions'][1]['handoff_id'] == easy_h['handoff_id'])
            status, receipt = get('/paired-handoffs/receipt',
                                  handoff_id=easy_h['handoff_id'])
            check('按件号领回易读本原件', status == 200 and receipt == easy_h)

            _line('场景三：另开一组，X/Y/Z 备妥后撤录裁决与重开核对')
            second = _seed(request, 'manuscript-two', 'pair-two')
            pair_id = 'pair-two'
            s_pair = second['pair']
            s_full = s_pair['editions'][0]['proof_id']
            s_easy = s_pair['editions'][1]['proof_id']
            post('/paired-handoffs', s_pair)
            for source in second['sources']:
                print('登记', source['source_id'], ':',
                      post('/paired-handoffs/source', source))
            status, ready2 = post('/paired-handoffs/prepare', {'pair_id': pair_id})
            check('三源备妥', status == 200 and ready2['prepared'])
            status, withdrawn = post('/paired-handoffs/withdraw',
                                     {'pair_id': pair_id, 'source_id': 'Z'})
            print('撤 Z:', status, withdrawn)
            check('未采用且撤后仍可交齐的 Z 可撤 (200)', status == 200
                  and withdrawn == {'pair_id': pair_id, 'source_id': 'Z',
                                    'withdrawn': True})
            status, full_h2 = post('/paired-handoffs/issue',
                                   {'pair_id': pair_id, 'proof_id': s_full})
            print('完整本采用:', json.dumps(full_h2['segments'], ensure_ascii=False))
            check('完整本仍采用 Y', full_h2['segments'][0]['source_id'] == 'Y')
            status, reject_y = post('/paired-handoffs/withdraw',
                                    {'pair_id': pair_id, 'source_id': 'Y'})
            print('撤 Y:', status, reject_y)
            check('撤已采用的 Y 被驳回 (409 source_adopted)',
                  status == 409 and reject_y['error'] == 'source_adopted')
            status, reject_x = post('/paired-handoffs/withdraw',
                                    {'pair_id': pair_id, 'source_id': 'X'})
            print('撤 X:', status, reject_x)
            check('撤 X 会令易读本缺件 (409 joint_eligibility_insufficient)',
                  status == 409 and reject_x['error'] == 'joint_eligibility_insufficient')
            status, easy_h2 = post('/paired-handoffs/issue',
                                   {'pair_id': pair_id, 'proof_id': s_easy})
            check('易读本仍可完整签交', status == 201
                  and easy_h2['segments'][0]['source_id'] == 'X')

            _line('重开同库：按组查件号、重复签交与按件号领取均得原件')
            service.restart()
            status, reopened = get('/paired-handoffs', pair_id=pair_id)
            check('重开后组状态一致', reopened['editions'][0]['handoff_id'] == full_h2['handoff_id']
                  and reopened['editions'][1]['handoff_id'] == easy_h2['handoff_id'])
            status, re_receipt = get('/paired-handoffs/receipt',
                                     handoff_id=full_h2['handoff_id'])
            check('重开后按件号领回完整本原件（逐项校样出处/原录号/读项位置）',
                  status == 200 and re_receipt == full_h2)
            status, re_issue = post('/paired-handoffs/issue',
                                    {'pair_id': pair_id, 'proof_id': s_easy})
            check('重开后重复签交返回易读本原件 (200)',
                  status == 200 and re_issue == easy_h2)

            _line('场景四：同一原录相接区间可分别采用')
            third = _seed(request, 'manuscript-three', 'pair-three')
            pair_id = 'pair-three'
            post('/paired-handoffs', third['pair'])
            print('登记 S:', post('/paired-handoffs/source', third['touching_source']))
            post('/paired-handoffs/prepare', {'pair_id': pair_id})
            t_full = third['pair']['editions'][0]['proof_id']
            t_easy = third['pair']['editions'][1]['proof_id']
            _, touch_full = post('/paired-handoffs/issue',
                                 {'pair_id': pair_id, 'proof_id': t_full})
            _, touch_easy = post('/paired-handoffs/issue',
                                 {'pair_id': pair_id, 'proof_id': t_easy})
            print('完整本:', json.dumps(touch_full['segments'], ensure_ascii=False),
                  '易读本:', json.dumps(touch_easy['segments'], ensure_ascii=False))
            check('完整本 S[0,2)、易读本 S[2,3)，相接不重用读项',
                  touch_full['segments'][0]['end'] == touch_easy['segments'][0]['start']
                  and touch_full['segments'][0]['source_id']
                  == touch_easy['segments'][0]['source_id'] == 'S')
        finally:
            service.stop()

    if verify:
        if failures:
            for failure in failures:
                print(f'VERIFY FAILURE: {failure}')
            return 1
        print('\nALL PAIRED HANDOFF VERIFICATIONS PASSED')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description='Paired handoff HTTP demonstration')
    parser.add_argument('--verify', action='store_true',
                        help='assert every scenario result and exit non-zero on failure')
    args = parser.parse_args(argv)
    return run_demo(verify=args.verify)


if __name__ == '__main__':
    raise SystemExit(main())
