"""
Kiểm thử xoay nhiều API key Groq để chạy nhanh và tránh giới hạn TPM/phút:
- tự gom GROQ_API_KEY, GROQ_API_KEY_2..N (và GROQ_API_KEYS), sắp theo số, không lẫn key nhà cung cấp khác;
- xoay vòng LRU / round-robin đều qua từng key, không ngủ thừa 1,2 s khi nhiều key;
- đọc header x-ratelimit-remaining-tokens / x-ratelimit-reset-tokens để chủ động cho riêng key sắp cạn nghỉ;
- gặp 429 → chỉ cho riêng key đó nghỉ và nhảy ngay (0 s) sang key rảnh khác;
- gặp 401/403 → vô hiệu hóa key hỏng và chạy tiếp trên các key còn lại;
- gặp 413 trên nhiều key → báo lỗi rõ thay vì thử lãng phí hết pool;
- chọn danh sách key con qua --key-var "GROQ_API_KEY,GROQ_API_KEY_2" cho chạy nhiều cửa sổ.
"""

import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

import src.evaluation.real_llm_client as rlc

GROQ = "https://api.groq.com/openai/v1"
CEREBRAS = "https://api.cerebras.ai/v1"


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps = []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, s: float) -> None:
        self.sleeps.append(s)
        self.now += s


def _make_err(msg: str, status_code: int = 429, headers=None) -> Exception:
    exc = Exception(msg)
    exc.status_code = status_code
    exc.response = SimpleNamespace(status_code=status_code, headers=headers or {})
    return exc


def _make_raw_response(content: str, headers=None, total_tokens: int = 1000):
    parsed = SimpleNamespace(
        choices=[
            SimpleNamespace(
                finish_reason="stop", message=SimpleNamespace(content=content)
            )
        ],
        usage=SimpleNamespace(total_tokens=total_tokens),
    )
    return SimpleNamespace(headers=headers or {}, parse=lambda: parsed)


def _pooled_client(handlers_by_name, min_interval: float = 0.0):
    """Tạo RealLLMClient với N slot giả lập (mỗi slot có handler riêng)."""
    names = list(handlers_by_name.keys())
    with mock.patch.object(
        rlc, "_resolve_api_keys", return_value=[(n, f"gsk_{n}") for n in names]
    ):
        client = rlc.RealLLMClient(
            base_url=GROQ,
            model_name="openai/gpt-oss-120b",
            cache_file=Path(tempfile.mkdtemp()) / "cache.json",
            min_interval=min_interval,
        )
    history = []
    for slot in client._slots:
        handler = handlers_by_name[slot.name]

        def make_create(slot_name, fn):
            def create(**kw):
                history.append(slot_name)
                return fn(kw)

            return create

        fn = make_create(slot.name, handler)
        slot.client = SimpleNamespace(
            chat=SimpleNamespace(
                completions=SimpleNamespace(
                    with_raw_response=SimpleNamespace(create=fn),
                    create=lambda _fn=fn, **kw: _fn(**kw).parse(),
                )
            )
        )
    client.client = client._slots[0].client
    return client, history


