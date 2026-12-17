import json
import os
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import pandas as pd
import pm4py

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


def load_bpic2017_dataframe(
    xes_path: str | Path,
    parquet_cache_path: str | Path | None = None,
    use_cache: bool = True,
) -> pd.DataFrame:
    """
    Đọc file BPI Challenge 2017 (.xes) bằng pm4py và hỗ trợ lưu/đọc bộ nhớ đệm Parquet
    để tăng tốc cho các giai đoạn suy luận phía sau.
    """
    xes_path = Path(xes_path)
    if parquet_cache_path is not None:
        parquet_cache_path = Path(parquet_cache_path)

    if use_cache and parquet_cache_path and parquet_cache_path.exists():
        print(f"Đang đọc Event Log từ bộ nhớ đệm Parquet: {parquet_cache_path} ...")
        df = pd.read_parquet(parquet_cache_path)
        if "time:timestamp" in df.columns:
            df["time:timestamp"] = pd.to_datetime(df["time:timestamp"], utc=True)
        return df

    if not xes_path.exists():
        raise FileNotFoundError(f"Không tìm thấy file XES tại: {xes_path}")

    print(f"Đang đọc file XES bằng pm4py: {xes_path} ...")
    df = pm4py.read_xes(str(xes_path))

    if parquet_cache_path is not None:
        _write_cache(df, parquet_cache_path)

    return df


def _write_cache(df: pd.DataFrame, cache_path: Path) -> None:
    """Ghi bộ đệm nguyên tử: ghi ra file tạm rồi os.replace. Ghi lỗi thì xoá file tạm, không để lại cache dở."""
    tmp_path = None
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        # Close the exclusive handle before PyArrow opens the file on Windows.
        with NamedTemporaryFile(
            dir=cache_path.parent,
            prefix=f".{cache_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as scratch:
            tmp_path = Path(scratch.name)
        df.to_parquet(tmp_path, index=False)
        os.replace(tmp_path, cache_path)
        tmp_path = None
    except (OSError, ValueError, TypeError, ImportError) as exc:
        print(f"Cảnh báo: Không thể lưu cache Parquet ({exc})")
        return
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError as exc:
                print(f"Cảnh báo: Không thể dọn tệp tạm Parquet ({exc})")
    print(f"Đã lưu bản đệm Parquet tại: {cache_path}")


def extract_bpic2017_schema(
    xes_path: str | Path,
    output_schema_path: str | Path,
    parquet_cache_path: str | Path | None = None,
) -> dict[str, Any]:
    """
    Phần 1B: Trích xuất Lược đồ Quy trình (Process Metamodel / Typing Environment Γ)
    từ BPI_Challenge_2017.xes sang process_schema.json.
    """
    output_schema_path = Path(output_schema_path)

    # 1. Đọc file XES bằng pm4py (trả về DataFrame chuẩn của pm4py)
    df = load_bpic2017_dataframe(xes_path, parquet_cache_path=parquet_cache_path)

    # 2. Trích xuất danh mục Hoạt động (Activities) gom theo phân hệ (EventOrigin)
    activities_by_origin: dict[str, list] = {}
    if "EventOrigin" in df.columns:
        for origin, group in df.groupby("EventOrigin"):
            activities_by_origin[str(origin)] = sorted(
                group["concept:name"].dropna().unique().tolist()
            )

    all_activities = sorted(df["concept:name"].dropna().unique().tolist())

    # 3. Trích xuất Kiểu dữ liệu của các Thuộc tính (Typing Environment Γ cho Tầng 2)
    case_attributes: dict[str, dict[str, Any]] = {}
    event_attributes: dict[str, dict[str, Any]] = {}
    for col in df.columns:
        non_null_series = df[col].dropna()
        dtype_str = str(non_null_series.dtype).lower()
        unique_vals = non_null_series.unique()[:3]
        samples = [str(v) for v in unique_vals]

        is_bool_col = "bool" in dtype_str or (
            len(samples) > 0 and set(samples).issubset({"True", "False"})
        )
        mapped_type = (
            "Boolean"
            if is_bool_col
            else "Float"
            if "float" in dtype_str
            else "Integer"
            if "int" in dtype_str
            else "Timestamp"
            if ("datetime" in dtype_str or "timestamp" in dtype_str)
            else "String"
        )

        if col.startswith("case:"):
            case_attributes[col] = {"type": mapped_type, "samples": samples}
        else:
            event_attributes[col] = {"type": mapped_type, "samples": samples}

    # 4. Khám phá các cặp sự kiện nối tiếp phổ biến (Directly-Follows Graph)
    dfg, start_acts, end_acts = pm4py.discover_dfg(df)
    # Chỉ giữ lại các cặp chuyển trạng thái xuất hiện >= 500 lần để lọc nhiễu
    frequent_transitions = [
        {"from": k[0], "to": k[1], "count": int(v)}
        for k, v in sorted(dfg.items(), key=lambda x: x[1], reverse=True)
        if v >= 500 and k[0] != k[1]
    ][:30]

    schema: dict[str, Any] = {
        "dataset": "BPI Challenge 2017 (Consumer Loan Process)",
        "valid_activities": all_activities,
        "activities_by_origin": activities_by_origin,
        "case_attributes": case_attributes,
        "event_attributes": event_attributes,
        "start_activities": list(start_acts.keys()),
        "end_activities": list(end_acts.keys()),
        "frequent_transitions": frequent_transitions,
    }

    output_schema_path.parent.mkdir(parents=True, exist_ok=True)
    with open(output_schema_path, "w", encoding="utf-8") as f:
        json.dump(schema, f, indent=2, ensure_ascii=False)
    print(f"Đã xuất Process Schema ra {output_schema_path}")
    return schema


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parents[2]
    default_xes = project_root / "datasets" / "BPI Challenge 2017.xes"
    default_output = project_root / "data" / "processed" / "process_schema.json"
    default_cache = project_root / "data" / "interim" / "bpic2017_events.parquet"
    extract_bpic2017_schema(
        default_xes, default_output, parquet_cache_path=default_cache
    )
