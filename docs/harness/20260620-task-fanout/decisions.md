# 実装レビュー記録: タスク分解 fan-out

レビュー主体: Codex 独立レビュー + code-review プラグイン（correctness / cleanup の2 finder agent）。

## 自動修正済み（gate 内で修正、再レビュー対象）

| # | 重要度 | 指摘 | 対応 |
| --- | --- | --- | --- |
| 1 | High | 子アイテムが `task_path` を持つのに Runner が使わず、全アイテムで同じ `/harness-implement` を送信。カードと Task の 1:1 対応が実行時に不成立。 | `SkillRunner._append_task_arg` を追加。子の `task_path` を Vault 相対パスとして slash 引数に付与。Vault 外パスは無視。テスト2件追加。 |
| 2 | Medium | `_task_title` が読取り失敗（権限・非UTF-8）で例外を伝播し fan-out 全体を中断。 | `try/except OSError` + `errors="replace"`。best-effort 化。 |
| 3 | Medium | `_maybe_fan_out` の `column != "breakdown"` ハードコードが config 駆動設計と二重ガード・列名変更で黙って停止。 | 列ガード削除。`fanout_target`（config）だけで判定。 |
| 4 | Medium | 別プロジェクト実行中に切替済みのとき、完了由来の子が現ボードへ混入。 | `MainWindow._on_item_added/_on_item_updated` に project_id ガード。 |
| 5 | Low | `create_items_from_tasks` 冒頭の `_find_item` が project_id 省略時に全 state を二重ロード。 | pid 解決のみに縮小。存在検証はロック内に一本化。冪等キーのコメント追記。 |

検証: `QT_QPA_PLATFORM=offscreen pytest tests/ -q` → 45 passed。

## ユーザー判断が必要（未決）

| # | 重要度 | 論点 | 現状の挙動 | 選択肢 |
| --- | --- | --- | --- | --- |
| A | High | task-planner 再実行時の子ドリフト | 新規 `task_key` のみ追加。中身が変わった/削除された Task の古い子は残存。 | (a) 初回のみ想定で現状維持 (b) 既存子のタイトル同期＋消えた Task の子に警告 (c) 再実行を警告/禁止 |
| B | Medium | 完了イベント取りこぼし時の復旧 | 完了保存後・fan-out 前にクラッシュ/別プロジェクト中だと子が作られない。 | (a) 現状維持 (b) プロジェクト読込時に completed 親を再 fan-out（冪等なので安全） |
| C | Low | 空 fan-out（Task 0件）時のフィードバック | 無言で子0件。 | (a) 現状維持 (b) 情報通知（status/log）を出す |

決定後、本ファイルと Obsidian `Claude Symphony/decisions.md` に確定内容を反映する。
