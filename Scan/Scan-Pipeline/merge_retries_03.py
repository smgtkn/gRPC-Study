#!/usr/bin/env python3

import argparse
import gc
import json
import logging
import os
import time
from pathlib import Path

## Merges the filtered gRPC results with the retry describe results. 
## Creates new output files with the merged results while preserving the original data.
## Output files are named {port}_final.jsonl in the same directory as the input files.

#### EXAMPLE USAGE:
# python3 merge_retries.py \
#   --port 15010 \
#   --base-path /mnt/volume_sfo2_01/Results/gRPC-Results/Internet-Scale/ \
#   --mode both 

def setup_logging(log_file: str):
    Path(log_file).parent.mkdir(parents=True, exist_ok=True)

    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    logger.handlers.clear()

    formatter = logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s"
    )

    file_handler = logging.FileHandler(log_file, mode="a")
    file_handler.setLevel(logging.INFO)
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)


def endpoint_key(row):
    grpc = row.get("data", {}).get("grpc", {})
    result = grpc.get("result", {})

    return (
        row.get("ip"),
        grpc.get("port"),
        result.get("use_tls"),
        result.get("scheme"),
    )


def is_bad_value(value):
    if value is None:
        return True

    if isinstance(value, str):
        value_lower = value.lower()
        return (
            "timeout" in value_lower
            or "read frame failed" in value_lower
            or "error" in value_lower
        )

    if isinstance(value, dict):
        error_text = str(value.get("error", "")).lower()
        return (
            "timeout" in error_text
            or "read frame failed" in error_text
            or "error" in error_text
        )

    return False


def merge_attempt(base_attempt, retry_attempt):
    merged = dict(base_attempt)

    base_services = set(base_attempt.get("services", []))
    retry_services = set(retry_attempt.get("services", []))
    merged["services"] = sorted(base_services | retry_services)

    base_desc = base_attempt.get("service_descriptions", {}) or {}
    retry_desc = retry_attempt.get("service_descriptions", {}) or {}

    out_desc = dict(base_desc)

    for service_name, retry_value in retry_desc.items():
        base_value = out_desc.get(service_name)

        if service_name not in out_desc or is_bad_value(base_value):
            out_desc[service_name] = retry_value

    merged["service_descriptions"] = out_desc

    return merged


def merge_rows(base_row, retry_row):
    merged = dict(base_row)

    base_grpc = merged.setdefault("data", {}).setdefault("grpc", {})
    retry_grpc = retry_row.get("data", {}).get("grpc", {})

    base_result = base_grpc.setdefault("result", {})
    retry_result = retry_grpc.get("result", {})

    base_attempts = base_result.get("attempts", [])
    retry_attempts = retry_result.get("attempts", [])

    if not base_attempts:
        base_result["attempts"] = retry_attempts
        return merged

    if not retry_attempts:
        return merged

    num_attempts = max(len(base_attempts), len(retry_attempts))
    merged_attempts = []

    for index in range(num_attempts):
        if index < len(base_attempts) and index < len(retry_attempts):
            merged_attempts.append(
                merge_attempt(base_attempts[index], retry_attempts[index])
            )
        elif index < len(base_attempts):
            merged_attempts.append(base_attempts[index])
        else:
            merged_attempts.append(retry_attempts[index])

    base_result["attempts"] = merged_attempts

    return merged


