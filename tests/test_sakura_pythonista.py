"""Tests for Sakura AI Engine provider and Pythonista (iOS) compatibility.

Covers:
  - Sakura model registration, endpoint, key env var, config attributes
  - Sakura max_tokens clamping (4096-32000) and finish_reason=length warning
  - Pythonista detection (_is_pythonista), sandbox_check path validation
  - Pythonista Config paths and Ollama auto-detection skip

All HTTP is mocked — no real API calls.
"""

import json
import os
import sys
import unittest
from unittest.mock import patch

# co-vibe uses a hyphen, so standard import won't work
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import importlib

co_vibe = importlib.import_module("co-vibe")
Config = co_vibe.Config
MultiProviderClient = co_vibe.MultiProviderClient


def _make_sakura_client():
    """Client with only a Sakura key configured (env cleared for others)."""
    cfg = Config()
    cfg.max_tokens = 8192
    cfg.temperature = 0.7
    cfg.context_window = 128000
    cfg.debug = False
    cfg.anthropic_api_key = ""
    cfg.openai_api_key = ""
    cfg.groq_api_key = ""
    cfg.sakura_api_key = "test-uuid:test-secret"
    cfg.ollama_enabled = False
    env_patch = {
        "ANTHROPIC_API_KEY": "",
        "OPENAI_API_KEY": "",
        "GROQ_API_KEY": "",
        "SAKURA_API_KEY": "",
        "CO_VIBE_STRATEGY": "",
    }
    with patch.dict(os.environ, env_patch, clear=False):
        return MultiProviderClient(cfg)


# ═══════════════════════════════════════════════════════════════════════════
# 1. Sakura constants & config
# ═══════════════════════════════════════════════════════════════════════════

class TestSakuraConstants(unittest.TestCase):

    def test_sakura_models_registered(self):
        sakura = [m for m in MultiProviderClient.MODELS if m[0] == "sakura"]
        ids = {m[1] for m in sakura}
        self.assertIn("gpt-oss-120b", ids)
        self.assertIn("preview/Kimi-K2.7-Code", ids)

    def test_sakura_endpoint(self):
        self.assertEqual(MultiProviderClient.PROVIDER_ENDPOINTS["sakura"],
                         "https://api.ai.sakura.ad.jp/v1")

    def test_sakura_key_env(self):
        self.assertEqual(MultiProviderClient.PROVIDER_KEY_ENVS["sakura"],
                         "SAKURA_API_KEY")

    def test_sakura_context_sizes(self):
        self.assertEqual(Config.MODEL_CONTEXT_SIZES["gpt-oss-120b"], 131072)
        self.assertEqual(Config.MODEL_CONTEXT_SIZES["preview/Kimi-K2.7-Code"], 262144)

    def test_sakura_tier_defaults(self):
        self.assertIn("gpt-oss-120b", Config.TIER_DEFAULTS["balanced"])
        self.assertIn("preview/Kimi-K2.7-Code", Config.TIER_DEFAULTS["strong"])

    def test_model_providers_mapping(self):
        self.assertEqual(Config.MODEL_PROVIDERS["gpt-oss-120b"], "sakura")
        self.assertEqual(Config.MODEL_PROVIDERS["preview/Kimi-K2.7-Code"], "sakura")

    def test_sakura_model_name_passes_validation(self):
        """preview/Kimi-K2.7-Code must satisfy the model-name regex."""
        import re
        pat = re.compile(r"^[a-zA-Z0-9_.:\-/]+$")
        self.assertTrue(pat.match("preview/Kimi-K2.7-Code"))
        self.assertTrue(pat.match("gpt-oss-120b"))

    def test_config_defaults(self):
        cfg = Config()
        self.assertEqual(cfg.sakura_api_key, "")
        self.assertEqual(cfg.sakura_base_url, "https://api.ai.sakura.ad.jp/v1")


class TestSakuraKeyLoading(unittest.TestCase):

    def test_has_key(self):
        cfg = Config()
        cfg.sakura_api_key = "uuid:secret"
        self.assertTrue(cfg._has_key("sakura"))
        cfg.sakura_api_key = ""
        self.assertFalse(cfg._has_key("sakura"))

    def test_env_var_load(self):
        cfg = Config()
        with patch.dict(os.environ, {"SAKURA_API_KEY": "uuid:secret"}, clear=False):
            cfg._load_env()
        self.assertEqual(cfg.sakura_api_key, "uuid:secret")

    def test_client_discovers_sakura_key(self):
        cfg = Config()
        cfg.ollama_enabled = False
        env_patch = {
            "ANTHROPIC_API_KEY": "", "OPENAI_API_KEY": "", "GROQ_API_KEY": "",
            "SAKURA_API_KEY": "uuid:secret",
        }
        with patch.dict(os.environ, env_patch, clear=False):
            client = MultiProviderClient(cfg)
        self.assertIn("sakura", client._api_keys)
        self.assertEqual(client._api_keys["sakura"], "uuid:secret")
        self.assertTrue(all(m[0] == "sakura" for m in client._available_models))

    def test_short_key_rejected(self):
        cfg = Config()
        cfg.ollama_enabled = False
        env_patch = {
            "ANTHROPIC_API_KEY": "", "OPENAI_API_KEY": "", "GROQ_API_KEY": "",
            "SAKURA_API_KEY": "abc",  # len <= 5 → ignored
        }
        with patch.dict(os.environ, env_patch, clear=False):
            client = MultiProviderClient(cfg)
        self.assertNotIn("sakura", client._api_keys)


