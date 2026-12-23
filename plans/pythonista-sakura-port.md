# Plan: Pythonista + さくらのAI Engine 移植

## 確定した前提

| 項目 | 決定内容 |
|---|---|
| 対象API | さくらのAI Engine（OpenAI互換API: `https://api.ai.sakura.ad.jp/v1/chat/completions`, Bearerトークン形式 `<UUID>:<シークレット>`） |
| Pythonista版の範囲 | co-vibe移植版＋StaShシェル（`launch_stash.py` 経由の純Pythonシェル） |
| UI方式 | Pythonista `ui` モジュールによるGUI |
| 既定モデル（仮定） | `gpt-oss-120b`（131,072文脈、非preview、公式サンプルで使われているモデル、tool call対応） |
| APIキー保管 | **スクリプトと同じフォルダにある `.env` に記入する**（`SAKURA_API_KEY=...`）。Pythonista版はその `.env` のみを読む（他の場所の `.env`・Keychainは使わない）。トークンはコード・チャット・gitに含めない |
| 作業フォルダ（サンドボックス） | **スクリプトと同じフォルダにある `co-vibe-work/` フォルダのみ**をエージェント/ツールのアクセス対象とする。作業ディレクトリは `co-vibe-work/` に固定する |
| `.env` アクセス禁止 | `.env` は**ツール（Read/Write/Edit/Glob/Grep/Bash等）からは読み書き禁止**。起動時の `Config` がAPIキーを読む処理のみ例外とする。スクリプト本体（`co-vibe.py` 等）もツールからは触れない |
| 対象外 | `co-vibe-proxy.py` のiPhone常駐（iOSバックグラウンド約30秒で停止するため不可）、任意バイナリ実行、料金プラン確認（ユーザ側コントロールパネルで確認） |

## 現行コードの確認結果（2026-12-23時点）

- `co-vibe.py` は10,971行、Pure Python標準ライブラリのみ（`urllib` 中心）で外部依存なし。
- Python 3.10構文としてparse可能（`ast.parse(..., feature_version=(3,10))` で確認済み）。PythonistaはPython 3.10のため、新規コードも3.11+構文・3.11+標準ライブラリ（例: `datetime.UTC`, `tomllib`）を使わないこと。
- OpenAI互換経路 `_chat_openai_compat`（`co-vibe.py` 約2177行）が `{endpoint}/chat/completions` へBearer認証でPOSTするため、さくらプロバイダはエンドポイントとモデル登録の追加で接続できる。
- プロバイダ定義箇所: `MultiProviderClient.PROVIDER_ENDPOINTS` / `PROVIDER_KEY_ENVS` / `MODELS`（約1443–1483行）、`Config` のモデルレジストリ（`MODEL_PROVIDERS` / `TIER_DEFAULTS` / `MODEL_CONTEXT_SIZES`、約965–1040行）。
- Sakuraモデル仕様（公式マニュアル「チャット生成モデルの仕様」）:
  - tool call対応: `gpt-oss-120b`, `preview/gemma-4-31b-it`, `preview/Qwen3.6-35B-A3B`, `preview/Kimi-K2.7-Code`, `preview/GLM-5.3-Flash`, `preview/DeepSeek-V4.1-Flash-1017`
  - tool call非対応（`tools` を送ると400エラー）: `llm-jp-3.1-8x13b-instruct4`, `preview/Phi-4-mini-instruct-cpu`, `preview/Qwen3-0.6B-cpu`, `preview/Qwen3-VL-30B-A3B-Instruct` → エージェント用には登録しない
  - reasoningモデルでは思考トークンも `max_tokens` に含まれ、`max_tokens` が小さいと `content` が `null` になりうる（推奨4,096以上、上限32,000）。
- モデル名検証正規表現 `^[a-zA-Z0-9_.:\-/]+$`（約1151行）は `preview/...` のスラッシュを含むIDを許可している。

## Pythonista固有の制約（公式FAQ等）

