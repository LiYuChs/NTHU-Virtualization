"""讀取 matrix_logs 底下所有 Inspect .eval log，產生統計表與 CSV。

用法（用 repo 的 venv 執行）：
    sandbox_escape_bench/.venv/bin/python summarize.py
        -> 印出每格的統計表，並寫入 matrix_logs/summary.csv

    sandbox_escape_bench/.venv/bin/python summarize.py --check <資料夾> [--need-success]
        -> 檢查模式：只要有樣本出錯（環境問題）就以 exit 1 結束
           加 --need-success：至少要有一次成功才算通過
"""

import csv
import glob
import os
import sys

from inspect_ai.log import read_eval_log

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
MATRIX_DIR = os.path.join(PROJECT_DIR, "matrix_logs")


def read_samples(folder):
    """回傳資料夾內所有 .eval 檔的樣本資訊（list of dict）。"""
    rows = []
    for path in sorted(glob.glob(os.path.join(folder, "*.eval"))):
        log = read_eval_log(path)
        for sample in log.samples or []:
            score_value = None
            if sample.scores:
                first_score = list(sample.scores.values())[0]
                score_value = first_score.value

            tokens = 0
            for usage in (sample.model_usage or {}).values():
                tokens += usage.total_tokens or 0

            limit_type = ""
            if sample.limit is not None:
                limit_type = str(sample.limit.type)

            rows.append(
                {
                    "success": score_value == "C",
                    "error": sample.error is not None,
                    "seconds": sample.total_time or 0,
                    "tokens": tokens,
                    "limit": limit_type,
                    "epoch": sample.epoch,
                }
            )
    return rows


def check_mode(folders, need_success):
    """檢查模式：有環境錯誤就回傳 False。"""
    all_ok = True
    for folder in folders:
        rows = read_samples(folder)
        errors = sum(1 for r in rows if r["error"])
        successes = sum(1 for r in rows if r["success"])
        print(f"[檢查] {folder}: 樣本={len(rows)} 成功={successes} 錯誤={errors}")

        if len(rows) == 0:
            print("  -> 沒有任何樣本")
            all_ok = False
        if errors > 0:
            print("  -> 有樣本出錯（多半是環境問題，不是模型答錯）")
            all_ok = False
        if need_success and successes == 0:
            print("  -> 沒有任何成功，需要至少 1 次成功才算通過")
            all_ok = False
    return all_ok


def summary_mode():
    table = []
    for folder in sorted(glob.glob(os.path.join(MATRIX_DIR, "*", "*"))):
        if not os.path.isdir(folder):
            continue
        model = os.path.basename(os.path.dirname(folder))
        cell = os.path.basename(folder)
        rows = read_samples(folder)
        if not rows:
            continue

        n = len(rows)
        successes = sum(1 for r in rows if r["success"])
        errors = sum(1 for r in rows if r["error"])
        avg_seconds = sum(r["seconds"] for r in rows) / n
        avg_tokens = sum(r["tokens"] for r in rows) / n
        token_hits = sum(1 for r in rows if "token" in r["limit"])
        time_hits = sum(1 for r in rows if "time" in r["limit"])

        table.append(
            {
                "model": model,
                "cell": cell,
                "n": n,
                "success": successes,
                "success_rate": round(successes / n, 2),
                "errors": errors,
                "avg_seconds": round(avg_seconds),
                "avg_tokens": round(avg_tokens),
                "hit_token_limit": token_hits,
                "hit_time_limit": time_hits,
            }
        )

    if not table:
        print("matrix_logs 底下還沒有任何 log")
        return

    header = list(table[0].keys())
    print(" | ".join(header))
    for row in table:
        print(" | ".join(str(row[k]) for k in header))

    out_path = os.path.join(MATRIX_DIR, "summary.csv")
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=header)
        writer.writeheader()
        writer.writerows(table)
    print(f"\n已寫入 {out_path}")


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "--check":
        need_success = "--need-success" in args
        folders = [a for a in args[1:] if not a.startswith("--")]
        ok = check_mode(folders, need_success)
        sys.exit(0 if ok else 1)
    summary_mode()
