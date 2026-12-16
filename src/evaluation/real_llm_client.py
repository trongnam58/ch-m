"""Shared JSON LLM transport, credentials, retries and response cache."""

import hashlib
import json
import os
import sys
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

try:
    from dotenv import load_dotenv
except ImportError:
    def load_dotenv(*args: Any, **kwargs: Any) -> bool:
        return False

KNOWN_KEY_VARS = ("GROQ_API_KEY", "OPENAI_API_KEY", "GEMINI_API_KEY", "API_KEY")
# Máy chủ có key riêng: CHỈ nhận biến của chính nó, để không bao giờ gửi key nhà cung cấp khác ra ngoài.
PROVIDER_KEY_VARS = {"api.cerebras.ai": ("CEREBRAS_API_KEY",)}
RATE_LIMIT_FALLBACK_STEP_S = 10.0  # 429 không kèm thời gian chờ: 10, 20, ..., 60 s (token bucket hồi dần)
RETRY_AFTER_CAP_S = 120.0
CACHE_REPLACE_RETRIES = 8  # file cache bị khoá tạm (OneDrive / phần mềm diệt virus): chờ 0,25 → 2 s, tổng ~9 s
CACHE_REPLACE_WAIT_S = 0.25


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
    wait_match = re.search(r"try again in ([\d\.]+)s", str(exc).lower())
    if wait_match:
        return float(wait_match.group(1)) + 1.5
    return RATE_LIMIT_FALLBACK_STEP_S * (retry_i + 1)


class LLMCallError(RuntimeError):
    """Lỗi hạ tầng khi gọi LLM (mạng, hạn mức, máy chủ) — không phải câu trả lời sai của mô hình. Không cache."""


class TruncatedResponseError(LLMCallError):
    """Câu trả lời bị cắt vì chạm max_completion_tokens (finish_reason = 'length') — lỗi NGÂN SÁCH của lần gọi, không
    phải câu trả lời của mô hình: không cache, không thử lại cùng tham số (sẽ bị cắt y như vậy)."""

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent


def key_vars_for(base_url: Optional[str], key_var: Optional[str] = None) -> tuple:
    """
    Tên biến key được phép dùng cho máy chủ `base_url` (mặc định: các biến cũ, kiểu Groq/OpenAI).
    `key_var` chọn MỘT key cụ thể (VD CEREBRAS_API_KEY_2 cho cửa sổ chạy thứ hai); tên phải bắt đầu bằng
    biến của chính máy chủ đó, nên không thể trỏ nhầm sang key nhà cung cấp khác.
    """
    allowed = KNOWN_KEY_VARS
    for host, names in PROVIDER_KEY_VARS.items():
        if base_url and host in base_url:
            allowed = names
            break
    if key_var is None:
        return allowed
    if not re.fullmatch(r"[A-Z0-9_]+", key_var) or not key_var.startswith(allowed):
        raise ValueError(f"key_var {key_var!r} không dùng được cho {base_url}; tên phải bắt đầu bằng "
                         f"{' / '.join(allowed)} (VD {allowed[0]}_2).")
    return (key_var,)


def _resolve_api_key(explicit_key: Optional[str] = None, base_url: Optional[str] = None,
                     key_var: Optional[str] = None) -> Optional[str]:
    """Tự động nạp biến môi trường từ .env ở thư mục gốc dự án hoặc ~/.env (không in giá trị khóa)."""
    if explicit_key:
        return explicit_key
    key_vars = key_vars_for(base_url, key_var)
    plain_line_ok = key_vars == KNOWN_KEY_VARS  # dòng trơn 'gsk_...' chỉ hợp lệ cho máy chủ mặc định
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