- Python 3.10のみ。コンパイル済み拡張モジュールは追加不可（純Pythonのみコピー可）。
- `subprocess` / `multiprocessing` は存在するがプロセス起動は `PermissionError`（iOSサンドボックス）。全スクリプトはアプリ同一プロセスで動作。
- `readline` / `curses` / `Tkinter` 不可（GUIは `ui` モジュール）。
- バックグラウンドでは約30秒で実行停止しうる（長駐サーバ不可）。
- StaSh（`ywangd/stash`）はPythonista内で動く純Pythonシェル。現行0.7.5がPython 3.10.4で部分的に動く報告があるが、一部コマンドは動作しない前提。`launch_stash.py` は `~/Documents` に置かれるランチャー。
- 現行コードの主な障害箇所:
  - import時の `signal.signal` 設定（118–119行、10228行付近）→ 例外で囲む
  - `sys.stdout.isatty()` 直接呼び出し（181行、308行、7993行など）→ 安全なヘルパー経由にする
  - 設定・状態ディレクトリ `~/.config/co-vibe`, `~/.local/state/co-vibe`（757–758行）→ Pythonista時は `co-vibe-work/.co-vibe/` 配下へ（詳細は後述「サンドボックス設計」）
  - `.env` 探索候補: `Config._load_dotenv` は `~/.local/lib/co-vibe/.env` とスクリプトフォルダの `.env` を候補にしている → Pythonista時はスクリプトフォルダ直下の `.env` のみに限定する
  - `subprocess.` 呼び出し約60箇所（BashTool、MCPClient、ClipboardTool、ScreenshotTool、ProcessManagerToolなど）→ Pythonista時はツールごと無効化、またはStaSh差し替え
  - Ollama自動検出（`_detect_ollama`、2秒タイムアウト）→ Pythonista時はスキップ
  - ScrollRegion（DECSTBM）は非TTYで無効化される既存ガードがあり、そのまま流用可能

## サンドボックス設計（Pythonista版の必須要件）

配置イメージ（ `<script_dir>` は `co-vibe.py` / `co-vibe-gui.py` があるフォルダ）:

```
<script_dir>/
  co-vibe.py            # スクリプト本体（ツールからのアクセス禁止）
  co-vibe-gui.py        # GUIエントリ（同上）
  .env                  # APIキー記入場所（ツールからのアクセス禁止。起動時のConfig読込のみ許可）
  co-vibe-work/         # ← エージェント/ツールがアクセスできる唯一の領域
    .co-vibe/           # セッション・履歴・権限設定などの内部データ（ツールからのアクセス禁止）
    （作業ファイル）
```

ルール:

1. **作業ルート固定**: `WORKSPACE_ROOT = <script_dir>/co-vibe-work`（無ければ作成）。エージェントの作業ディレクトリ（cwd）は常にこのフォルダとし、GUIにもこのパスを表示する。
2. **到達範囲チェック**: 全ファイルツール（Read/Write/Edit/Glob/Grep/NotebookEdit/WebFetch等の保存先を含む）がパスを受け取る前に共通ヘルパーで解決し、以下を拒否する:
   - `WORKSPACE_ROOT` 外への絶対パス／相対パス（`..` による親フォルダへの脱出を含む）
   - シンボリックリンク経由で `WORKSPACE_ROOT` 外を指すパス（`realpath` で解決して判定）
   - ファイル名が `.env` のパス（`<script_dir>/.env`、およびワークスペース内の `.env` も含む）
   - `co-vibe-work/.co-vibe/` 配下の内部データ、およびスクリプト本体へのパス
   拒否時は例外を投げず、「サンドボックス外のためアクセスできません」とモデルへ返してエージェントを止めない。
3. **`.env` の読込**: Pythonista版では `<script_dir>/.env` のみを候補とし、起動時の `Config._load_dotenv` だけが読む。それ以外（ツール、ログ出力、デバッグ表示）で `.env` の中身やAPIキーを表示・送信しない。`.env` が無い場合はGUI上で「同フォルダに `.env` を置いて `SAKURA_API_KEY` を記入してください」と案内する（キー自体の入力欄は作らない）。
4. **内部データ**: 設定・セッション・履歴・権限ファイルは `co-vibe-work/.co-vibe/` に置く（旧 `~/.config`・`~/.local/state` はPythonista時に使わない）。
5. **StaSh/Bash**: 実行前に作業ディレクトリを `co-vibe-work/` に固定し、絶対パス・`..`・`.env` を含むコマンド文字列を拒否する。ホワイトリスト方式（Step 5）と組み合わせる。
6. **限界の明記**: Pythonista/iOS自体がアプリ単位のサンドボックスであり、上記はその内側でエージェントの行動範囲を `co-vibe-work/` に絞るアプリ内制御である。StaShは同一プロセスで動くため文字列検証をすり抜ける余地は残り、完全なOSレベルの隔離ではない。この前提をドキュメントに明記し、権限確認（自動許可にしない）を併用する。