def combine_results(input_base, input_retry, output_combined):
    input_base = Path(input_base)
    input_retry = Path(input_retry)
    output_combined = Path(output_combined)

    if not input_base.exists():
        logging.error("Base input file not found: %s", input_base)
        return {
            "written": 0,
            "updated": 0,
            "added_retry_only": 0,
            "status": "missing_base_input",
        }

    if not input_retry.exists():
        logging.warning("Retry input file not found: %s", input_retry)
        logging.warning("Copying base input to combined output without merge.")

        output_combined.parent.mkdir(parents=True, exist_ok=True)

        written = 0
        with input_base.open("r") as fin, output_combined.open("w") as fout:
            for line in fin:
                if not line.strip():
                    continue
                fout.write(line)
                written += 1

        return {
            "written": written,
            "updated": 0,
            "added_retry_only": 0,
            "status": "missing_retry_input_copied_base",
        }

    output_combined.parent.mkdir(parents=True, exist_ok=True)

    logging.info("Loading retry file into memory: %s", input_retry)

    retry_map = {}

    with input_retry.open("r") as retry_file:
        for line_number, line in enumerate(retry_file, start=1):
            if not line.strip():
                continue

            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                logging.warning(
                    "Invalid JSON in retry file %s at line %s: %s",
                    input_retry,
                    line_number,
                    exc,
                )
                continue

            retry_map[endpoint_key(row)] = row

    updated = 0
    written = 0
    seen = set()

    logging.info("Combining base file: %s", input_base)
    logging.info("Writing combined output: %s", output_combined)

    with input_base.open("r") as fin, output_combined.open("w") as fout:
        for line_number, line in enumerate(fin, start=1):
            if not line.strip():
                continue

            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                logging.warning(
                    "Invalid JSON in base file %s at line %s: %s",
                    input_base,
                    line_number,
                    exc,
                )
                continue

            key = endpoint_key(row)
            seen.add(key)

            if key in retry_map:
                row = merge_rows(row, retry_map[key])
                updated += 1

            fout.write(json.dumps(row) + "\n")
            written += 1

        retry_only_count = 0

        for key, row in retry_map.items():
            if key not in seen:
                fout.write(json.dumps(row) + "\n")
                written += 1
                retry_only_count += 1

    logging.info("Wrote %s rows to %s", written, output_combined)
    logging.info("Updated %s rows from retry file", updated)
    logging.info("Added %s new retry-only rows", retry_only_count)

    del retry_map
    gc.collect()

    return {
        "written": written,
        "updated": updated,
        "added_retry_only": retry_only_count,
        "status": "ok",
    }


def process_mode(base_path, port, mode):
    base_path = Path(base_path) / mode

    input_base = base_path / f"{port}_filtered.jsonl"
    input_retry = base_path / f"{port}_retries.jsonl"
    output_combined = base_path / f"{port}_final.jsonl"

    logging.info("=" * 80)
    logging.info("Combining results for port %s - %s", port, mode)
    logging.info("Base input: %s", input_base)
    logging.info("Retry input: %s", input_retry)
    logging.info("Combined output: %s", output_combined)

    start_time = time.time()

    summary = combine_results(
        input_base=input_base,
        input_retry=input_retry,
        output_combined=output_combined,
    )

    elapsed_minutes = (time.time() - start_time) / 60

    logging.info(
        "Finished port %s - %s in %.2f minutes",
        port,
        mode,
        elapsed_minutes,
    )

    logging.info("Summary for %s: %s", mode, summary)

    return summary


def main():
    parser = argparse.ArgumentParser(
        description="Merge filtered gRPC results with retry describe results."
    )

    parser.add_argument(
        "--port",
        required=True,
        type=int,
        help="Port to process, for example 15010.",
    )

    parser.add_argument(
        "--base-path",
        required= True,
        help=(
            "Base path for this port. Default: "
            "/mnt/volume_sfo2_01/Results/gRPC-Results/Internet-Scale/<port>"
        ),
    )


    parser.add_argument(
        "--mode",
        choices=["Plaintext", "TLS", "both"],
        default="both",
        help="Which mode to process. Default: both.",
    )

    args = parser.parse_args()

    base_path = Path(args.base_path) / str(args.port)

 
    log_file = base_path / "merge_retries.log"

    setup_logging(str(log_file))

    total_start_time = time.time()

    logging.info("=" * 80)
    logging.info("Starting gRPC combine step")
    logging.info("Port: %s", args.port)
    logging.info("Base path: %s", base_path)
    logging.info("Mode: %s", args.mode)
    logging.info("Log file: %s", log_file)
    logging.info("=" * 80)

    if args.mode == "both":
        modes = ["Plaintext", "TLS"]
    else:
        modes = [args.mode]

    summaries = {}

    for mode in modes:
        summaries[mode] = process_mode(
            base_path=base_path,
            port=args.port,
            mode=mode,
        )

    total_elapsed_minutes = (time.time() - total_start_time) / 60

    logging.info("=" * 80)
    logging.info("Combine step completed in %.2f minutes", total_elapsed_minutes)

    for mode, summary in summaries.items():
        logging.info("Final summary for %s: %s", mode, summary)

    logging.info("=" * 80)


if __name__ == "__main__":
    main()