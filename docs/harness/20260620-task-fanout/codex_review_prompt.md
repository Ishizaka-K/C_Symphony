# Goal

Claude Symphony に追加した「タスク分解 fan-out」機能の実装を独立レビューする。

`breakdown` 列のアイテムが `task-planner` Skill を完了したとき、Vault の
`Task/Task*.md` を読み取り、Task ごとに 1 アイテムを `implementation` 列へ
自動生成する機能。バグ、仕様不一致、データ破壊、競合、冪等性の穴、例外処理、
責務境界を重点的に見る。

# Context

- レビュー対象（実装。リポジトリを read-only で直接読んでよい）:
  - `app/core/task_fanout.py`: `discover_tasks()` / `TaskSpec`。Vault の `Task/Task*.md` 列挙とタイトル抽出。
  - `app/core/state.py`: `StateManager.create_items_from_tasks()`。冪等な一括生成。ロック方針は既存 `_lock_for` / `_load_unlocked` / `_save_unlocked` に従う。
  - `app/core/skill_config.py`: `SkillConfig.fanout_target()`。
  - `app/controller.py`: `AppController._on_runner_status_changed` 末尾の完了検知と `_maybe_fan_out()`。
  - `config/skills.json`: `task-planner` の `fanout` 設定。
- 設計書: `docs/harness/20260620-task-fanout/sekkeisyo.md`
- テスト: `tests/test_task_fanout.py` / `tests/test_state.py` / `tests/test_controller.py`
- テスト結果: `QT_QPA_PLATFORM=offscreen pytest tests/ -q` → 43 passed。

# Constraints

- 既存アーキテクチャ（Qt 非依存の core、Runner→Controller 一方向 status 更新、状態の atomic save）を前提に評価する。
- 好みの違いを High にしない。High は正しさ・安全性・データ整合に限定する。
- 実ファイルを編集しない。指摘ごとに具体的な修正案（可能なら修正前後コードか patch 案）を必ず示す。

# Done when

- Findings（重要度 High/Medium/Low、根拠、影響、具体的修正案つき）
- Open Questions
- Verdict（ship 可否）

# Output format

- Findings を重要度順に。各 finding に「該当ファイル:箇所 / 問題 / なぜ / 修正案」。
- 最後に Verdict。