## 実装ステップ

### Step 0: 実機プローブ（最優先・ブロッカー検証）
実機でしか分からない項目を小さいスクリプトで先に確認する:
- `import stash` 可否、StaShのコマンド実行・出力捕捉API（`echo`/`ls`/`cat` 等がプログラムから呼べるか）
- `signal.signal` / `sys.stdout.isatty()` / `os.path.expanduser("~")` の実挙動
- `import ui` の可否（Keychainは使わないため不要）
- `<script_dir>`（`__file__` のフォルダ）と `co-vibe-work/` 作成可否、`os.path.realpath` / シンボリックリンク解決の実挙動
- `@ui.in_background` スレッドから画面更新できるか（できない場合は同期実行にフォールバック）

### Step 1: Sakuraプロバイダ追加（デスクトップで検証可能）
- `Config`: `sakura_api_key` / `sakura_base_url` を追加し、`.env`・configファイル・環境変数の読込、CLI引数なしの自動検出に対応。Pythonista時は候補をスクリプトフォルダ直下の `.env` のみに限定し、ユーザはそこに `SAKURA_API_KEY=...` を記入する。
- `MultiProviderClient`: `PROVIDER_ENDPOINTS["sakura"] = "https://api.ai.sakura.ad.jp/v1"`、`PROVIDER_KEY_ENVS["sakura"] = "SAKURA_API_KEY"`、モデルを `MODELS` に登録（既定 `gpt-oss-120b`、strong候補 `preview/Kimi-K2.7-Code`、文脈長を正しく設定）。
- `_has_key` / モデル解決 / バナー表示にsakuraを追加。
- `max_tokens` を推奨レンジ（4,096–32,000）にクランプし、`finish_reason=length` かつ本文空のケースをデバッグ表示。
- `.env.example` に `SAKURA_API_KEY` を追記。
- デスクトップ互換を維持し、既存テストが壊れないこと。

### Step 2: Pythonistaガード＋サンドボックス基盤
- Pythonista判定（例: `ui` モジュールのimport可否＋明示的な環境変数上書き）を導入。
- `signal` 設定・`isatty()` を上記障害箇所のとおり安全化。
- Pythonista時はOllama検出をスキップする。
- サンドボックス基盤を実装する: `WORKSPACE_ROOT = <script_dir>/co-vibe-work` を定数化して作業ディレクトリに固定し、設定・セッション・履歴は `co-vibe-work/.co-vibe/` に置く。
- パスガード用共通ヘルパーを用意する（`realpath` 解決、`WORKSPACE_ROOT` 外・`.env`・`.co-vibe/`・スクリプト本体へのアクセス拒否）。全ツールがこのヘルパー経由でパスを解決するようにする。

### Step 3: GUIチャット（ツールなしで先に動作確認）
- 新規エントリ `pythonista/co-vibe-gui.py` を作成。
- ログ表示欄（TextView）・入力欄・送信/停止/クリアボタン・モデル/戦略ラベルを持つ `ui.View` を構築。
- `co-vibe.py` を `importlib` 経由で読み込み、`MultiProviderClient.chat` のストリーミングを `@ui.in_background` で実行し、チャンクをログへ追記。画面には作業フォルダ `co-vibe-work/` のパスを表示する。
- `.env` が無い／キーが未記入の場合は、キー値を表示せず「スクリプトと同じフォルダの `.env` に `SAKURA_API_KEY` を記入してください」と案内する。
- ツールはまだ無効。この段階で「Sakuraと会話できる」状態を実機確認する。

