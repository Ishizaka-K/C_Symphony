# Goal

Claude Symphony（PySide6 デスクトップアプリ）に「タスク分解 fan-out」機能を実装する
Unified Diff Patch 案を作成する。

`breakdown` 列のアイテムが `task-planner` Skill を完了したとき、Vault の
`Task/Task*.md` を読み取り、Task ごとに 1 アイテムを `implementation` 列へ
自動生成する。Task が N 個なら N 個のアイテムを作る（数は固定でなく可変）。

すでに受け入れ用テストは追加済み。これらのテストを **すべて green** にする実装を行う。

# Context

- Important files:
  - `app/core/state.py`: `StateManager`。`add_item` / `update_item` / `_new_id` / `_find_item` / `_lock_for` / `_load_unlocked` / `_save_unlocked` を踏襲する。
  - `app/core/models.py`: `Item`（`id, project_id, title, column, skill_type, status, metadata`）, `Project`(`vault_path` あり), `ItemStatus`。
  - `app/core/skill_config.py`: `SkillConfig`。`_data` dict を持つ。`resolve_slash` / `base_flags` と同じ流儀で `fanout_target` を足す。
  - `app/controller.py`: `AppController`。`_on_runner_status_changed` 末尾で完了検知して fan-out する。`itemAdded` シグナルで UI 反映。
  - `config/skills.json`: skill 定義。`task-planner` に fan-out 設定を足す。
- Tests（これを満たすこと。変更しない）:
  - `tests/test_task_fanout.py`: `from app.core.task_fanout import discover_tasks`。`TaskSpec(key,title,path)`。自然順（Task2<Task10）、先頭 `# 見出し` をタイトル、無ければ key、`00_plan.md` 除外、`Task` ディレクトリ無しは空リスト。
  - `tests/test_state.py`: `StateManager.create_items_from_tasks(source_item_id, column, skill_type, project_id=None) -> List[Item]`。生成 item は `metadata={"source_item_id","task_key","task_path"}`。冪等（再実行は `[]`）。Task 追加分のみ追加生成。
  - `tests/test_controller.py`: 完了した `task-planner` アイテムで `state.create_items_from_tasks(item.id, "implementation", "harness-implement", project_id=...)` を呼び、返った子ごとに `itemAdded` を emit。対象外 skill では呼ばない。
- Current behavior:
  - `_on_runner_status_changed` は item を読み `itemUpdated` と `statusChanged` を emit するだけ。

# Constraints

- 既存のファイル構成、命名、ロック方針、`to_dict`/`from_dict` 慣習に合わせる。
- item status は Runner -> Controller の一方向更新を壊さない。fan-out は status==completed のときだけ。
- config 未対応の呼び出し元（テストで `config=object()`）でも壊れないよう、controller 側は `getattr(self.config, "fanout_target", None)` でガードする。
- `task_fanout.py` は Qt 非依存（PySide6 を import しない）。
- 実ファイルを直接編集しない。**Unified Diff Patch 案だけ**を返す。
- 破壊的変更や無関係なリファクタを含めない。

# Done when

- 追加済みテストがすべて green:
  `QT_QPA_PLATFORM=offscreen pytest tests/ -q`
- 既存テスト（36 件想定）が引き続き green。

# Output format

- 変更/新規ファイルごとに Unified Diff Patch（`diff --git` 形式）。
- 末尾に「適用後の検証コマンド」と「想定リスク」を簡潔に。
