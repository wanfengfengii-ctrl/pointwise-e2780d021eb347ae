# 青石社区展馆电话导览

运营员从固定录音标签制作并发布电话菜单。访客按实际听到的号码选听。值班员可查回实播、按键和固定交班件。现场通过持久化实播事件模拟实际出声，录音样例为固定内容标签。

## 运行

使用 Python 3.11 标准库，在仓库根目录运行 `python3 -B demo.py`。演示临时启动两个环回 HTTP 服务并使用两套独立 SQLite。正常完整回归入口为 `python3 -B check_project.py`，由控制台物化时提供。也可直接运行 `python3 -B -m unittest discover -s tests -t .`。

需要保持服务运行时，在两个终端分别执行：

```sh
python3 -B -m playout.http --db playout.sqlite --port 8766
python3 -B -m calls.http --db guide.sqlite --port 8765 --playout http://127.0.0.1:8766
```

两条命令的数据库路径分别指定。启动后向导览端 `POST /seed_demo` 发送 `{}`。开放样例场次为 `gallery`，闭馆样例为 `closed-gallery`。重跑初始化只补缺失样例。样例当前版首次发布前，若已有同号原件仍待审核，初始化报告 `needs_review`，审核后可重跑。

## JSON HTTP

所有接口使用 `POST /<操作>` 和 JSON 对象请求体。表中参数与 JSON 字段同名。读取未知的目录、来电或交班件时返回 HTTP 404。原号已被不同参数使用时返回 HTTP 409 和 `request_conflict`。错误体形如 `{"error":"duplicate_digit"}`。原号为非空短字符串，版号、校样号、来电号、轮号、提示号和交班号为正整数。一个来电只有一轮，轮号取该来电的整数号。

| 导览端操作 | 参数 | 结果 |
| --- | --- | --- |
| `media_register` | `recording_id, title, content`，可选 `review` 为 `approve` | 固定原件和审核状态。同号同稿可复领或补审核。 |
| `media_get` | `recording_id` | 固定原件和审核状态。 |
| `catalog_preview` | `session_id, entries` | 校样号、基准版、候选映射和有序差异。`entries` 是 `[{"digit":2,"recording_id":"fossil"}]` 形式的行数组。 |
| `catalog_preview_get` | `preview_id` | 固定校样。 |
| `catalog_release` | `session_id, preview_id, request_id` | `pending` 或 `confirmed` 和目标版号。同参续办核回现场原执。场次一次办理一笔，校样基准已变时返回 `preview_outdated`。 |
| `release_get` | `request_id` | 已存办理状态，未知原号为 `null`。 |
| `session_get` / `edition_get` | 分别为 `session_id` / `edition_id` | 场次状态和当前确认版 / 指定确认版的固定映射。 |
| `call_open` | `session_id, request_id` | `active` 以及来电、轮和初次候选，或等待现场的 `pending`。原号复领初始开轮结果。 |
| `call_get` / `menu_get` | `call_id` / `call_id, turn_id` | 来电状态与截止点 / 当前候选。 |
| `call_select` | `call_id, turn_id, digit, request_id` | `selected` 及讲解和首播出处，或 `unheard`。现场暂不可达时为 `pending`，同号可续办。 |
| `selection_get` / `call_selections` | `request_id` / `call_id` | 原号应答或 `null` / 成功选听序列。 |
| `call_close` / `close_get` | `call_id, request_id` / `request_id` | 续办关闭并取得两个截止点 / 查询本地关闭办理。首次关闭原号拥有该来电的关闭办理。 |
| `review_get` | `call_id` 或 `shift_id` | 按关闭来电封存或复领，或按既有交班号读回固定件。 |

目录键是 JSON 整数 0–9，差异以数字升序返回。映射序列化为以数字字符串为属性的对象。差异的 `classification` 为 `added`、`removed`、`retained` 或 `redirected`，缺少的讲解为 `null`。

| 现场操作 | 参数 | 结果 |
| --- | --- | --- |
| `prompt_play` | `turn_id, prompt_id, request_id` | `played` 及序号和来源，或确定的 `stale` / `closed`。候选给出可直接用作原请求号的 `delivery_id`。使用新原号合法重播时投递该键的首播提示。 |
| `delivery_get` / `first_play` | `request_id` / `turn_id, digit` | 原投递结果 / 本轮本键的首播事实。无结果为 `null`。 |
| `turn_plays` | `turn_id`，可选 `cutoff` | 按序号排列的实播，含截止序号自身。 |
| `installed_get` / `install_get` | `session_id` / `request_id` | 现场当前版 / 安装原执。无结果为 `null`。 |
| `queue_menu` | `session_id, turn_id, edition_id` | 导览端按确认版领取现场候选的接缝。现场已推进而导览尚未核回时返回 `menu_not_current`，导览端对候选请求报待核。 |
| `install_edition` | `session_id, request_id, base_edition, edition_id, entries` | 按基准版安装现场投影。`entries` 是数字字符串到含 `recording_id`、`title` 的对象的映射。 |
| `stop_turn` | `turn_id, request_id` | 停止该轮并保存包含式实播截止点。 |

同轮不同键可来自不同目录。首播承诺以现场实播为准，失答后可按原号查回。受改号影响的旧提示不得迟到抢首播，未受影响的排队提示仍可执行。未提示的按键回执可复领，之后实际听到提示的访客使用新的按键原号。关闭后成功选听及实播的旧原执仍可查回。两个截止范围均核得后才可封存，交班保留各次选听、无人选听的实播、固定原件和差异。
