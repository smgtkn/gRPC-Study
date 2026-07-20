#!/usr/bin/env python3

import argparse
import json
import subprocess
from collections import Counter
from pathlib import Path
import logging
from datetime import datetime, timezone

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


def search_for_service_endpoints(
    port,
    target_product="",
    target_service="",
    base_path=None,
    send_all=False,
    no_filter_by_product_name=False
):
    if target_product == "" or target_service == "":
        raise ValueError("Both target_product and target_service must be provided.")
    base_path = Path(base_path) / str(port) 

    input_files = [
        (base_path / "Plaintext" / f"{port}_final.jsonl", False),
        (base_path / "TLS" / f"{port}_final.jsonl", True),
    ]

    targets = []

    logging.info("Searching for %s in TLS and Plaintext results", target_service)

    for input_file, is_tls in input_files:
        if not input_file.exists():
            logging.warning("Skipping missing file: %s", input_file)
            continue



        with input_file.open("r") as f:
            for line in f:
                try:
                    item = json.loads(line)

                    ip = item.get("ip")
                    grpc_data = item.get("data", {}).get("grpc", {})
                    record_port = grpc_data.get("port", port)

                    attempts = grpc_data.get("result", {}).get("attempts", [])
                    
                    for attempt in attempts:
                        services = attempt.get("services", [])
                        grpc_status = attempt.get('grpc_status', None)
                        grpc_message = attempt.get('grpc_message', None)
                        if (send_all):
                            if(grpc_status is not None or grpc_message is not None):
                                targets.append(
                                        {
                                            "endpoint": f"{ip}:{record_port}",
                                            "service": target_service,
                                            "is_tls": is_tls,
                                        }
                                )
                            break
                        target_product_found = False
                        
                        for service in services:
                            if target_product in service.lower():
                                target_product_found = True
                        if no_filter_by_product_name:
                            target_product_found = True       
                        for service in services:
                            if (
                                target_service.lower() in service.lower()
                                and ip and target_product_found
                            ):
                                targets.append(
                                    {
                                        "endpoint": f"{ip}:{record_port}",
                                        "service": service,
                                        "is_tls": is_tls,
                                    }
                                )
                                break

                except Exception:
                    continue

    # Deduplicate
    seen = set()
    unique_targets = []

    for target in targets:
        key = (
            target["endpoint"],
            target["service"],
            target["is_tls"],
        )

        if key not in seen:
            seen.add(key)
            unique_targets.append(target)

    logging.info("Found %s unique targets with %s active.", len(unique_targets), target_service)

    for target in unique_targets[:5]:
        # make it logging
        logging.info(
            " - %s "
            "service=%s "
            "TLS=%s",
            target['endpoint'],
            target['service'],
            target['is_tls']
        )

    return unique_targets