class TestKeyDiscovery(unittest.TestCase):
    def _resolve_keys(self, env_text: str, base_url: str = GROQ, key_var=None):
        tmp = Path(tempfile.mkdtemp())
        (tmp / ".env").write_text(env_text, encoding="utf-8")
        clean = {k: v for k, v in os.environ.items() if "API_KEY" not in k}
        with (
            mock.patch.object(rlc, "PROJECT_ROOT", tmp),
            mock.patch.object(Path, "home", return_value=tmp),
            mock.patch.dict(os.environ, clean, clear=True),
            mock.patch.object(rlc, "load_dotenv", lambda **_: False),
        ):
            return rlc._resolve_api_keys(base_url=base_url, key_var=key_var)

    def test_discovers_all_numbered_groq_keys_in_numeric_order(self) -> None:
        env = (
            "GROQ_API_KEY=gsk_01\n"
            "GROQ_API_KEY_10=gsk_10\n"
            "GROQ_API_KEY_2=gsk_02\n"
            "GROQ_API_KEY_3=gsk_03\n"
            "OPENAI_API_KEY=sk_other\n"
            "CEREBRAS_API_KEY=csk_other\n"
        )
        pairs = self._resolve_keys(env, GROQ, key_var="ALL")
        self.assertEqual(
            pairs,
            [
                ("GROQ_API_KEY", "gsk_01"),
                ("GROQ_API_KEY_2", "gsk_02"),
                ("GROQ_API_KEY_3", "gsk_03"),
                ("GROQ_API_KEY_10", "gsk_10"),
            ],
        )

    def test_comma_separated_subset_and_provider_isolation(self) -> None:
        env = "GROQ_API_KEY=gsk_1\nGROQ_API_KEY_2=gsk_2\nGROQ_API_KEY_3=gsk_3\n"
        pairs = self._resolve_keys(env, GROQ, key_var="GROQ_API_KEY_2,GROQ_API_KEY_3")
        self.assertEqual(
            pairs, [("GROQ_API_KEY_2", "gsk_2"), ("GROQ_API_KEY_3", "gsk_3")]
        )
        with self.assertRaises(ValueError):
            self._resolve_keys(env, CEREBRAS, key_var="GROQ_API_KEY,GROQ_API_KEY_2")

    def test_single_pinned_key_var_does_not_pull_pool(self) -> None:
        env = "GROQ_API_KEY=gsk_1\nGROQ_API_KEY_2=gsk_2\nGROQ_API_KEY_3=gsk_3\n"
        pairs = self._resolve_keys(env, GROQ, key_var="GROQ_API_KEY_2")
        self.assertEqual(pairs, [("GROQ_API_KEY_2", "gsk_2")])

    def test_parse_reset_duration(self) -> None:
        self.assertAlmostEqual(rlc._parse_reset_duration("6s"), 6.0)
        self.assertAlmostEqual(rlc._parse_reset_duration("500ms"), 0.5)
        self.assertAlmostEqual(rlc._parse_reset_duration("1m12.5s"), 72.5)
        self.assertAlmostEqual(rlc._parse_reset_duration("2h1m3s"), 7263.0)


