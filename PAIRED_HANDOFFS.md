# 完整本与易读本成对交件

编辑先按原办法签出同一讲稿的两份校样。录音员提交一组连续实读及各次实读获准使用的范围。带班人确认两版同时可交，再按需要先签其中一版。这里用有序文本数组代表一次原录，数组下标就是读项位置。

## 开组、录音与签交

请求沿用 README.md 的 JSON HTTP 约定。`pair_id` 和 `source_id` 为非空字符串。校样编号沿用 `/proofs` 的正整数编号。

| 请求 | JSON 字段或查询参数 | 成功结果 |
|---|---|---|
| `POST /paired-handoffs` | `pair_id`、`editions` | 201，组状态 |
| `POST /paired-handoffs/source` | `pair_id`、`source_id`、`texts`、`authorizations` | 201，`pair_id` 和 `source_id` |
| `POST /paired-handoffs/prepare` | `pair_id` | 200，组状态 |
| `POST /paired-handoffs/withdraw` | `pair_id`、`source_id` | 200，`pair_id`、`source_id` 和 `withdrawn: true` |
| `POST /paired-handoffs/issue` | `pair_id`、`proof_id` | 首签 201，重复签交 200，均返回该版原交件 |
| `GET /paired-handoffs?pair_id=…` | `pair_id` | 200，组状态 |
| `GET /paired-handoffs/receipt?handoff_id=…` | `handoff_id` | 200，该号原交件 |

`editions` 按请求顺序包含两个对象，每个对象有 `proof_id` 和 `segments`。两个号须指向同稿的不同已签校样。`segments` 是校样项号的数组列表，每段非空。依次拼接各段应得到该校样的完整原项序。空校样对应空分段数组。段号从 1 起，按同版的分段顺序编号。

`texts` 是按一次实际连续实读排列的非空字符串数组，其中的单个文本可为空字符串。`authorizations` 是非空数组，每项含 `proof_id`、`segment_no`、`start`、`end`。它授权把这条原录从 `start` 起、到 `end` 前的读项用在一个完整版段。有效范围满足 `0 <= start < end <= len(texts)`。长度、顺序和每项文字都须与该版段的冻结校样完全一致，包括空文本及首尾空格。整笔授权须全部有效才登记。同组 `source_id` 唯一，原录文本和授权随首次登记固定。候选授权可以相交，实际采用的同一原录区间必须互不相交。相接可以分别采用，同文的不同原录也可分别采用。每段只采用一项完整授权。

开组后可以登记原录。只在两版所有段有一组可同时采用的区间时备妥，备妥后停止新增原录。重复备妥可查回当前组状态。备妥后任一版可先签，签件固定该版实际采用的每段和每项来源，整组所有未签段仍须能同时交齐。任何满足此条件的选法均可采用。撤录整条办理，只在原录未曾用于本组签件且移除其全部授权后仍能交齐所有未签段时成功。签件占用一直计入后续裁决，即使该版已经领走成品。退回保持原录资格、备妥状态及签件原样。

## 按号查回

组状态含 `pair_id`、布尔值 `prepared` 和 `editions`。状态里的 `editions` 按开组顺序给出每版的 `proof_id` 及 `handoff_id`，未签版的件号为 `null`。成对件号是正整数，在成对取件入口中唯一。

原交件含 `pair_id`、`proof_id`、`handoff_id`、固定的非空字符串 `receipt`、`segments` 和 `items`。签件的 `segments` 按段序列出 `segment_no`、`source_id`、`start`、`end`。`items` 按校样项序平铺，每项给出 `item_id`、`sequence`、`text`、原 `origin` 对象作为 `proof_origin`，以及 `source_id` 和从零起算的 `source_position`。重签与查询均返回初次签件，包括服务重开之后。普通实读批、确认补读和历史交件沿用原请求与原凭据。

请求结构或字段类型错误返回 400。未知组、校样、可撤原录或成对件号返回 404。已撤原录视为无可撤原录。重复组号或原录号、状态不允许以及联合资格不足返回 409。错稿、重复校样、分段未正确覆盖、错版段、区间越界或文字不符返回 422。错误响应沿用 `error` 字段。

## 试录演练

用 `python3 -B -m examples.paired_handoff_inputs` 在独立临时库通过原服务签出样例校样，并打印开组与原录登记请求体。输出中的 `pair` 用于开组，`sources` 依次是 X、Y、Z 的登记请求体。在同一个演练服务中可调用示例模块的 `seed_inputs(service.request)` 生成当前库里的真实校样号和项号。备妥、撤录和签交请求体按上表从这些参数取值。各独立情形另开一组。

- 只登记 X 时，完整本的 `[0,2)` 和易读本的 `[1,2)` 相交，备妥返回 409，两版件号仍为空。夹具的 `invalid_source` 含给易读本的一项正确授权和给完整本的一项错序授权，整笔返回 422，仅 X 时应仍无法备妥。
- 登记 X 和 Y 后备妥。两种签交顺序中，完整本均采用 Y 的 `[0,2)`，易读本均采用 X 的 `[1,2)`。
- 登记 X、Y、Z 并备妥，先撤 Z，再签完整本。尝试撤 Y 因已采用而退回，撤 X 因易读本将缺件而退回。易读本之后仍能签出。重开同库，按组可查两个件号，重复签交和按件号领取都得到各自原件。
- 只登记 `touching_source` 时，完整本用 S 的 `[0,2)`，易读本用 S 的 `[2,3)`，两版都可交。如果把完整本拆成两个单项段，可另试把 X 的第一项授权给完整本首段，X 和 Y 的第二项都授权给完整本第二段，X 的第二项还授权给易读本。此时完整本两段分别用 X 和 Y，易读本仍使用 X 的第二项。

沿用 `.pointwise-runtime.json` 的命令驱动演练。清单的 `verify` 与 `demo` 使用 argv，`setup` 为准备命令的 argv 列表。让核验继续执行 `check_project.py` 的原回归并检查成对交件，让演示通过 HTTP 展示实际选录、撤录结果及查件。核验失败应返回非零退出码。