def check_grpc_endpoints(
    targets,
    method_name,
    import_paths,
    proto_file,
    output_file,
    grpcurl_timeout_seconds=70,
    rpc_input=None
):
    grpc_results = []

    for index, target in enumerate(targets):
        endpoint = target["endpoint"]
        service_name = target["service"]
        is_tls = target["is_tls"]

        method = f"{service_name}/{method_name}"


        cmd = [
            "grpcurl",
            "-H", f"user-agent: {USER_AGENT}",
            "-connect-timeout", "10",
            "-max-time", "60",
        ]

        for p in import_paths:
            cmd.extend(["-import-path", p])
            
        if proto_file:
            cmd.extend(["-proto", proto_file])

        cmd.extend([
            
            "-d", rpc_input if rpc_input else "{}"  # Use provided input or default to empty JSON,
        ])


        if is_tls:
            cmd.append("-insecure")
        else:
            cmd.append("-plaintext")

        cmd.extend([endpoint, method])

        try:
            request_timestamp = datetime.now(timezone.utc).isoformat()
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=grpcurl_timeout_seconds,
            )

            if proc.returncode != 0:
                logging.error(
                    "%s: Error for %s (%s): %s",
                    index,
                    endpoint,
                    "TLS" if is_tls else "Plaintext",
                    proc.stderr.strip(),
                )

            grpc_results.append(
                {
                    "target": endpoint,
                    "service": service_name,
                    "is_tls": is_tls,
                    "method": method,
                    "returncode": proc.returncode,
                    "stdout": proc.stdout.strip(),
                    "stderr": proc.stderr.strip(),
                    "request_timestamp": request_timestamp,
                }
            )
            
            print(grpc_results[-1])

        except subprocess.TimeoutExpired:
            grpc_results.append(
                {
                    "target": endpoint,
                    "service": service_name,
                    "is_tls": is_tls,
                    "method": method,
                    "returncode": -1,
                    "stdout": "",
                    "stderr": "local timeout",
                }
            )

    status_counts = Counter(r["returncode"] for r in grpc_results)

    logging.info("Checked %s targets", len(grpc_results))
    logging.info("Status counts:")

    for code, count in status_counts.most_common():
        logging.info(" - %s: %s", code, count)

    successful = [r for r in grpc_results if r["returncode"] == 0]

    logging.info("\nSuccessful %s responses: %s", method_name, len(successful))

    for row in successful[:5]:
        logging.info(" - %s TLS=%s", row['target'], row['is_tls'])

    output_file = Path(output_file)
    output_file.parent.mkdir(parents=True, exist_ok=True)

    with output_file.open("w") as f:
        for result in grpc_results:
            f.write(json.dumps(result) + "\n")

    logging.info("\nSaved detailed results to %s", output_file)


def main():
    parser = argparse.ArgumentParser(
        description="Run grpcurl requests against discovered gRPC endpoints."
    )

    parser.add_argument("--port", required=True)
    parser.add_argument("--target-product", default="temporal")
    parser.add_argument("--target-service", default="WorkflowService")
    parser.add_argument("--method-name", default="GetClusterInfo")
    parser.add_argument(
    "--import-path",
    action="append",
    default=[],
    help="Proto import path. Can be passed multiple times.",
    )
    parser.add_argument("--send-all", action="store_true") # if True, does not filter the reflection outputs with service name present
                                                       # just sends the request to all grpc endpoints where grpc-status header is present 
    parser.add_argument(
        "--proto-file",
        default="",
    )
    parser.add_argument(
        "--base-path",
        default=None,
        help="Base gRPC results directory.",
    )
    
    parser.add_argument(
        "--rpc-input",
        default=None,
        help="Input JSON for the gRPC method. If not provided, defaults to empty JSON.",
    )
    
    parser.add_argument( "--no-filter-by-product-name", action="store_true", help="If set, do not filter the reflection outputs by product name."
    )

    args = parser.parse_args()
    output_file = Path(args.base_path) / args.port / f"{args.port}_auth_test_{args.target_product}.jsonl"
    log_file =  Path(args.base_path) / str(args.port) / "run_product_specific_requests.log"
    setup_logging(str(log_file))
    
    
    logging.info("=" * 80)
    logging.info("Starting product-specific gRPC requests")
    logging.info("Port: %s", args.port)
    logging.info("Base path: %s", args.base_path)
    logging.info("Target product: %s", args.target_product)
    logging.info("Target service: %s", args.target_service)
    logging.info("Method name: %s", args.method_name)
    logging.info("Import path: %s", args.import_path)
    logging.info("Proto file: %s", args.proto_file)
    logging.info("Output file: %s", output_file)
    logging.info("Log file: %s", log_file)
    logging.info("=" * 80)
    
    targets = search_for_service_endpoints(
        port=args.port,
        target_product=args.target_product,
        target_service=args.target_service,
        base_path=args.base_path,
        send_all=args.send_all,
        no_filter_by_product_name=args.no_filter_by_product_name
    )

    check_grpc_endpoints(
        targets=targets,
        method_name=args.method_name,
        import_paths=args.import_path if args.import_path else ["./api"],
        proto_file=args.proto_file,
        output_file=output_file,
        rpc_input=args.rpc_input
    )
    logging.info("Product-specific gRPC requests completed")


if __name__ == "__main__":
    main()