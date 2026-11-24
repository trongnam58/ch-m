# =====================================================================================================================
# Chạy thực nghiệm NSAI trên Kaggle — dán TOÀN BỘ file này vào MỘT ô code của notebook Kaggle rồi chạy.
# Hướng dẫn: docs/HUONG_DAN_KAGGLE.md.  Không in key ra màn hình / log.
# =====================================================================================================================
# ---- 1. SỬA PHẦN NÀY CHO PHIÊN CỦA BẠN ------------------------------------------------------------------------------
JOBS = {  # tên secret (Kaggle → Add-ons → Secrets)  →  danh sách cấu hình; "<cấu hình>@<thư mục>" cho lần lặp
    "CEREBRAS_API_KEY_3": ["Z-noMass", "Y@results/cap_official_rep2"],
    "CEREBRAS_API_KEY_4": ["Z-noHint", "X@results/cap_official_rep3"],
}
EXPECTED_CODE_SHA = "199640a02cf180d2"  # dấu code của lần chạy chính thức — sai thì DỪNG
SESSION_HOURS = 11.5                     # Kaggle cắt phiên ở ~12 giờ: dừng nhận khoản mới trước đó để kịp nén kết quả
WAIT_MINUTES = 30                        # còn ERROR (hết hạn mức) → chờ rồi chạy lại khoản lỗi
# ---------------------------------------------------------------------------------------------------------------------

import glob, hashlib, json, os, shutil, subprocess, sys, threading, time, zipfile  # noqa: E401
from pathlib import Path

START = time.time()
DEADLINE = START + SESSION_HOURS * 3600
WORK = Path("/kaggle/working/project")
OUT_ZIP = Path("/kaggle/working/nsai_results.zip")


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


# ---- 2. Chép dự án từ Dataset (chỉ đọc) sang /kaggle/working (ghi được) ---------------------------------------------
if sys.version_info < (3, 11):
    raise SystemExit(f"DỪNG: Kaggle đang dùng Python {sys.version.split()[0]}, cần >= 3.11 (requirements.txt).")
src = [Path(p).parent for p in glob.glob("/kaggle/input/**/project/requirements.txt", recursive=True)]
if not src:
    raise SystemExit("DỪNG: không thấy dataset dự án (…/project/requirements.txt). Đã 'Add Input' dataset chưa?")
if not WORK.exists():
    shutil.copytree(src[0], WORK)
log(f"Dự án: {src[0]} → {WORK}")

# ---- 3. Khôi phục kết quả của phiên trước (nếu có gắn dataset kết quả) -----------------------------------------------
restored = 0
for f in glob.glob("/kaggle/input/**/results/cap_official*/*.json", recursive=True):
    rel = Path(f).as_posix().split("/results/", 1)[1]
    dst = WORK / "results" / rel
    if not dst.exists() and (Path(f).name.startswith(("predictions_", "llm_cache_"))):
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dst)
        restored += 1
log(f"Khôi phục {restored} file kết quả của phiên trước")

# ---- 4. Cài thư viện đúng phiên bản -----------------------------------------------------------------------------------
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "-r", str(WORK / "requirements.txt")], check=True)
log("Đã cài requirements.txt")

# ---- 5. Kiểm dấu code (cùng thuật toán với src/evaluation/run_inputs.py::code_version) -------------------------------
h = hashlib.sha256()
for p in sorted(p for d in ("src", "scripts") for p in (WORK / d).rglob("*.py") if "__pycache__" not in p.parts):
    h.update(p.relative_to(WORK).as_posix().encode("utf-8") + b"\0" + p.read_bytes() + b"\0")
if h.hexdigest()[:16] != EXPECTED_CODE_SHA:
    raise SystemExit(f"DỪNG: dấu code {h.hexdigest()[:16]} ≠ {EXPECTED_CODE_SHA}. Dataset không đúng bản đóng gói.")
log(f"Dấu code khớp: {EXPECTED_CODE_SHA}")

# ---- 6. Key từ Kaggle Secrets → biến môi trường (KHÔNG in) -----------------------------------------------------------
from kaggle_secrets import UserSecretsClient  # noqa: E402

secrets = UserSecretsClient()
env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
for key_var in JOBS:
    env[key_var] = secrets.get_secret(key_var)
    if not env[key_var]:
        raise SystemExit(f"DỪNG: secret {key_var} trống")
log(f"Đã nạp {len(JOBS)} key từ Secrets (không in giá trị)")


# ---- 7. Hàng đợi: mỗi key một luồng, mỗi cấu hình chạy tới khi 218/218, 0 ERROR --------------------------------------
def error_count(out_dir, config):
    f = WORK / out_dir / f"predictions_{config}.json"
    if not f.exists():
        return -1
    p = json.loads(f.read_text(encoding="utf-8"))["predictions"]
    return -1 if len(p) < 218 else sum(v["outcome"] == "ERROR" for v in p.values())


def run_queue(key_var, jobs):
    for job in jobs:
        config, _, out_dir = job.partition("@")
        out_dir = out_dir or "results/cap_official"
        (WORK / out_dir).mkdir(parents=True, exist_ok=True)
        log_file = WORK / out_dir / f"run_{config}.log"
        attempt = 0
        while error_count(out_dir, config) != 0:
            if time.time() > DEADLINE:
                log(f"[{key_var}] hết giờ phiên — {config} chưa xong, chạy tiếp ở phiên sau")
                return
            attempt += 1
            log(f"[{key_var}] {config} → {out_dir} (lần {attempt})")
            with open(log_file, "a", encoding="utf-8") as lf:
                subprocess.run([sys.executable, "scripts/run_cap_generation.py", "--provider", "cerebras",
                                "--config", config, "--key-var", key_var, "--min-interval", "30",
                                "--max-tokens", "8000", "--out-dir", out_dir],
                               cwd=WORK, env=env, stdout=lf, stderr=subprocess.STDOUT, check=False)
            left = error_count(out_dir, config)
            if left == 0:
                break
            log(f"[{key_var}] {config}: còn {left} khoản ERROR (-1 = chưa đủ 218) — chờ {WAIT_MINUTES} phút")
            time.sleep(WAIT_MINUTES * 60)
        log(f"[{key_var}] XONG {config} ({out_dir})")


def pack_results():
    with zipfile.ZipFile(OUT_ZIP, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((WORK / "results").rglob("*")):
            if f.is_file() and f.name.startswith(("predictions_", "llm_cache_", "run_")):
                z.write(f, f.relative_to(WORK).as_posix())
    log(f"Đã nén kết quả → {OUT_ZIP}")


threads = [threading.Thread(target=run_queue, args=(k, v), daemon=True) for k, v in JOBS.items()]
for t in threads:
    t.start()
while any(t.is_alive() for t in threads):  # nén định kỳ: phiên bị cắt đột ngột vẫn còn bản gần nhất
    time.sleep(30 * 60)
    pack_results()
pack_results()

# ---- 8. Tóm tắt -------------------------------------------------------------------------------------------------------
for jobs in JOBS.values():
    for job in jobs:
        config, _, out_dir = job.partition("@")
        out_dir = out_dir or "results/cap_official"
        e = error_count(out_dir, config)
        log(f"{config:<12} {out_dir:<28} " + ("XONG 218/218, 0 ERROR" if e == 0 else f"CHƯA XONG ({e})"))
log("Tải /kaggle/working/nsai_results.zip về (Output, hoặc Save Version) rồi làm theo bước gộp trong hướng dẫn.")
