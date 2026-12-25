#!/usr/bin/env python3
"""Pythonista 実機プローブ（Step 0）。

Pythonista でこのスクリプトを実行し、表示される結果を
tasks/pythonista-sakura-port.md の Step 0 にメモすること。
APIキー・トークンは一切使わない。ネットワークも使わない。

配置: co-vibe.py と同じフォルダ（または pythonista/ 配下）で実行。
"""

import importlib
import os
import sys


def _report(name, fn):
    """Run fn() and print PASS/FAIL result without crashing the probe."""
    try:
        result = fn()
        print(f"[ OK ] {name}: {result}")
    except Exception as e:  # noqa: BLE001 — probe must report, not raise
        print(f"[FAIL] {name}: {type(e).__name__}: {e}")


def main():
    print(f"Python {sys.version}")
    print("-" * 60)

    # 1. ui モジュールのインポート可否（Keychain は使わない）
    _report("import ui", lambda: importlib.import_module("ui"))

    # 2. StaSh のインポート可否と実行 API
    def _stash_probe():
        stash = importlib.import_module("stash")
        api = [n for n in ("execute", "run_command", "run", "get_session")
               if hasattr(stash, n)]
        return f"import OK, candidate APIs: {api or 'none found'}"

    _report("import stash", _stash_probe)

    # 3. StaSh コマンド実行＋出力捕捉（対応コマンド一覧もメモする）
    def _stash_exec_probe():
        # Step 0 の結果に応じて stash の実行 API を差し替えること
        import stash
        out = []

        def _capture(s):
            out.append(s)

        # 一般的な試行: 出力をコールバック/ファイルにリダイレクト
        stash.execute("echo hello")  # AttributeError なら実行 API 名が違う
        return f"execute('echo hello') out={out!r}"

    _report("stash command exec (echo)", _stash_exec_probe)

    # 4. signal / isatty / expanduser の実挙動
    import signal

    def _signal_probe():
        try:
            signal.signal(signal.SIGINT, signal.default_int_handler)
            return "signal.signal(SIGINT) OK"
        except Exception as e:
            return f"signal.signal raises {type(e).__name__}: {e}"

    _report("signal.signal", _signal_probe)
    _report("sys.stdout.isatty()", lambda: sys.stdout.isatty())
    _report("sys.stdin.isatty()", lambda: sys.stdin.isatty())
    _report('os.path.expanduser("~")', lambda: os.path.expanduser("~"))

    # 5. スクリプトフォルダへの co-vibe-work/ 作成と realpath 解決
    def _workspace_probe():
        script_dir = os.path.dirname(os.path.abspath(__file__))
        ws = os.path.join(script_dir, "co-vibe-work")
        os.makedirs(ws, exist_ok=True)
        real = os.path.realpath(ws)
        traversal = os.path.realpath(os.path.join(ws, "..", "..", "etc"))
        return (f"created={os.path.isdir(ws)}, "
                f"realpath={real}, traversal->{traversal}")

    _report("co-vibe-work creation", _workspace_probe)

    # 6. subprocess の可否（iOS では PermissionError が想定）
    def _subprocess_probe():
        import subprocess
        r = subprocess.run(["echo", "hi"], capture_output=True, timeout=5)
        return f"subprocess works (rc={r.returncode})"

    _report("subprocess.run", _subprocess_probe)

    # 7. threading と @ui.in_background の画面更新
    def _thread_probe():
        import threading
        import ui
        result = {}

        def worker():
            result["value"] = threading.current_thread().name

        @ui.in_background
        def bg():
            t = threading.Thread(target=worker)
            t.start()
            t.join()

        t = threading.Thread(target=bg)
        t.start()
        t.join()
        return f"in_background thread OK: {result}"

    _report("@ui.in_background thread", _thread_probe)

    print("-" * 60)
    print("プローブ完了。上記出力を tasks/pythonista-sakura-port.md の Step 0 に反映してください。")


if __name__ == "__main__":
    main()
