# AGENTS.md（ローカル専用 / gitignore対象）

このファイルはこのリポジトリで作業するAIエージェント向けのローカル手順です。`plans/`・`tasks/` とともに `.gitignore` 対象であり、**コミットしません**。

## 作業ドキュメントの場所

- プラン: `plans/` 配下のmdファイル（例: `plans/pythonista-sakura-port.md`）
- タスク: `tasks/` 配下のmdファイル（例: `tasks/pythonista-sakura-port.md`）
- 作業を始める前に上記プランとタスクを読み、進捗はタスクのチェックボックスを更新して記録すること。プラン変更時はプラン本文も更新すること。

## 現在の取り組み: Pythonista + さくらのAI Engine 移植

詳細は `plans/pythonista-sakura-port.md`、作業項目は `tasks/pythonista-sakura-port.md` を参照。要点:

- 対象APIはさくらのAI Engine（OpenAI互換、`https://api.ai.sakura.ad.jp/v1/chat/completions`、Bearer `<UUID>:<シークレット>`）。既定モデルは `gpt-oss-120b`。
- Pythonista版は `pythonista/co-vibe-gui.py`（`ui` モジュールGUI）＋StaShシェル連携を目標とする。`co-vibe.py` 本体はデスクトップ互換を維持したまま、Sakuraプロバイダ追加とPythonistaガードを行う。
- PythonistaはPython 3.10のみ。3.11+の構文・標準ライブラリを使わない。`subprocess` はiOSで `PermissionError` になるため、Pythonista時はsubprocess系ツールを無効化する。
- APIキー（`SAKURA_API_KEY` 等）はスクリプトと同じフォルダの `.env` に記入してもらい、そこから読む。キーをコード・ドキュメント・コミットに含めない。ユーザのトークンをチャットで貼ってもらわない（実機上の設定ファイルに書いてもらう）。
- Pythonista版のサンドボックス: エージェント/ツールがアクセスできるのはスクリプトと同じフォルダの `co-vibe-work/` のみ。`.env` はツールからは読み書き禁止（起動時のConfig読込のみ例外）。内部データは `co-vibe-work/.co-vibe/` に置き、ツールからは触らせない。詳細はプランの「サンドボックス設計」を参照。

## 進め方のルール

1. まずデスクトップで検証できる範囲（プロバイダ追加・ガード・テスト）から実装し、`python3 -m pytest tests/ -q` の回帰がないことを確認する。
2. 実機でしか分からない項目（StaShの実行API、UIスレッド、スクリプトフォルダとpath解決の実挙動 等）は推測で実装せず、Step 0のプローブ結果を `tasks/` にメモしてから判断する。
3. 実装は最小限に留め、デスクトップ版の既存挙動を変えない。
4. `plans/`・`tasks/`・`AGENTS.md` は `.gitignore` 済みのため、新規ファイルをコミット対象に含めないこと（`git status` で未追跡にならないことを確認）。
