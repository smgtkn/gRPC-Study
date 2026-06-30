#!/usr/bin/env python3

import argparse
import json
import logging
import os
import subprocess
from pathlib import Path
from typing import Dict, Any


# Retries the gRPC service descriptions for entries that had errors in the original scan results, potentially due to timeouts.
# Creates new output files with the retried service descriptions while preserving the original data. 
# Output files are named {port}_retries.jsonl in the same directory as the input files.

#### EXAMPLE USAGE:
# python3 retry_grpc_describe.py \
#   --port 15010 \
#   --base-path /mnt/volume_sfo2_01/Results/gRPC-Results/Internet-Scale/ \
#   --timeout 50 \


USER_AGENT = (
    "UMD-gRPC-Research "
    "(academic gRPC measurement; https://www.cs.umd.edu/~stekin/scan/; "
    "contact: baddatalab@umd.edu)"
)


def setup_logging(log_file: str) -> None:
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


def retry_grpc_describe(
    ip: str,
    port: int,
    service_name: str,
    use_tls: bool,
    timeout: int = 15,
) -> Dict[str, Any]:
    address = f"{ip}:{port}"

    cmd = [
        "grpcurl",
        "-plaintext" if not use_tls else "-insecure",
        f"-max-time={timeout}",
        "-H",
        f"user-agent: {USER_AGENT}",
        address,
        "describe",
        service_name,
    ]

    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout + 2,
        )

        if result.returncode == 0:
            return {"descriptor": result.stdout.strip()}

        error_msg = result.stderr.strip() if result.stderr else f"Exit code: {result.returncode}"
        return {"error": error_msg}

    except subprocess.TimeoutExpired:
        return {"error": f"Timeout after {timeout}s"}

    except Exception as exc:
        return {"error": str(exc)}


def get_service_descriptions(entry: Dict[str, Any]):
    try:
        attempts = entry["data"]["grpc"]["result"]["attempts"]

        attempt_index = 1 if len(attempts) == 2 else 0

        return attempts[attempt_index].get("service_descriptions", {})

    except (KeyError, IndexError, TypeError):
        return None


def process_jsonl_file(
    input_path: str,
    output_path: str,
    is_tls: bool,
    base_port: int,
    timeout: int = 15,
) -> tuple[int, int, int, int]:
    total_entries = 0
    entries_with_errors = 0
    successful_retries = 0
    failed_retries = 0

    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    logging.info("Input file: %s", input_path)
    logging.info("Output file: %s", output_path)
    logging.info("TLS mode: %s", is_tls)

    with open(input_path, "r") as infile, open(output_path, "w") as outfile:
        for line_number, line in enumerate(infile, start=1):
            if not line.strip():
                continue

            total_entries += 1

            try:
                entry = json.loads(line)
                ip = entry.get("ip")

                if not ip:
                    logging.warning("Entry %s: missing IP", line_number)
                    continue

                service_descriptions = get_service_descriptions(entry)

                if not isinstance(service_descriptions, dict):
                    continue

                services_with_errors = []

                for service_name, desc_data in service_descriptions.items():
                    if isinstance(desc_data, dict) and "error" in desc_data:
                        services_with_errors.append(service_name)

                if services_with_errors:
                    entries_with_errors += 1

                    logging.info(
                        "Entry %s: %s has %s services with errors",
                        total_entries,
                        ip,
                        len(services_with_errors),
                    )

                    for service_name in services_with_errors:
                        result = retry_grpc_describe(
                            ip=ip,
                            port=base_port,
                            service_name=service_name,
                            use_tls=is_tls,
                            timeout=timeout,
                        )

                        if "descriptor" in result:
                            service_descriptions[service_name] = result
                            successful_retries += 1

                            logging.info(
                                "Retry successful: ip=%s service=%s tls=%s",
                                ip,
                                service_name,
                                is_tls,
                            )
                        else:
                            failed_retries += 1

                            logging.info(
                                "Retry failed: ip=%s service=%s tls=%s error=%s",
                                ip,
                                service_name,
                                is_tls,
                                result.get("error"),
                            )

                    outfile.write(json.dumps(entry) + "\n")

            except json.JSONDecodeError as exc:
                logging.warning(
                    "Entry %s: invalid JSON: %s",
                    line_number,
                    exc,
                )
                continue

            except Exception as exc:
                logging.error(
                    "Entry %s: error processing: %s",
                    line_number,
                    exc,
                )
                continue

    logging.info("Total entries: %s", total_entries)
    logging.info("Entries with errors: %s", entries_with_errors)
    logging.info("Successful per-service retries: %s", successful_retries)
    logging.info("Failed per-service retries: %s", failed_retries)

    return total_entries, entries_with_errors, successful_retries, failed_retries


def main():
    parser = argparse.ArgumentParser(
        description="Retry failed gRPC service descriptions from zgrab2 JSONL results."
    )

    parser.add_argument(
        "--port",
        type=int,
        required=True,
        help="Port to process, for example 443 or 15010.",
    )

    parser.add_argument(
        "--base-path",
        required=True,
        help=(
            "Base path for this port. "
        ),
    )

    parser.add_argument(
        "--timeout",
        type=int,
        default=50,
        help="grpcurl timeout in seconds.",
    )



    args = parser.parse_args()
    port = str(args.port)
    base_path = Path(args.base_path)
    log_file = base_path / port / "retry_grpc_describe.log"

    setup_logging(str(log_file))

    plaintext_dir = base_path / port / "Plaintext"
    tls_dir = base_path / port / "TLS"

    input_plaintext = plaintext_dir / f"{port}.jsonl"
    output_plaintext = plaintext_dir / f"{port}_retries.jsonl"

    input_tls = tls_dir / f"{port}.jsonl"
    output_tls = tls_dir / f"{port}_retries.jsonl"

    logging.info("=" * 80)
    logging.info("Processing gRPC JSONL files to retry failed service descriptions")
    logging.info("Port: %s", port)
    logging.info("Base path: %s", base_path)
    logging.info("Timeout: %s seconds", args.timeout)
    logging.info("Log file: %s", log_file)
    logging.info("=" * 80)

    logging.info("[1/2] Processing Plaintext: %s", input_plaintext)

    if input_plaintext.exists():
        process_jsonl_file(
            input_path=str(input_plaintext),
            output_path=str(output_plaintext),
            is_tls=False,
            base_port=port,
            timeout=args.timeout,
        )

        logging.info("Plaintext output saved to: %s", output_plaintext)
    else:
        logging.error("Plaintext file not found: %s", input_plaintext)

    logging.info("[2/2] Processing TLS: %s", input_tls)

    if input_tls.exists():
        process_jsonl_file(
            input_path=str(input_tls),
            output_path=str(output_tls),
            is_tls=True,
            base_port=port,
            timeout=args.timeout,
        )

        logging.info("TLS output saved to: %s", output_tls)
    else:
        logging.error("TLS file not found: %s", input_tls)

    logging.info("=" * 80)
    logging.info("Processing completed")
    logging.info("=" * 80)


if __name__ == "__main__":
    main()
    
    
    