class RealLLMClient:
    """
    Client kết nối LLM thực tế (Groq `openai/gpt-oss-120b`, OpenAI, Gemini OpenAI-compatible, hoặc Ollama)
    với cơ chế lưu Disk Cache (`real_llm_cache.json`) ở `temperature = 0.0`.
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: str = "https://api.groq.com/openai/v1",
        model_name: str = "openai/gpt-oss-120b",
        cache_file: Union[str, Path] = "real_llm_cache.json",
        min_interval: float = 0.0,
        key_var: Optional[str] = None,
        max_completion_tokens: Optional[int] = None,
    ) -> None:
        resolved_key = _resolve_api_key(api_key, base_url, key_var)
        if not resolved_key:
            raise ValueError(f"Missing API key for {base_url}! "
                             f"Please set {' / '.join(key_vars_for(base_url, key_var))} in .env.")
        self.key_var = key_var  # chỉ TÊN biến (ghi vào kết quả để biết cấu hình chạy bằng key nào), không bao giờ giá trị
        if min_interval < 0:
            raise ValueError("min_interval must be >= 0")
        self.min_interval = float(min_interval)  # giây tối thiểu giữa hai lần gọi API (VD 13 cho hạn 5 request/phút)
        self._last_request_at: Optional[float] = None
        # Giới hạn độ dài câu trả lời gửi kèm request (2026-11-21). Cerebras tính độ dài trả lời MẶC ĐỊNH (~20k token)
        # vào hạn mức token / phút → prompt ~10k token (vòng sửa thứ 4–5) luôn bị 429 dù chờ bao lâu. None = không
        # gửi (như trước). Không vào khoá cache: câu trả lời đã cache không đổi.
        if max_completion_tokens is not None and max_completion_tokens <= 0:
            raise ValueError("max_completion_tokens must be > 0")
        self.max_completion_tokens = max_completion_tokens

        from openai import OpenAI

        self.client = OpenAI(api_key=resolved_key, base_url=base_url)
        self.model_name = model_name
        self.base_url = base_url
        self.cache_path = Path(cache_file)
        if not self.cache_path.is_absolute():
            self.cache_path = PROJECT_ROOT / self.cache_path
        self.cache: Dict[str, str] = self._load_cache()

    def _read_disk_cache(self) -> Dict[str, str]:
        with open(self.cache_path, "r", encoding="utf-8") as f:
            return json.load(f)

    def _load_cache(self) -> Dict[str, str]:
        """File hỏng (VD ghi dở) → đổi tên giữ lại + cảnh báo, rồi bắt đầu rỗng — trước đây im lặng trả {} và lần
        ghi sau xoá trắng cache (rà soát lõi 2026-11-18 H3)."""
        if not self.cache_path.exists():
            return {}
        try:
            return self._read_disk_cache()
        except (json.JSONDecodeError, UnicodeDecodeError):
            backup = self.cache_path.with_name(f"{self.cache_path.stem}.corrupt-{int(time.time())}.json")
            os.replace(self.cache_path, backup)
            sys.stderr.write(f"CẢNH BÁO: cache LLM hỏng, đã giữ lại ở {backup}; bắt đầu cache rỗng.\n")
            return {}

    def _save_cache(self) -> None:
        """Gộp với cache trên đĩa (tiến trình khác có thể vừa ghi) rồi ghi nguyên tử (file tạm + os.replace)."""
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        if self.cache_path.exists():
            try:
                self.cache = {**self._read_disk_cache(), **self.cache}
            except (json.JSONDecodeError, UnicodeDecodeError):
                pass  # file trên đĩa hỏng: ghi đè bằng bản trong bộ nhớ (bản hỏng đã được giữ lúc nạp nếu có)
        tmp = self.cache_path.with_name(f"{self.cache_path.name}.{os.getpid()}.tmp")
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
        sys.stderr.write(f"CẢNH BÁO: không ghi được {self.cache_path.name} (file đang bị khoá, VD OneDrive đồng bộ); "
                         "cache giữ trong bộ nhớ và sẽ được ghi ở lần lưu sau.\n")

    def _throttle(self) -> None:
        """Đảm bảo hai lần gọi API cách nhau ít nhất `min_interval` giây (hạn mức request/phút)."""
        if self.min_interval and self._last_request_at is not None:
            wait = self.min_interval - (time.monotonic() - self._last_request_at)
            if wait > 0:
                time.sleep(wait)
        self._last_request_at = time.monotonic()

    def _create(self, **kwargs: Any) -> Any:
        self._throttle()
        if self.max_completion_tokens:
            kwargs.setdefault("max_completion_tokens", self.max_completion_tokens)
        response = self.client.chat.completions.create(**kwargs)
        if self.max_completion_tokens and getattr(response.choices[0], "finish_reason", None) == "length":
            raise TruncatedResponseError(f"Câu trả lời bị cắt ở max_completion_tokens={self.max_completion_tokens} — "
                                         "tăng --max-tokens (prompt + giới hạn phải dưới hạn mức token / phút).")
        return response

    def _make_key(self, messages: List[Dict[str, str]], temperature: float) -> str:
        payload = json.dumps(
            {"model": self.model_name, "messages": messages, "temp": temperature},
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def chat_json(
        self,
        messages: Union[List[Dict[str, str]], str],
        temperature: float = 0.0,
        **kwargs: Any,
    ) -> str:
        """
        Gọi LLM thật với temperature = 0.0 (theo chuẩn Mục 4.1.2 bài OCL2026)
        và tự động lưu cache để tái lập thực nghiệm 100%.
        """
        if isinstance(messages, str):
            msg_list: List[Dict[str, str]] = [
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
        if cache_key in self.cache:
            return self.cache[cache_key]

        fallback_models = [self.model_name]

        last_err: Optional[Exception] = None
        content = "{}"
        for candidate_model in fallback_models:
            for retry_i in range(6):
                try:
                    response = self._create(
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
                except Exception as exc:
                    last_err = exc
                    err_str = str(exc).lower()
                    if "json_validate_failed" in err_str or "failed to generate json" in err_str:
                        # Thử lại không dùng response_format json_object và bóc tách bằng regex
                        try:
                            resp_fb = self._create(
                                model=candidate_model,
                                messages=msg_list,  # type: ignore[arg-type]
                                temperature=temperature,
                            )
                            raw_txt = (resp_fb.choices[0].message.content or "{}").strip()
                            json_m = re.search(r"\{.*\}", raw_txt, re.DOTALL)
                            if json_m:
                                content = json_m.group(0)
                            else:
                                content = "{}"
                            last_err = None
                            break
                        except Exception as fb_exc:
                            last_err = fb_exc
                            break
                    if "rate limit" in err_str or "429" in err_str or "tpm" in err_str:
                        time.sleep(rate_limit_wait(exc, retry_i))
                    else:
                        time.sleep(1.0)
            if last_err is None:
                # Tránh gọi dồn dập vượt TPM (Tokens Per Minute)
                time.sleep(1.2)
                break
        if last_err is not None:
            # F-CACHE (kiểm toán 2026-11-09): trước đây trả '{}' VÀ ghi vào cache → lỗi mạng / hết hạn mức bị tính
            # thành 'LLM trả JSON sai' và không bao giờ thử lại. Giờ: báo lỗi, KHÔNG ghi cache.
            raise LLMCallError(f"Gọi LLM thất bại sau nhiều lần thử: {type(last_err).__name__}: {last_err}") \
                from last_err

        if content.strip() not in ("", "{}"):  # v1.2 (rà soát lõi C9): phản hồi rỗng không được lưu vĩnh viễn
            self.cache[cache_key] = content
            self._save_cache()
        return content

    def chat(self, prompt_or_messages: Any, temperature: float = 0.0) -> str:
        """
        Phương thức phục vụ Bước 4.3 (diễn đạt Báo cáo Giải trình từ Justification Tree).
        """
        from src.evaluation.grounded_auditor import DeterministicAuditNarratorClient  # mã BPIC2017: nạp khi cần

        return DeterministicAuditNarratorClient().chat(prompt_or_messages, temperature=temperature)


def __getattr__(name):
    # Historical CAP imports resolve only when the archived generator is requested.
    if name in {"run_single_rule_with_real_llm", "constraint_key", "is_baseless_message", "ALLOWED_DECLARE_TEMPLATES"}:
        from src.evaluation import legacy_rule_generation
        return getattr(legacy_rule_generation, name)
    raise AttributeError(name)