# ═══════════════════════════════════════════════════════════════════════════
# 2. Sakura request behaviour (mocked HTTP)
# ═══════════════════════════════════════════════════════════════════════════

_RESPONSE = {
    "choices": [{"message": {"role": "assistant", "content": "ok"},
                 "finish_reason": "stop"}],
    "usage": {"prompt_tokens": 10, "completion_tokens": 5},
}


class TestSakuraRequest(unittest.TestCase):

    def _chat(self, client, max_tokens=None):
        if max_tokens is not None:
            client.max_tokens = max_tokens
        captured = {}

        def fake_request(url, body, headers, stream=False):
            captured["url"] = url
            captured["body"] = json.loads(body)
            captured["headers"] = headers
            return dict(_RESPONSE)

        with patch.object(client, "_http_request", side_effect=fake_request):
            client._chat_openai_compat("sakura", "gpt-oss-120b",
                                       [{"role": "user", "content": "hi"}],
                                       None, False)
        return captured

    def test_url_and_auth_header(self):
        client = _make_sakura_client()
        cap = self._chat(client)
        self.assertEqual(cap["url"], "https://api.ai.sakura.ad.jp/v1/chat/completions")
        self.assertEqual(cap["headers"]["Authorization"], "Bearer test-uuid:test-secret")

    def test_max_tokens_clamped_up(self):
        client = _make_sakura_client()
        cap = self._chat(client, max_tokens=512)
        self.assertEqual(cap["body"]["max_tokens"], 4096)

    def test_max_tokens_clamped_down(self):
        client = _make_sakura_client()
        cap = self._chat(client, max_tokens=100000)
        self.assertEqual(cap["body"]["max_tokens"], 32000)

    def test_max_tokens_untouched_when_in_range(self):
        client = _make_sakura_client()
        cap = self._chat(client, max_tokens=8192)
        self.assertEqual(cap["body"]["max_tokens"], 8192)

    def test_non_sakura_not_clamped(self):
        """Clamping must apply to sakura only (desktop behaviour unchanged)."""
        cfg = Config()
        cfg.max_tokens = 512
        cfg.ollama_enabled = False
        cfg.anthropic_api_key = "sk-ant-test-key"
        env_patch = {"ANTHROPIC_API_KEY": "", "OPENAI_API_KEY": "",
                     "GROQ_API_KEY": "", "SAKURA_API_KEY": ""}
        with patch.dict(os.environ, env_patch, clear=False):
            client = MultiProviderClient(cfg)
        client._api_keys["groq"] = "gsk_test_key"
        with patch.object(client, "_http_request",
                          side_effect=lambda url, body, headers, stream=False:
                          (globals().setdefault("_CAP", {}).update(
                              json.loads(body)), dict(_RESPONSE))[1]) as req:
            client._chat_openai_compat("groq", "llama-3.3-70b-versatile",
                                       [{"role": "user", "content": "hi"}], None, False)
        self.assertEqual(_CAP.get("max_tokens"), 512)

    def test_warn_on_finish_reason_length_non_stream(self):
        client = _make_sakura_client()
        resp = {"choices": [{"message": {"content": ""}, "finish_reason": "length"}]}
        with patch.object(client, "_http_request", return_value=resp), \
             patch.object(client, "_warn_length_truncated") as warn:
            client._chat_openai_compat("sakura", "gpt-oss-120b",
                                       [{"role": "user", "content": "hi"}], None, False)
        warn.assert_called_once()

    def test_no_warn_on_stop(self):
        client = _make_sakura_client()
        with patch.object(client, "_http_request",
                          return_value=dict(_RESPONSE)), \
             patch.object(client, "_warn_length_truncated") as warn:
            client._chat_openai_compat("sakura", "gpt-oss-120b",
                                       [{"role": "user", "content": "hi"}], None, False)
        warn.assert_not_called()

    def test_warn_on_finish_reason_length_stream(self):
        client = _make_sakura_client()
        chunks = [
            {"choices": [{"delta": {"content": "a"}, "finish_reason": None}]},
            {"choices": [{"delta": {}, "finish_reason": "length"}]},
        ]
        with patch.object(client, "_http_request", return_value=None), \
             patch.object(client, "_iter_openai_sse", return_value=iter(chunks)), \
             patch.object(client, "_warn_length_truncated") as warn:
            out = list(client._chat_openai_compat(
                "sakura", "gpt-oss-120b",
                [{"role": "user", "content": "hi"}], None, True))
        self.assertEqual(len(out), 2)  # chunks passed through unchanged
        warn.assert_called_once()

    def test_base_url_override(self):
        cfg = Config()
        cfg.sakura_api_key = "uuid:secret"
        cfg.sakura_base_url = "https://proxy.example.com/v1"
        cfg.ollama_enabled = False
        env_patch = {"ANTHROPIC_API_KEY": "", "OPENAI_API_KEY": "",
                     "GROQ_API_KEY": "", "SAKURA_API_KEY": ""}
        with patch.dict(os.environ, env_patch, clear=False):
            client = MultiProviderClient(cfg)
        self.assertEqual(client.PROVIDER_ENDPOINTS["sakura"],
                         "https://proxy.example.com/v1")
        # class attribute untouched
        self.assertEqual(MultiProviderClient.PROVIDER_ENDPOINTS["sakura"],
                         "https://api.ai.sakura.ad.jp/v1")


