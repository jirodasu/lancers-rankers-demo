# 変更履歴（CHANGELOG）

それ以前の履歴は `git log` と PR を参照。

## 2026-11-28（ブランチ `claude/p0-audit-draft-guard`、未マージ）

- 修正：試作アリーナが不完全なブラウザ保存下書き（clearRank・chance・displayName 欠損、不正な値）で停止・無限待機する問題（KI-03）。戦闘で使う項目をすべて検証し、不備のある下書きは使わず正本で戦う。
- 修正：勝利バナーが撃破したランクとボス名を表示する（QA-101）。
- テスト：`tests/arena_draft_validation.mjs`（壊れた下書き13ケース）、`tests/victory_banner_contract.py` を追加し CI に登録。
- テスト：`rank9_five_battle_regression.py` のバナー文字列チェックを新しい表示方式に合わせて更新（ランク9の表示内容は同じ）。
- 文書：`docs/DEVELOPMENT_STATUS.md`、`docs/KNOWN_ISSUES.md`、本ファイルを追加。
- 変更していないもの：`config/lancers-tuning.json`、ランク10〜8のバランス・操作、ランク9のS評価72秒、素材。
