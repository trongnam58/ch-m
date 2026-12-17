"""Shared JSON LLM transport, credentials, retries, multi-key rotation and response cache."""

import hashlib
import json
import os
import re
import sys
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

try:
    from dotenv import load_dotenv
except ImportError:

    def load_dotenv(*args: Any, **kwargs: Any) -> bool:
        return False


KNOWN_KEY_VARS = ("GROQ_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "API_KEY")
# Máy chủ có key riêng: CHỈ nhận biến của chính nó, để không bao giờ gửi key nhà cung cấp khác ra ngoài.
PROVIDER_KEY_VARS = {
    "api.cerebras.ai": ("CEREBRAS_API_KEY",),
    "api.groq.com": ("GROQ_API_KEY",),
    "api.openai.com": ("OPENAI_API_KEY",),
    "generativelanguage.googleapis.com": ("GEMINI_API_KEY",),
}
RATE_LIMIT_FALLBACK_STEP_S = (
    10.0  # 429 không kèm thời gian chờ: 10, 20, ..., 60 s (token bucket hồi dần)
)
RETRY_AFTER_CAP_S = 120.0
DAILY_LIMIT_COOLDOWN_S = (
    1800.0  # 30 phút cho key hết hạn mức ngày (TPD/RPD) để nhường các key còn lại
)
PROACTIVE_TOKEN_RESERVE = (
    2000  # ngưỡng tối thiểu token còn lại trước khi chủ động cho key nghỉ ngắn
)
CACHE_REPLACE_RETRIES = 8  # file cache bị khoá tạm (OneDrive / phần mềm diệt virus): chờ 0,25 → 2 s, tổng ~9 s
CACHE_REPLACE_WAIT_S = 0.25


def _parse_reset_duration(raw: str | None) -> float:
    """Đổi chuỗi thời gian hồi hạn mức (VD '6s', '520ms', '1m12.5s', '12.3') sang số giây."""
    if not raw:
        return 0.0
    text = str(raw).strip().lower()
    try:
        val = float(text)
        return max(0.0, val)
    except ValueError:
        pass
    total = 0.0
    matched = False
    for amount, unit in re.findall(r"([\d\.]+)\s*(ms|h|m|s)", text):
        matched = True
        v = float(amount)
        if unit == "ms":
            total += v / 1000.0
        elif unit == "s":
            total += v
        elif unit == "m":
            total += v * 60.0
        elif unit == "h":
            total += v * 3600.0
    return max(0.0, total) if matched else 0.0


def rate_limit_wait(exc: Exception, retry_i: int) -> float:
    """
    Số giây chờ sau lỗi 429: header Retry-After (chuẩn HTTP) → câu 'try again in Xs' (kiểu Groq) →
    tăng dần 10, 20, ..., 60 s (kiểu Cerebras: hạn mức hồi liên tục, thông báo không ghi thời gian chờ).
    """
    headers = getattr(getattr(exc, "response", None), "headers", None) or {}
    try:
        retry_after = float(headers.get("retry-after", ""))
        if retry_after > 0:
            return min(retry_after, RETRY_AFTER_CAP_S) + 1.0
    except (TypeError, ValueError):
        pass
    msg = str(exc).lower()
    wait_match = re.search(
        r"try again in ([\d\.]+(?:ms|h|m|s)(?:[\d\.]+(?:ms|m|s))?)", msg
    )
    if wait_match:
        parsed = _parse_reset_duration(wait_match.group(1))
        if parsed > 0:
            return min(parsed, RETRY_AFTER_CAP_S) + 1.5
    return RATE_LIMIT_FALLBACK_STEP_S * (retry_i + 1)


def _is_rate_limit_error(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None) or getattr(
        getattr(exc, "response", None), "status_code", None
    )
    if status == 429:
        return True
    err_str = str(exc).lower()
    return any(
        tok in err_str
        for tok in (
            "rate limit",
            "rate_limit",
            "429",
            "tpm",
            "rpm",
            "tokens per minute",
            "requests per minute",
            "tokens per day",
            "requests per day",
        )
    )


def _is_daily_limit_error(exc: Exception) -> bool:
    err_str = str(exc).lower()
    if any(tok in err_str for tok in ("per day", "daily", "tpd", "rpd")):
        return True
    headers = getattr(getattr(exc, "response", None), "headers", None) or {}
    try:
        if float(headers.get("retry-after", "0")) >= 600:
            return True
    except (TypeError, ValueError):
        pass
    return False


def _is_auth_error(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None) or getattr(
        getattr(exc, "response", None), "status_code", None
    )
    if status in (401, 403):
        return True
    err_str = str(exc).lower()
    return any(
        tok in err_str
        for tok in (
            "invalid api key",
            "invalid_api_key",
            "organization_restricted",
            "organization has been restricted",
            "account deactivated",
            "account suspended",
            "unauthorized",
        )
    )


def _is_payload_too_large_error(exc: Exception) -> bool:
    status = getattr(exc, "status_code", None) or getattr(
        getattr(exc, "response", None), "status_code", None
    )
    if status == 413:
        return True
    err_str = str(exc).lower()
    return "request too large" in err_str or "payload too large" in err_str


class LLMCallError(RuntimeError):
    """Lỗi hạ tầng khi gọi LLM (mạng, hạn mức, máy chủ) — không phải câu trả lời sai của mô hình. Không cache."""


class TruncatedResponseError(LLMCallError):
    """Câu trả lời bị cắt vì chạm max_completion_tokens (finish_reason = 'length') — lỗi NGÂN SÁCH của lần gọi, không
    phải câu trả lời của mô hình: không cache, không thử lại cùng tham số (sẽ bị cắt y như vậy)."""


PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def key_vars_for(base_url: str | None, key_var: str | None = None) -> tuple:
    """
    Tên biến key được phép dùng cho máy chủ `base_url` (mặc định: các biến cũ, kiểu Groq/OpenAI).
    `key_var` chọn MỘT key cụ thể (VD CEREBRAS_API_KEY_2) hoặc DANH SÁCH cách nhau bởi dấu phẩy
    (VD GROQ_API_KEY,GROQ_API_KEY_2,GROQ_API_KEY_3); mọi tên phải bắt đầu bằng biến của chính máy chủ đó,
    nên không thể trỏ nhầm sang key nhà cung cấp khác.
    """
    if base_url:
        parsed = urlsplit(base_url)
        allowed = (
            PROVIDER_KEY_VARS.get(parsed.hostname, ())
            if parsed.scheme == "https"
            else ()
        )
        if not allowed:
            raise ValueError("Custom endpoints require an explicit api_key.")
    else:
        allowed = KNOWN_KEY_VARS
    if key_var is None:
        return allowed
    parts = [p.strip() for p in key_var.split(",")] if "," in key_var else [key_var]
    if not parts or any(not p for p in parts):
        raise ValueError(f"key_var {key_var!r} không hợp lệ cho {base_url}.")
    for part in parts:
        if not any(
            re.fullmatch(re.escape(name) + r"(?:_[0-9]+)?", part) for name in allowed
        ):
            raise ValueError(
                f"key_var {key_var!r} không dùng được cho {base_url}; tên phải bắt đầu bằng "
                f"{' / '.join(allowed)} (VD {allowed[0]}_2)."
            )
    return tuple(parts)


def _read_env_pairs(env_file: Path) -> dict[str, str]:
    """Đọc các cặp KEY=VALUE từ file .env mà không sửa os.environ."""
    pairs: dict[str, str] = {}
    if not env_file.exists():
        return pairs
    try:
        lines = env_file.read_text(encoding="utf-8").splitlines()
    except OSError:
        return pairs
    for line in lines:
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        name, v = s.split("=", 1)
        name = name.strip().removeprefix("export ").strip()
        v = v.strip().strip('"').strip("'")
        if name and v:
            pairs[name] = v
    return pairs


def _resolve_api_key(
    explicit_key: str | None = None,
    base_url: str | None = None,
    key_var: str | None = None,
) -> str | None:
    """Tự động nạp biến môi trường từ .env ở thư mục gốc dự án hoặc ~/.env (không in giá trị khóa)."""
    if explicit_key:
        return explicit_key
    key_vars = key_vars_for(base_url, key_var)
    plain_line_ok = (
        key_vars == KNOWN_KEY_VARS
    )  # dòng trơn 'gsk_...' chỉ hợp lệ cho máy chủ mặc định
    project_env = PROJECT_ROOT / ".env"
    home_env = Path.home() / ".env"
    if project_env.exists():
        load_dotenv(dotenv_path=project_env, override=True)
    if home_env.exists():
        load_dotenv(dotenv_path=home_env, override=False)

    for var_name in key_vars:
        val = os.environ.get(var_name)
        if val and val.strip():
            return val.strip().strip('"').strip("'")

    # F-KEY (kiểm toán 2026-11-09): trước đây lấy GIÁ TRỊ ĐẦU TIÊN dạng X=Y bất kỳ (VD NEO4J_PASSWORD) làm API key
    # và gửi ra máy chủ LLM. Giờ chỉ nhận tên biến key đã biết, hoặc một dòng trơn trông như key Groq/OpenAI.
    for env_file in (project_env, home_env):
        if not env_file.exists():
            continue
        try:
            lines = env_file.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for line in lines:
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            if "=" in s:
                name, v = s.split("=", 1)
                v = v.strip().strip('"').strip("'")
                if name.strip().removeprefix("export ").strip() in key_vars and v:
                    return v
            elif plain_line_ok and s.strip('"').strip("'").startswith(("gsk_", "sk-")):
                return s.strip('"').strip("'")
    return None


def _collect_env_map() -> dict[str, str]:
    """Gộp biến môi trường (ưu tiên .env dự án → os.environ → ~/.env) để tìm nhóm key cùng tiền tố."""
    merged: dict[str, str] = {}
    merged.update(_read_env_pairs(Path.home() / ".env"))
    for k, v in os.environ.items():
        if v and v.strip():
            merged[k] = v.strip().strip('"').strip("'")
    merged.update(_read_env_pairs(PROJECT_ROOT / ".env"))
    return merged


def _discover_pool_for_prefix(
    prefix: str, env_map: dict[str, str]
) -> list[tuple[str, str]]:
    """Tìm mọi key cùng tiền tố: PREFIX, PREFIX_1..PREFIX_N (sắp theo số), và PREFIXS (phân tách dấu phẩy)."""
    found: list[tuple[tuple[int, int, str], str, str]] = []
    if env_map.get(prefix):
        found.append(((0, 0, prefix), prefix, env_map[prefix]))
    numbered_re = re.compile(rf"^{re.escape(prefix)}_(\d+)$")
    for name, val in env_map.items():
        if not val:
            continue
        m = numbered_re.match(name)
        if m:
            found.append(((1, int(m.group(1)), name), name, val))
    plural = f"{prefix}S"
    if env_map.get(plural):
        for idx, raw in enumerate(re.split(r"[\s,;]+", env_map[plural]), start=1):
            k = raw.strip().strip('"').strip("'")
            if k:
                found.append(((2, idx, f"{plural}[{idx}]"), f"{plural}[{idx}]", k))
    found.sort(key=lambda item: item[0])
    deduped: list[tuple[str, str]] = []
    seen_vals = set()
    for _, name, val in found:
        if val not in seen_vals:
            seen_vals.add(val)
            deduped.append((name, val))
    return deduped


def _resolve_api_keys(
    explicit_key: str | Sequence[str] | None = None,
    base_url: str | None = None,
    key_var: str | None = None,
) -> list[tuple[str, str]]:
    """
    Trả danh sách (tên_biến, giá_trị_key) để xoay vòng:
    - `explicit_key` là chuỗi / danh sách: dùng trực tiếp.
    - `key_var` là danh sách cách nhau bởi dấu phẩy ('GROQ_API_KEY,GROQ_API_KEY_2'): xoay đúng các key đó.
    - `key_var` là một tên cụ thể ('GROQ_API_KEY_2'): ghim đúng 1 key đó (không tự kéo thêm key khác).
    - `key_var` là 'ALL': tự động gom mọi key cùng tiền tố (GROQ_API_KEY, GROQ_API_KEY_2..N, GROQ_API_KEYS).
    """
    if explicit_key is not None:
        if isinstance(explicit_key, str):
            parts = [p.strip() for p in explicit_key.split(",") if p.strip()]
            return [
                (f"EXPLICIT_{i + 1}" if len(parts) > 1 else "EXPLICIT", p)
                for i, p in enumerate(parts)
            ]
        return [
            (f"EXPLICIT_{i + 1}", str(k).strip())
            for i, k in enumerate(explicit_key)
            if str(k).strip()
        ]

    if key_var is not None and key_var.upper() != "ALL":
        if "," in key_var:
            names = key_vars_for(base_url, key_var)
            # Nạp .env qua _resolve_api_key cho từng biến để giữ đúng quy tắc ưu tiên
            resolved: list[tuple[str, str]] = []
            seen = set()
            missing: list[str] = []
            for name in names:
                val = _resolve_api_key(None, base_url, name)
                if not val:
                    missing.append(name)
                elif val not in seen:
                    seen.add(val)
                    resolved.append((name, val))
            if missing:
                raise ValueError(
                    f"Thiếu key trong .env / môi trường: {', '.join(missing)}"
                )
            return resolved
        single = _resolve_api_key(None, base_url, key_var)
        return [(key_var, single)] if single else []

    # key_var=None keeps the existing single credential. Pools are explicit.
    primary = _resolve_api_key(None, base_url, None)
    allowed = key_vars_for(base_url, None)
    if key_var is None:
        return [(allowed[0], primary)] if primary else []
    env_map = _collect_env_map()

    if primary is None:
        # Cho phép cấu hình chỉ bằng GROQ_API_KEYS (hoặc GROQ_API_KEY_1..N không có GROQ_API_KEY)
        for prefix in allowed:
            pool = _discover_pool_for_prefix(prefix, env_map)
            if pool:
                return pool
        return []

    # Nếu _resolve_api_key bị mock trong test (trả giá trị không nằm trong .env/os.environ), giữ nguyên 1 key đó.
    for prefix in allowed:
        pool = _discover_pool_for_prefix(prefix, env_map)
        if any(val == primary for _, val in pool):
            # Đặt key chính lên đầu, giữ nguyên thứ tự số cho các key còn lại
            ordered = [item for item in pool if item[1] == primary] + [
                item for item in pool if item[1] != primary
            ]
            return ordered
    return [(allowed[0], primary)]


@dataclass
class _KeySlot:
    """Trạng thái riêng của từng API key trong vòng xoay (tên biến, không bao giờ in giá trị bí mật)."""

    name: str
    client: Any
    last_used_at: float = -1e9
    cooldown_until: float = 0.0
    in_flight: int = 0
    disabled: bool = False
    uses: int = 0
    rate_limits: int = 0
    remaining_tokens: int | None = None
    limit_tokens: int | None = None


class RealLLMClient:
    """
    Client kết nối LLM thực tế (Groq `openai/gpt-oss-120b`, Cerebras, OpenAI, Gemini OpenAI-compatible, hoặc Ollama)
    với cơ chế lưu Disk Cache (`real_llm_cache.json`) ở `temperature = 0.0` và tự động xoay nhiều API key
    để tối đa tốc độ và tránh chạm hạn mức token/phút (TPM).
    """

    def __init__(
        self,
        api_key: str | Sequence[str] | None = None,
        base_url: str = "https://api.groq.com/openai/v1",
        model_name: str = "openai/gpt-oss-120b",
        cache_file: str | Path = "real_llm_cache.json",
        min_interval: float = 0.0,
        key_var: str | None = None,
        max_completion_tokens: int | None = None,
    ) -> None:
        resolved_pairs = _resolve_api_keys(api_key, base_url, key_var)
        if not resolved_pairs:
            raise ValueError(
                f"Missing API key for {base_url}! "
                f"Please set {' / '.join(key_vars_for(base_url, None if key_var == 'ALL' else key_var))} in .env."
            )
        self.key_var = key_var  # chỉ TÊN biến (ghi vào kết quả để biết cấu hình chạy bằng key nào), không bao giờ giá trị
        self.key_names: list[str] = [name for name, _ in resolved_pairs]
        if min_interval < 0:
            raise ValueError("min_interval must be >= 0")
        self.min_interval = float(
            min_interval
        )  # giây tối thiểu giữa hai lần gọi trên CÙNG một key
        self._last_request_at: float | None = None
        # Giới hạn độ dài câu trả lời gửi kèm request (2026-11-21). Cerebras tính độ dài trả lời MẶC ĐỊNH (~20k token)
        # vào hạn mức token / phút → prompt ~10k token (vòng sửa thứ 4–5) luôn bị 429 dù chờ bao lâu. None = không
        # gửi (như trước). Không vào khoá cache: câu trả lời đã cache không đổi.
        if max_completion_tokens is not None and max_completion_tokens <= 0:
            raise ValueError("max_completion_tokens must be > 0")
        self.max_completion_tokens = max_completion_tokens

        from openai import OpenAI

        # Khi có nhiều key: đặt max_retries=0 ở SDK để 429 trả về NGAY lập tức và client xoay sang key rảnh khác (0s chờ).
        sdk_kwargs: dict[str, Any] = (
            {"max_retries": 0} if len(resolved_pairs) > 1 else {}
        )
        self._slots: list[_KeySlot] = [
            _KeySlot(
                name=name, client=OpenAI(api_key=val, base_url=base_url, **sdk_kwargs)
            )
            for name, val in resolved_pairs
        ]
        self.client = self._slots[0].client
        self._pool_lock = threading.Lock()
        self._cache_lock = threading.Lock()
        self.model_name = model_name
        self.base_url = base_url
        self.cache_path = Path(cache_file)
        if not self.cache_path.is_absolute():
            self.cache_path = PROJECT_ROOT / self.cache_path
        self.cache: dict[str, str] = self._load_cache()

    @property
    def pool_size(self) -> int:
        return len(self._slots)

    def pool_stats(self) -> dict[str, dict[str, Any]]:
        """Thống kê sử dụng từng biến key (chỉ tên biến, không có giá trị key)."""
        with self._pool_lock:
            return {
                s.name: {
                    "uses": s.uses,
                    "rate_limits": s.rate_limits,
                    "disabled": s.disabled,
                    "remaining_tokens": s.remaining_tokens,
                }
                for s in self._slots
            }

    def _read_disk_cache(self) -> dict[str, str]:
        with open(self.cache_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _load_cache(self) -> dict[str, str]:
        """File hỏng (VD ghi dở) → đổi tên giữ lại + cảnh báo, rồi bắt đầu rỗng — trước đây im lặng trả {} và lần
        ghi sau xoá trắng cache (rà soát lõi 2026-11-18 H3)."""
        if not self.cache_path.exists():
            return {}
        try:
            return self._read_disk_cache()
        except (json.JSONDecodeError, UnicodeDecodeError):
            backup = self.cache_path.with_name(
                f"{self.cache_path.stem}.corrupt-{int(time.time())}.json"
            )
            os.replace(self.cache_path, backup)
            sys.stderr.write(
                f"CẢNH BÁO: cache LLM hỏng, đã giữ lại ở {backup}; bắt đầu cache rỗng.\n"
            )
            return {}

    def _save_cache(self) -> None:
        """Gộp với cache trên đĩa (tiến trình khác có thể vừa ghi) rồi ghi nguyên tử (file tạm + os.replace)."""
        with self._cache_lock:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            if self.cache_path.exists():
                try:
                    self.cache = {**self._read_disk_cache(), **self.cache}
                except (json.JSONDecodeError, UnicodeDecodeError):
                    pass  # file trên đĩa hỏng: ghi đè bằng bản trong bộ nhớ (bản hỏng đã được giữ lúc nạp nếu có)
            tmp = self.cache_path.with_name(
                f"{self.cache_path.name}.{os.getpid()}.{threading.get_ident()}.tmp"
            )
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.cache, f, indent=2, ensure_ascii=False)
            # Windows + OneDrive (2026-11-20): trình đồng bộ giữ khoá file vài trăm ms → os.replace báo 'Access is denied'
            # và khoản đang chạy bị đánh ERROR dù LLM đã trả lời. Thử lại; vẫn khoá thì CẢNH BÁO, giữ cache trong bộ nhớ
            # (lần lưu sau ghi đủ) thay vì làm hỏng khoản — kết quả sinh luật không phụ thuộc việc ghi cache thành công.
            for attempt in range(CACHE_REPLACE_RETRIES):
                try:
                    os.replace(tmp, self.cache_path)
                    return
                except PermissionError:
                    time.sleep(CACHE_REPLACE_WAIT_S * (attempt + 1))
            sys.stderr.write(
                f"CẢNH BÁO: không ghi được {self.cache_path.name} (file đang bị khoá, VD OneDrive đồng bộ); "
                "cache giữ trong bộ nhớ và sẽ được ghi ở lần lưu sau.\n"
            )

    def _throttle(self) -> None:
        """Đảm bảo hai lần gọi API cách nhau ít nhất `min_interval` giây (chế độ 1 key)."""
        if self.min_interval and self._last_request_at is not None:
            wait = self.min_interval - (time.monotonic() - self._last_request_at)
            if wait > 0:
                time.sleep(wait)
        self._last_request_at = time.monotonic()

    def _slot_ready_at(self, slot: _KeySlot) -> float:
        ready = slot.cooldown_until
        if self.min_interval and slot.last_used_at > -1e8:
            ready = max(ready, slot.last_used_at + self.min_interval)
        return ready

    def _acquire_slot(self, exclude: set | None = None) -> _KeySlot:
        """
        Chọn key tối ưu nhất trong vòng xoay (thread-safe):
        1. Ưu tiên key đang rảnh (`in_flight == 0`) và đã qua cooldown (`ready_at <= now`),
           chọn key lâu nhất chưa được dùng (LRU / xoay vòng đều để mỗi key có tối đa thời gian hồi TPM).
        2. Nếu mọi key rảnh đều đang nghỉ, chỉ ngủ đúng khoảng ngắn nhất tới lúc key sớm nhất sẵn sàng.
        """
        excluded = exclude or set()
        while True:
            wait_s = 0.0
            with self._pool_lock:
                active = [s for s in self._slots if not s.disabled]
                if not active:
                    raise LLMCallError(
                        "Tất cả API key đều đã bị vô hiệu hóa (401/403). Kiểm tra lại file .env."
                    )
                candidates = [s for s in active if s.name not in excluded] or active
                now = time.monotonic()
                ready_idle = [
                    s
                    for s in candidates
                    if s.in_flight == 0 and self._slot_ready_at(s) <= now
                ]
                if ready_idle:
                    chosen = min(ready_idle, key=lambda s: (s.last_used_at, s.uses))
                    chosen.in_flight += 1
                    chosen.last_used_at = now
                    chosen.uses += 1
                    self.client = chosen.client
                    return chosen
                # Chưa có key rảnh sẵn sàng ngay: tìm key rảnh sắp hồi sớm nhất (hoặc key ít in_flight nhất)
                idle = [s for s in candidates if s.in_flight == 0]
                if idle:
                    soonest = min(
                        idle, key=lambda s: (self._slot_ready_at(s), s.last_used_at)
                    )
                    wait_s = max(0.0, self._slot_ready_at(soonest) - now)
                else:
                    # Mọi key đều đang chạy song song (khi số worker > số key): chọn key ít in_flight & sớm nhất
                    soonest = min(
                        candidates,
                        key=lambda s: (
                            s.in_flight,
                            self._slot_ready_at(s),
                            s.last_used_at,
                        ),
                    )
                    wait_s = max(0.0, self._slot_ready_at(soonest) - now)
                    if wait_s <= 0.0:
                        soonest.in_flight += 1
                        soonest.last_used_at = now
                        soonest.uses += 1
                        self.client = soonest.client
                        return soonest
            if wait_s > 0.0:
                time.sleep(min(wait_s, RETRY_AFTER_CAP_S))

    def _release_slot(self, slot: _KeySlot) -> None:
        with self._pool_lock:
            slot.in_flight = max(0, slot.in_flight - 1)

    def _update_slot_from_headers(
        self, slot: _KeySlot, headers: Any, total_tokens: int | None = None
    ) -> None:
        """Đọc header hạn mức Groq (x-ratelimit-*) để chủ động cho key nghỉ trước khi dính 429."""
        if not headers:
            return
        lower = {str(k).lower(): v for k, v in dict(headers).items()}
        now = time.monotonic()
        rem_tok = lower.get("x-ratelimit-remaining-tokens")
        lim_tok = lower.get("x-ratelimit-limit-tokens")
        rst_tok = lower.get("x-ratelimit-reset-tokens")
        rem_req = lower.get("x-ratelimit-remaining-requests")
        rst_req = lower.get("x-ratelimit-reset-requests")
        with self._pool_lock:
            try:
                if lim_tok is not None:
                    slot.limit_tokens = int(float(lim_tok))
                if rem_tok is not None:
                    slot.remaining_tokens = int(float(rem_tok))
            except (TypeError, ValueError):
                pass
            try:
                if rem_req is not None and int(float(rem_req)) <= 0:
                    reset_s = _parse_reset_duration(rst_req)
                    if reset_s > 0:
                        slot.cooldown_until = max(
                            slot.cooldown_until,
                            now + min(reset_s, RETRY_AFTER_CAP_S) + 0.5,
                        )
            except (TypeError, ValueError):
                pass
            if slot.remaining_tokens is not None:
                # Ngưỡng an toàn: nếu phần TPM còn lại nhỏ hơn yêu cầu vừa rồi (hoặc < PROACTIVE_TOKEN_RESERVE)
                # thì cho RIÊNG key này nghỉ đúng thời gian hồi token; các key khác vẫn chạy tiếp 0s chờ.
                reserve = max(PROACTIVE_TOKEN_RESERVE, total_tokens or 0)
                if slot.limit_tokens:
                    reserve = min(
                        reserve,
                        max(PROACTIVE_TOKEN_RESERVE, int(slot.limit_tokens * 0.6)),
                    )
                if slot.remaining_tokens < reserve:
                    reset_s = _parse_reset_duration(rst_tok)
                    if reset_s > 0:
                        slot.cooldown_until = max(
                            slot.cooldown_until,
                            now + min(reset_s, RETRY_AFTER_CAP_S) + 0.5,
                        )

    def _call_completions(
        self, client: Any, slot: _KeySlot | None, **kwargs: Any
    ) -> Any:
        completions = client.chat.completions
        raw_api = getattr(completions, "with_raw_response", None)
        if (
            slot is not None
            and raw_api is not None
            and callable(getattr(raw_api, "create", None))
        ):
            raw = raw_api.create(**kwargs)
            response = raw.parse()
            usage = getattr(response, "usage", None)
            total_tokens = (
                getattr(usage, "total_tokens", None) if usage is not None else None
            )
            self._update_slot_from_headers(
                slot, getattr(raw, "headers", None), total_tokens=total_tokens
            )
            return response
        return completions.create(**kwargs)

    def _create(self, _slot: _KeySlot | None = None, **kwargs: Any) -> Any:
        if len(self._slots) == 1:
            self._throttle()
            target_client = self.client
        else:
            assert _slot is not None
            target_client = _slot.client
        if self.max_completion_tokens:
            kwargs.setdefault("max_completion_tokens", self.max_completion_tokens)
        response = self._call_completions(
            target_client, _slot if len(self._slots) > 1 else None, **kwargs
        )
        if (
            self.max_completion_tokens
            and getattr(response.choices[0], "finish_reason", None) == "length"
        ):
            raise TruncatedResponseError(
                f"Câu trả lời bị cắt ở max_completion_tokens={self.max_completion_tokens} — "
                "tăng --max-tokens (prompt + giới hạn phải dưới hạn mức token / phút)."
            )
        return response

    def _make_key(self, messages: list[dict[str, str]], temperature: float) -> str:
        payload = json.dumps(
            {"model": self.model_name, "messages": messages, "temp": temperature},
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def chat_json(
        self,
        messages: list[dict[str, str]] | str,
        temperature: float = 0.0,
        **kwargs: Any,
    ) -> str:
        """
        Gọi LLM thật với temperature = 0.0 (theo chuẩn Mục 4.1.2 bài OCL2026)
        và tự động lưu cache để tái lập thực nghiệm 100%.
        """
        if isinstance(messages, str):
            msg_list: list[dict[str, str]] = [
                {
                    "role": "system",
                    "content": (
                        "You are a formal compliance semantic verifier. "
                        "Always respond with a valid JSON object."
                    ),
                },
                {"role": "user", "content": messages},
            ]
        else:
            msg_list = messages

        cache_key = self._make_key(msg_list, temperature)
        with self._cache_lock:
            cached = self.cache.get(cache_key)
        if cached is not None:
            return cached

        fallback_models = [self.model_name]
        multi_key = len(self._slots) > 1
        max_retries = max(6, len(self._slots) * 2) if multi_key else 6

        last_err: Exception | None = None
        content = "{}"
        for candidate_model in fallback_models:
            excluded_keys: set = set()
            payload_413_hits = 0
            for retry_i in range(max_retries):
                slot = self._acquire_slot(exclude=excluded_keys) if multi_key else None
                try:
                    response = self._create(
                        _slot=slot,
                        model=candidate_model,
                        messages=msg_list,  # type: ignore[arg-type]
                        temperature=temperature,
                        response_format={"type": "json_object"},
                    )
                    content = (response.choices[0].message.content or "{}").strip()
                    last_err = None
                    break
                except TruncatedResponseError:
                    raise  # bị cắt do ngân sách: thử lại cùng tham số cho kết quả y hệt → báo ngay, không cache
                except Exception as exc:  # noqa: BLE001 - classify SDK failures, propagate as LLMCallError
                    last_err = exc
                    err_str = str(exc).lower()
                    if (
                        "json_validate_failed" in err_str
                        or "failed to generate json" in err_str
                    ):
                        # Thử lại không dùng response_format json_object và bóc tách bằng regex
                        try:
                            resp_fb = self._create(
                                _slot=slot,
                                model=candidate_model,
                                messages=msg_list,  # type: ignore[arg-type]
                                temperature=temperature,
                            )
                            raw_txt = (
                                resp_fb.choices[0].message.content or "{}"
                            ).strip()
                            json_m = re.search(r"\{.*\}", raw_txt, re.DOTALL)
                            if json_m:
                                content = json_m.group(0)
                            else:
                                content = "{}"
                            last_err = None
                            break
                        except Exception as fb_exc:  # noqa: BLE001 - SDK exceptions vary by provider, re-raised below
                            last_err = fb_exc
                            break
                    if multi_key and slot is not None:
                        if _is_auth_error(exc):
                            with self._pool_lock:
                                slot.disabled = True
                            excluded_keys.add(slot.name)
                            sys.stderr.write(
                                f"CẢNH BÁO: {slot.name} bị từ chối (401/403), bỏ khỏi vòng xoay.\n"
                            )
                            continue
                        if _is_payload_too_large_error(exc):
                            excluded_keys.add(slot.name)
                            payload_413_hits += 1
                            if payload_413_hits >= 2:
                                raise LLMCallError(
                                    f"Request vượt trần TPM đơn lẻ của Groq (HTTP 413) trên {payload_413_hits} key "
                                    "— thử giảm --max-tokens (VD 2048/4096) hoặc đổi model TPM cao hơn."
                                ) from None
                            continue
                        if _is_rate_limit_error(exc):
                            excluded_keys.add(slot.name)
                            now = time.monotonic()
                            if _is_daily_limit_error(exc):
                                wait_s = DAILY_LIMIT_COOLDOWN_S
                                sys.stderr.write(
                                    f"CẢNH BÁO: {slot.name} hết hạn mức ngày (TPD/RPD), tạm nghỉ 30 phút và xoay key khác.\n"
                                )
                            else:
                                wait_s = rate_limit_wait(exc, 0)
                            with self._pool_lock:
                                slot.rate_limits += 1
                                slot.cooldown_until = max(
                                    slot.cooldown_until, now + wait_s
                                )
                            # Không sleep ở đây: vòng lặp tiếp sẽ lập tức chọn key khác đang rảnh (0s chờ),
                            # hoặc chỉ ngủ đúng khoảng nhỏ nhất nếu mọi key cùng đang nghỉ.
                            continue
                        time.sleep(1.0)
                    else:
                        if _is_rate_limit_error(exc):
                            time.sleep(rate_limit_wait(exc, retry_i))
                        else:
                            time.sleep(1.0)
                finally:
                    if slot is not None:
                        self._release_slot(slot)
            if last_err is None:
                # Chế độ 1 key: giữ nghỉ 1,2 s như cũ; chế độ nhiều key: xoay vòng đã giãn cách theo từng key
                if not multi_key:
                    time.sleep(1.2)
                break
        if last_err is not None:
            # F-CACHE (kiểm toán 2026-11-09): trước đây trả '{}' VÀ ghi vào cache → lỗi mạng / hết hạn mức bị tính
            # thành 'LLM trả JSON sai' và không bao giờ thử lại. Giờ: báo lỗi, KHÔNG ghi cache.
            raise LLMCallError(
                f"Gọi LLM thất bại sau nhiều lần thử: {type(last_err).__name__}"
            ) from None

        if content.strip() not in (
            "",
            "{}",
        ):  # v1.2 (rà soát lõi C9): phản hồi rỗng không được lưu vĩnh viễn
            with self._cache_lock:
                self.cache[cache_key] = content
            self._save_cache()
        return content

    def chat(self, prompt_or_messages: Any, temperature: float = 0.0) -> str:
        """Keep obsolete narrative requests offline after retiring the MDE narrator."""
        raise NotImplementedError(
            "Use the evidence report for loan reviews. Only chat_json supports rule generation."
        )