# ═══════════════════════════════════════════════════════════════════════════
# 3. Pythonista detection & sandbox
# ═══════════════════════════════════════════════════════════════════════════

class TestPythonistaDetection(unittest.TestCase):

    def tearDown(self):
        co_vibe._PYTHONISTA = None
        os.environ.pop("CO_VIBE_PYTHONISTA", None)

    def test_env_forces_on(self):
        with patch.dict(os.environ, {"CO_VIBE_PYTHONISTA": "1"}):
            self.assertTrue(co_vibe._is_pythonista())

    def test_env_forces_off(self):
        with patch.dict(os.environ, {"CO_VIBE_PYTHONISTA": "0"}):
            self.assertFalse(co_vibe._is_pythonista())

    def test_auto_detect_caches(self):
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("CO_VIBE_PYTHONISTA", None)
            co_vibe._PYTHONISTA = None
            first = co_vibe._is_pythonista()
            self.assertIsInstance(first, bool)
            self.assertEqual(first, co_vibe._is_pythonista())


class TestSandboxCheck(unittest.TestCase):

    def setUp(self):
        self.tmp = os.path.join(os.path.dirname(__file__), "_sandbox_tmp")
        os.makedirs(os.path.join(self.tmp, "co-vibe-work"), exist_ok=True)
        patcher = patch.object(co_vibe, "_script_dir", return_value=self.tmp)
        patcher.start()
        self.addCleanup(patcher.stop)
        patcher2 = patch.dict(os.environ, {"CO_VIBE_PYTHONISTA": "1"})
        patcher2.start()
        self.addCleanup(patcher2.stop)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_desktop_is_passthrough(self):
        with patch.dict(os.environ, {"CO_VIBE_PYTHONISTA": "0"}):
            resolved, reason = co_vibe.sandbox_check("/any/absolute/path")
        self.assertEqual(resolved, "/any/absolute/path")
        self.assertIsNone(reason)

    def test_allows_inside_workspace(self):
        resolved, reason = co_vibe.sandbox_check("src/main.py")
        self.assertIsNone(reason)
        self.assertTrue(resolved.endswith(os.path.join("co-vibe-work", "src", "main.py"))
                        or resolved.endswith(os.path.join("co-vibe-work", "src/main.py".replace("/", os.sep))))

    def test_denies_parent_traversal(self):
        _, reason = co_vibe.sandbox_check("../../etc/passwd")
        self.assertIsNotNone(reason)
        self.assertIn("workspace", reason)

    def test_denies_absolute_outside(self):
        _, reason = co_vibe.sandbox_check("/etc/passwd")
        self.assertIsNotNone(reason)

    def test_denies_env_file(self):
        _, reason = co_vibe.sandbox_check(".env")
        self.assertIsNotNone(reason)
        self.assertIn(".env", reason)

    def test_denies_env_case_insensitive(self):
        _, reason = co_vibe.sandbox_check(".ENV")
        self.assertIsNotNone(reason)

    def test_denies_internal_data(self):
        _, reason = co_vibe.sandbox_check(".co-vibe/sessions/s1.json")
        self.assertIsNotNone(reason)
        self.assertIn(".co-vibe", reason)

    def test_denies_script_itself(self):
        script = os.path.join(self.tmp, "co-vibe.py")
        _, reason = co_vibe.sandbox_check(script)
        self.assertIsNotNone(reason)


class TestPythonistaConfigPaths(unittest.TestCase):

    def test_config_dir_under_workspace(self):
        with patch.dict(os.environ, {"CO_VIBE_PYTHONISTA": "1"}):
            co_vibe._PYTHONISTA = None
            cfg = Config()
        self.assertTrue(cfg.config_dir.endswith(os.path.join("co-vibe-work", ".co-vibe"))
                        or cfg.config_dir.endswith(os.path.join("co-vibe-work", ".co-vibe")))

    def test_ollama_detection_skipped(self):
        with patch.dict(os.environ, {"CO_VIBE_PYTHONISTA": "1"}):
            cfg = Config()
            result = cfg._detect_ollama()
        self.assertFalse(result)
        self.assertFalse(cfg.ollama_enabled)
        self.assertEqual(cfg._ollama_models, [])


if __name__ == "__main__":
    unittest.main()
