# 設計書: タスク分解完了時のアイテム fan-out

## 目的

Claude Symphony で、`breakdown` 列のアイテムが `task-planner`（タスク分解）Skill を
完了したとき、Vault に生成された `Task/Task*.md` を読み取り、**Task ごとに 1 アイテム**を
`implementation` 列へ自動生成する。Task が N 個なら N 個のアイテムができる。

## フロー

```text
breakdown 列のアイテムで task-planner 実行
-> Skill 完了 (exit 0 -> item.status=completed)
-> Controller が「分解アイテム完了」を検知
-> StateManager が Vault/<Product>/Task/Task*.md を列挙・解析
-> Task ごとに implementation 列へ子アイテム生成 (skill_type=harness-implement)
-> itemAdded を N 回 emit -> カンバンに N 枚のカード
```

## 責務分離

| レイヤ | 追加/変更 | 責務 |
| --- | --- | --- |
| `app/core/task_fanout.py`（新規, Qt非依存） | `discover_tasks(vault_path) -> List[TaskSpec]` | Vault I/O。`Task*.md` を自然順で列挙し、先頭見出しからタイトル抽出。 |
| `app/core/state.py` | `StateManager.create_items_from_tasks(...)` | discover 結果から冪等に一括生成。 |
| `app/core/skill_config.py` | `SkillConfig.fanout_target(skill_type)` | fan-out 対象 skill と生成先（列・skill）を `skills.json` 駆動で返す。 |
| `app/controller.py` | `AppController._maybe_fan_out(item)` | 完了検知 -> state へ委譲 -> `itemAdded` emit。 |
| `config/skills.json` | `task-planner` に `fanout` | 生成先 `{column: implementation, skill_type: harness-implement}`。 |

## 冪等性

子アイテム `metadata` に `source_item_id` と `task_key`（例 `Task1`）を持たせ、
同じ組が既存ならスキップ。分解やタスクレビューの再実行でも二重生成しない。
新しい Task ファイルが増えた分だけ追加生成する。

## 受け入れ条件（テスト）

- `tests/test_task_fanout.py`: 自然順（Task2 < Task10）、見出し抽出、`00_plan.md` 除外。
- `tests/test_state.py`: `create_items_from_tasks` の生成内容・冪等性・追加生成。
- `tests/test_controller.py`: 完了時に Task 数だけ `itemAdded`、対象外 skill は無反応。

## 既存設計との整合

- item status は Runner -> Controller の一方向更新を維持（二重書き込みしない）。
  fan-out は `statusChanged` 受信後、status==completed のときだけ起動する。
- config 未対応の呼び出し元（テストの `object()`）でも壊れないよう `getattr` ガード。
