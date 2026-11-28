# 社区音频教材校样与实读交件服务

社区活动室的设备说明先录成讲稿，主编沿当前稿版删节和补写，讲解员按已发断点提交提示。校样员签出固定的逐项朗读清单。录音员按清单登记实读，带班人确认补读并签交件。交件逐项保留采用的实读凭据。

## 运行

使用 Python 3.11 标准库。以下命令在项目根目录执行。

```sh
python3 -B -m source.service --db studio.sqlite3 --port 8765
python3 -B check_project.py
python3 -B -m tests.test_workday
```

服务只监听 `127.0.0.1`。用同一数据库路径重启即可继续办理。`check_project.py` 是控制台物化时提供的完整回归入口。工作剧本从 `examples/workday.json` 取料，在独立临时库中通过真实 HTTP 完成录稿、修稿、签校样、实读、补读和重启领取。

## JSON HTTP

POST 使用 `Content-Type: application/json` 和 JSON 对象。GET 使用 URL 查询参数。讲稿号、批号、正文片段号与校样项号为非空字符串。稿版、断点、校样、实读和交件的号码为正整数。提示 `occurrence` 是 SQLite 有符号 64 位整数，同稿唯一。正文、提示与实读文字保留完整 JSON 字符串，可为空。成功写入返回 201，查询返回 200。

| 办理 | 请求 | 结果 |
|---|---|---|
| I1 录稿 | `POST /manuscripts`，`manuscript_id`、字符串数组 `segments`、整数数组 `breakpoint_positions` | 返回初始稿版、独立片段号、原断点号与 `import_order` |
| I1 查询 | `GET /manuscripts?manuscript_id=...` | 返回录入任次和 `current_version_id` |
| I2 删节 | `POST /edits`，`manuscript_id`、`parent_version_id`、`op: "delete"`、非空且无重复的 `segment_ids` | 返回新稿版、父版、编辑事实和读版内容 |
| I2 补写 | `POST /edits`，`manuscript_id`、`parent_version_id`、`op: "insert"`、`breakpoint_id`、`text` | 从指定断点之后插文并返回新稿版 |
| I2 读版 | `GET /versions?version_id=...` | 返回指定版的 `segments`、`breakpoints` 和编辑事实 |
| I3 登记提示 | `POST /cues`，`manuscript_id`、`breakpoint_id`、`occurrence`、`text` | 返回独立的提示和原断点出处 |
| I4 签校样 | `POST /proofs`，`version_id` | 返回 `proof_id`、`items` 和 `receipt` |
| I4 领校样 | `GET /proofs?proof_id=...` | 返回签发时保存的结果 |
| I5 登记实读 | `POST /readings`，`batch_id`、`proof_id`、`item_id`、`text` | 首次合法登记绑定固定校样并追加首条实读，后续返回新 `take_id` 和批内 `take_no` |
| I6 核对 | `GET /progress?batch_id=...` | 返回固定校样项、首读、已读项、欠读项、顺序偏差、文字偏差和合格首读 |
| I7 确认补读 | `POST /retakes`，`batch_id`、`item_id`、`take_id` | 确认一条同批同项且逐字正确的后续实读 |
| I8 签交件 | `POST /handoffs`，`batch_id` | 齐备时返回 `handoff_id`、固定项和 `receipt`。待补时返回 `status: "pending"` 和 `pending_item_ids` |
| I8 领交件 | `GET /handoffs?handoff_id=...` | 返回原签交件及逐项采用凭据 |

正文间隙从 0 开始，空正文有间隙 0。初稿同一间隙的断点按声明先后排列。删节后每个原断点仍可引用，原先后保持。补写发生在所选断点之后，同位而排在它之后的断点随插文移到后面。校样编排沿稿版读位和断点先后，每个断点的提示按整数任次升序。再次签发历史稿版使用该版的正文和关系，以及新签发时已受理的提示。先前签出的校样按原号领取。

每项首次登记进入初读序列。初读序列第 k 项与固定校样第 k 项比较，文字比较和顺序比较互相独立。原读合格须顺序和文字均符合。重录会产生新的独立实读，原首读及其核对结果可继续查阅。带班人确认待补项的合格后续实读后，签发采用确认的任次。交件使用固定校样的项序。

请求缺字段、类型不符、非有效 UTF-8 字符串、非法间隙或错误请求格式返回 400 与 `error`。请求体限 1 MiB。资源未知返回 404。重复稿号或提示任次、过期父版、批次绑错校样和重复确认返回 409。错稿断点、错误删节对象、异校样项和不合格补读返回 422。待补亦为 409，响应携带欠项而无签发凭据。失败写请求保持既有正式状态。每次成功签发分配独立号码，查询按该号码读取固定结果。