class TestSmartKeyRotation(unittest.TestCase):
    def test_round_robin_across_keys_without_sleep(self) -> None:
        clock = FakeClock()
        with mock.patch.object(rlc, "time", clock):
            client, history = _pooled_client(
                {
                    "K1": lambda kw: _make_raw_response('{"k": 1}'),
                    "K2": lambda kw: _make_raw_response('{"k": 2}'),
                    "K3": lambda kw: _make_raw_response('{"k": 3}'),
                }
            )
            for i in range(6):
                client.chat_json([{"role": "user", "content": f"q{i}"}])
        self.assertEqual(history, ["K1", "K2", "K3", "K1", "K2", "K3"])
        self.assertEqual(clock.sleeps, [])  # nhiều key: không ngủ thừa 1,2 s

    def test_instant_failover_on_429_without_waiting(self) -> None:
        clock = FakeClock()

        def fail_429(kw):
            raise _make_err(
                "Rate limit reached. Please try again in 15s.",
                429,
                {"retry-after": "15"},
            )

        with mock.patch.object(rlc, "time", clock):
            client, history = _pooled_client(
                {
                    "K1": fail_429,
                    "K2": lambda kw: _make_raw_response('{"ok": 2}'),
                    "K3": lambda kw: _make_raw_response('{"ok": 3}'),
                }
            )
            r1 = client.chat_json([{"role": "user", "content": "q1"}])
            r2 = client.chat_json([{"role": "user", "content": "q2"}])
        self.assertEqual(r1, '{"ok": 2}')
        self.assertEqual(r2, '{"ok": 3}')
        self.assertEqual(history, ["K1", "K2", "K3"])
        self.assertEqual(
            clock.sleeps, []
        )  # K1 dính 429 → nhảy sang K2 ngay lập tức (0 s chờ)

    def test_proactive_tpm_header_cooldown_avoids_429(self) -> None:
        clock = FakeClock()
        with mock.patch.object(rlc, "time", clock):
            client, history = _pooled_client(
                {
                    "K1": lambda kw: _make_raw_response(
                        '{"ok": 1}',
                        headers={
                            "x-ratelimit-limit-tokens": "8000",
                            "x-ratelimit-remaining-tokens": "500",
                            "x-ratelimit-reset-tokens": "30s",
                        },
                        total_tokens=4000,
                    ),
                    "K2": lambda kw: _make_raw_response(
                        '{"ok": 2}',
                        headers={
                            "x-ratelimit-limit-tokens": "8000",
                            "x-ratelimit-remaining-tokens": "6500",
                            "x-ratelimit-reset-tokens": "5s",
                        },
                        total_tokens=1500,
                    ),
                }
            )
            client.chat_json(
                [{"role": "user", "content": "q1"}]
            )  # dùng K1, K1 tự nghỉ 30.5s
            client.chat_json([{"role": "user", "content": "q2"}])  # dùng K2
            client.chat_json(
                [{"role": "user", "content": "q3"}]
            )  # K1 vẫn đang nghỉ → dùng tiếp K2, 0s chờ!
        self.assertEqual(history, ["K1", "K2", "K2"])
        self.assertEqual(clock.sleeps, [])

    def test_401_disables_bad_key_and_continues(self) -> None:
        clock = FakeClock()

        def bad_key(kw):
            raise _make_err("Invalid API Key", 401)

        def restricted_key(kw):
            raise _make_err("Error code: 400 - Organization has been restricted.", 400)

        with (
            mock.patch.object(rlc, "time", clock),
            mock.patch.object(rlc.sys, "stderr"),
        ):
            client, history = _pooled_client(
                {
                    "K1": bad_key,
                    "K2": restricted_key,
                    "K3": lambda kw: _make_raw_response('{"ok": 3}'),
                }
            )
            self.assertEqual(
                client.chat_json([{"role": "user", "content": "q1"}]), '{"ok": 3}'
            )
            self.assertEqual(
                client.chat_json([{"role": "user", "content": "q2"}]), '{"ok": 3}'
            )
        self.assertEqual(history, ["K1", "K2", "K3", "K3"])
        self.assertTrue(client.pool_stats()["K1"]["disabled"])
        self.assertTrue(client.pool_stats()["K2"]["disabled"])

    def test_413_fails_fast_instead_of_looping_whole_pool(self) -> None:
        clock = FakeClock()

        def too_large(kw):
            raise _make_err("Request too large for model on tokens per minute", 413)

        with mock.patch.object(rlc, "time", clock):
            client, history = _pooled_client({f"K{i}": too_large for i in range(1, 6)})
            with self.assertRaisesRegex(rlc.LLMCallError, "413"):
                client.chat_json([{"role": "user", "content": "huge"}])
        self.assertEqual(len(history), 2)

    def test_all_keys_cooling_down_sleeps_only_minimum_remaining(self) -> None:
        clock = FakeClock()
        calls = {"K1": 0, "K2": 0}

        def k1(kw):
            calls["K1"] += 1
            if calls["K1"] == 1:
                raise _make_err("429", 429, {"retry-after": "5"})
            return _make_raw_response('{"recovered": 1}')

        def k2(kw):
            calls["K2"] += 1
            if calls["K2"] == 1:
                raise _make_err("429", 429, {"retry-after": "20"})
            return _make_raw_response('{"recovered": 2}')

        with mock.patch.object(rlc, "time", clock):
            client, history = _pooled_client({"K1": k1, "K2": k2})
            res = client.chat_json([{"role": "user", "content": "q"}])
        self.assertEqual(res, '{"recovered": 1}')
        self.assertEqual(history, ["K1", "K2", "K1"])
        # Chỉ ngủ đúng 6s (5 + 1) cho K1 thay vì 21s cho K2
        self.assertEqual(clock.sleeps, [6.0])


if __name__ == "__main__":
    unittest.main()
