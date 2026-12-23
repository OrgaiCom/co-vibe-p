# Tasks: Pythonista + さくらのAI Engine 移植

対応するプラン: `plans/pythonista-sakura-port.md`
完了したらチェックを入れる。`plans/`・`tasks/`・`AGENTS.md` はリポジトリ管理対象の作業ドキュメントなので、変更は適切なコミットに含める。

## Step 0: 実機プローブ（ブロッカー検証）

- [ ] Pythonista実機で `import stash` が成功するか確認
- [ ] StaShのコマンドをプログラムから実行し、出力を捕捉できるか確認（`echo`, `ls`, `cat` 等、対応コマンド一覧をメモ）
- [ ] `signal.signal` / `sys.stdout.isatty()` / `os.path.expanduser("~")` の実挙動を確認
- [ ] `import ui` の可否を確認（Keychainは使わない）
- [ ] スクリプトフォルダ（`__file__` のフォルダ）に `co-vibe-work/` を作成できるか、`os.path.realpath` / symlink解決が想定どおり動くかを確認
- [ ] `@ui.in_background` スレッドから画面を更新できるか確認（不可なら同期実行フォールバックを決定）

## Step 1: Sakuraプロバイダ追加（`co-vibe.py`）

- [ ] `Config` に `sakura_api_key` / `sakura_base_url` を追加
- [ ] `.env` 読込・configファイル読込・環境変数読込に `SAKURA_API_KEY` を追加（Pythonista時はスクリプトと同じフォルダの `.env` のみを読むよう限定）
- [ ] `MultiProviderClient.PROVIDER_ENDPOINTS["sakura"]` に `https://api.ai.sakura.ad.jp/v1` を追加
- [ ] `PROVIDER_KEY_ENVS["sakura"] = "SAKURA_API_KEY"` を追加
- [ ] モデル登録: 既定 `gpt-oss-120b`（131072文脈）、strong候補 `preview/Kimi-K2.7-Code`（262144文脈）、必要に応じて他のtool call対応モデル
- [ ] `_has_key`・モデル解決（tier/*_PROVIDERS/*_CONTEXT_SIZES）・起動バナー表示にsakuraを追加
- [ ] `max_tokens` クランプ（4,096–32,000）と `finish_reason=length` 時の警告を追加
- [ ] `.env.example` に `SAKURA_API_KEY` を追記
- [ ] 単体テスト追加（モックでsakuraプロバイダのモデル解決・リクエスト先URL・認証ヘッダーを確認）
- [ ] `python3 -m pytest tests/ -q` で既存テストの回帰がないことを確認

## Step 2: Pythonistaガード＋サンドボックス基盤（`co-vibe.py`）

- [ ] Pythonista判定ヘルパーを追加（`ui` import可否＋環境変数による上書き）
- [ ] import時の `signal.signal` 設定（118–119行、10228行付近）を例外で囲む
- [ ] `sys.stdout.isatty()` 直接呼び出しを安全化（181行、308行、7993行など）
- [ ] Pythonista時はOllama自動検出をスキップ
- [ ] 作業ルート `WORKSPACE_ROOT = <スクリプトフォルダ>/co-vibe-work` を定数化し、無ければ作成。作業ディレクトリ（cwd）をそこに固定
- [ ] 設定・セッション・履歴・権限ファイルの保存先を `co-vibe-work/.co-vibe/` に変更（Pythonista時）
- [ ] パスガード用共通ヘルパーを実装（`realpath` 解決。`co-vibe-work/` 外・`.env`・`.co-vibe/`・スクリプト本体へのパスを拒否し、拒否理由をモデルへ返せる形にする）
- [ ] 単体テスト追加（Pythonista判定を強制した場合にツール除外・パス解決・サンドボックス拒否が期待どおりであること）

## Step 3: GUIチャット（ツールなし）

- [ ] `pythonista/co-vibe-gui.py` を作成（ログ表示・入力欄・送信/停止/クリアボタン・モデル表示・作業フォルダ `co-vibe-work/` パス表示）
- [ ] `co-vibe.py` を `importlib` で読み込み、Sakuraプロバイダでチャットできるようにする
- [ ] ストリーミング応答を `@ui.in_background` で実行し、チャンクをログへ追記
- [ ] Step 0の結果に基づきUI更新方式（バックグラウンド or 同期）を確定
- [ ] 実機で送信→応答表示を確認（トークンはスクリプトと同じフォルダの `.env` に記入し、コードに書かない。APIキー自体は画面・ログに表示しない）
- [ ] `.env` が無い／キー未記入の場合に「スクリプトと同じフォルダの `.env` に `SAKURA_API_KEY` を記入してください」と案内されることを確認

## Step 4: ファイルツール有効化＋サンドボックス適用＋権限UI

- [ ] `subprocess` 系ツール（Bash/MCP/Clipboard/Screenshot/ProcessManager等）をPythonista時にレジストリから除外
- [ ] 純Pythonツール（Read/Write/Edit/Glob/Grep/WebFetch/WebSearch/NotebookEdit等）がPythonistaで動くことを確認
- [ ] 全ツールのパス解決にパスガードを適用し、探索範囲を `co-vibe-work/` 内に限定
- [ ] サンドボックス拒否のテストを追加・確認: `../.env` 等のtraversal、絶対パス、symlink経由の脱出、`.env` の読み書き、`.co-vibe/`・スクリプト本体へのアクセスが全ツールで拒否されること
- [ ] 権限確認をGUI方式にする（既定は自動許可しない。`input()` 前提の確認コードをGUI経路では使わない）
- [ ] 実機で `co-vibe-work/` 内のファイル作成/編集の往復と、ワークスペース外・`.env` へのアクセス拒否を確認

## Step 5: StaSh Bash連携（試行）

- [ ] StaSh実行シムを実装（ホワイトリスト方式で小さいコマンド集合から開始。作業ディレクトリを `co-vibe-work/` に固定し、絶対パス・`..`・`.env` を含むコマンドを拒否）
- [ ] 対応外コマンドは「iOSでは実行不可」とモデルへ返し、無限ループを防止
- [ ] 出力を捕捉できない場合はBashTool無効化＋理由返却にフォールバック
- [ ] 実機で `echo` / `ls` 等がモデル経由で実行できるか確認（`cat ../.env` のような脱出コマンドが拒否されることも確認）

## Step 6: ドキュメントと最終検証

- [ ] `pythonista/README-pythonista.md` を作成（配置手順・StaSh導入・トークン発行手順・実機チェックリスト。スクリプトと同じフォルダの `.env` にキーを記入すること、アクセス可能なのは `co-vibe-work/` のみで `.env` はツールから読めないことを明記）
- [ ] `python3 -m pytest tests/ -q` 全テスト通過を確認
- [ ] 実機チェックリストをユーザと一緒に実施（送信/`co-vibe-work/` 内のファイル編集/StaSh、および `../.env` 等のサンドボックス脱出が拒否されること）
- [ ] Python 3.10構文チェック（`ast.parse(..., feature_version=(3,10))`）が通ることを確認