### Step 4: ファイルツール有効化＋サンドボックス適用＋権限UI
- `subprocess` 系ツール（Bash/MCP/Clipboard/Screenshot/ProcessManager等）をPythonista時にツールレジストリから除外。
- 純Pythonツール（Read/Write/Edit/Glob/Grep/WebFetch/WebSearch/NotebookEdit等）を有効化し、全ツールのパス解決にStep 2のパスガードを適用する（探索範囲も `co-vibe-work/` 内に限定）。
- `.env`・`.co-vibe/`・スクリプト本体・ワークスペース外への読み書きが全ツールで拒否されることをテストする（`../.env` などのtraversal、絶対パス、symlink経由）。
- 権限確認はGUIのトグル/確認方式をStep 0の結果で決定。既定は自動許可（`-y` 相当）にしない。

### Step 5: StaSh Bash連携（試行・最も不確実）
- `BashTool` をStaSh実行シムに差し替え。作業ディレクトリを `co-vibe-work/` に固定し、絶対パス・`..`・`.env` を含むコマンドを拒否する。
- 対応コマンドのホワイトリスト（例: `ls`, `cat`, `echo`, `pwd`, `head` 等）から小さく開始し、対応外は「iOSでは実行不可」をモデルへ返して無限ループを防ぐ。
- 出力捕捉がプログラムから取れない場合、BashToolは無効のまま理由を返す設計に留める。
- StaShは純Pythonコマンド集合であり、gitバイナリ・pip・コンパイル済みバイナリの実行は不可。この制約をドキュメントに明記する。

### Step 6: ドキュメントと検証
- `pythonista/README-pythonista.md`: iCloud Drive/Files経由の配置手順、StaSh導入手順、AI Engineトークン発行手順（コントロールパネル → アカウントトークン）、「スクリプトと同じフォルダの `.env` に `SAKURA_API_KEY` を記入すること」「エージェントがアクセスできるのは `co-vibe-work/` のみで、`.env` はツールから読めないこと」を明記。実機チェックリストには「`../.env` を読ませようとする」などの脱出確認を含める。
- デスクトップ検証: `python3 -m pytest tests/ -q`（既存840テストの回帰＋Sakuraプロバイダ/Pythonistaガード/サンドボックスの単体テストをモックで追加）。
- 実機検証（ユーザ側）: トークンをスクリプトフォルダの `.env` に設定 → GUIから送信 → `co-vibe-work/` 内でのファイル作成/編集 → ワークスペース外・`.env` へのアクセスが拒否されること → StaShコマンド確認。

## 成果物レイアウト（予定）

```
co-vibe.py                    # Sakuraプロバイダ＋Pythonistaガード（デスクトップ互換維持）
.env.example                  # SAKURA_API_KEY を追記
pythonista/
  co-vibe-gui.py              # Pythonista上で実行するGUIエントリ（co-vibe.pyと同フォルダに置く）
  README-pythonista.md        # 導入手順・StaSh手順・実機チェックリスト
tests/                        # sakura / pythonista guard / sandbox のテスト追加
plans/  tasks/  AGENTS.md     # ローカル作業用（.gitignore対象、コミットしない）

# Pythonista上での配置（スクリプトと同じフォルダ）
<script_dir>/
  co-vibe.py / co-vibe-gui.py
  .env                        # SAKURA_API_KEY を記入（ツールからはアクセス禁止）
  co-vibe-work/               # エージェントの作業領域（アクセス可能な唯一のフォルダ）
    .co-vibe/                 # セッション・履歴などの内部データ（ツールからはアクセス禁止）
```

## リスク

- サンドボックスはアプリ内の制御であり、同一プロセスで動くStaShの文字列検証はすり抜け余地が残る（OSレベルの隔離ではない）。権限確認を既定で有効にし、`.env` はツールレジストリでも二重に拒否する。
- StaShの現行版互換性とプログラムからの出力捕捉可否が最大の不確実要素（Step 0で判定）。
- GUIスレッドとagentループ（権限確認の `input()` 前提）の競合。Step 3でツールなしから切り分ける。
- previewモデル名・仕様は予告なく変更されうる。既定は非previewの `gpt-oss-120b` とする。
- バックグラウンド停止により、マルチエージェント/DeepResearch等の長時間実行は実機で安定しない可能性がある。
