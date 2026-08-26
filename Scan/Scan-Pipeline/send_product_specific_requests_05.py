import argparse
import cmd
import os
import json
import logging
from pathlib import Path
from datetime import datetime, timezone
import subprocess
import re
from collections import defaultdict


GRPC_CODE_RE = re.compile(r"Code:\s*([A-Za-z_]+)")


USER_AGENT = "REMOVED FOR PRIVACY"


def extract_grpc_status(stderr):
    m = GRPC_CODE_RE.search(stderr)
    return m.group(1) if m else None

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

        


def send_product_specific_request(rpc_dict, entry, port):
    ip_coverage = entry.get("total_ip_coverage", 0)

    if ip_coverage < 1:
        return None
    

    matches = entry.get("matches", [])

    # Select the highest-priority matching product
    highest = None
    highest_priority = -1

    for match in matches:
        product = match["product"]
        info = rpc_dict.get(product)

        if info and info.get("priority", -1) > highest_priority:
            highest = info
            highest_priority = info["priority"]

    if highest is None:
        return None
    # if ip_coverage < 1 and  highest['product'] not in PRODUCT_WITH_STRONG_SIGNATURE :
    #     return None

    endpoint = entry["ip"]

    if ":" not in endpoint:
        endpoint = f"{endpoint}:{port}"

    method = f'{highest["service_match"]}/{highest["method"]}'
    # #TESTTT
    # return {"product": highest["product"]}
    if highest["product"] != "sonic":
        return None
    cmd = [
        "grpcurl",
        "-H", f"user-agent: {USER_AGENT}",
        "-connect-timeout", "15",
        "-max-time", "60",
    ]
    # Product-specific headers
    if highest["product"] == "dapr":
        cmd.extend([
            "-H",
            "dapr-app-id: doesnotexist5gLf2o9",
        ])

    for path in highest.get("import_paths", []):
        cmd.extend(["-import-path", path])

    proto = highest.get("proto")
    if proto!= "":
        cmd.extend(["-proto", proto])
    if highest.get("data")!= {}:
        cmd.extend([
            "-d",
            json.dumps(highest.get("data"))
        ])

    if entry.get("is_tls", False):
        cmd.append("-insecure")
    else:
        cmd.append("-plaintext")

    cmd.extend([endpoint, method])

    logging.info("Running: %s", " ".join(cmd))

    request_timestamp = datetime.now(timezone.utc).isoformat()

    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=70,
        )
        
        grpc_status = extract_grpc_status(proc.stderr)

        result = {
            "target": endpoint,
            "product": highest["product"],
            "service": highest["service_match"],
            "method": highest["method"],
            "priority": highest["priority"],
            "is_tls": entry.get("is_tls", False),
            "returncode": proc.returncode,
            "stdout": proc.stdout.strip(),
            "stderr": proc.stderr.strip(),
            "grpc_status": grpc_status,
            "request_timestamp": request_timestamp,
        }

        return result

    except subprocess.TimeoutExpired:
        logging.error("%s: timed out", endpoint)

        return {
            "target": endpoint,
            "product": highest["product"],
            "service": highest["service_match"],
            "method": highest["method"],
            "priority": highest["priority"],
            "is_tls": entry.get("is_tls", False),
            "returncode": -1,
            "stdout": "",
            "stderr": "local timeout",
            "grpc_status": None,
            "request_timestamp": request_timestamp,
        }
               
    
def send_product_specific_request_test(rpc_dict):
    for product, entry in rpc_dict.items():
        
        print(f"Processing product: {entry['product']}")
        target = entry.get("test_target")
        method = f'{entry["service_match"]}/{entry["method"]}'
            
       

        cmd = [
            "grpcurl",
            "-H", f"user-agent: {USER_AGENT}",
            "-connect-timeout", "15",
            "-max-time", "60",
        ]

        for path in entry.get("import_paths", []):
            cmd.extend(["-import-path", path])

        proto = entry.get("proto")
        if proto!= "":
            cmd.extend(["-proto", proto])
        if entry.get("data")!= {}:
            cmd.extend([
                "-d",
                json.dumps(entry.get("data"))
            ])

        if entry.get("is_tls", False):
            cmd.append("-insecure")
        else:
            cmd.append("-plaintext")

        cmd.extend([target,method])

        logging.info("Running: %s", " ".join(cmd))

        request_timestamp = datetime.now(timezone.utc).isoformat()

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=70,
            )
            
            
            grpc_status = extract_grpc_status(proc.stderr)
            if proc.returncode == 0:
                grpc_status = "OK"
            result = {
                "target": target,
                "product": entry["product"],
                "service": entry["service_match"],
                "method": entry["method"],
                "priority": entry["priority"],
                "returncode": proc.returncode,
                "stdout": proc.stdout.strip(),
                "stderr": proc.stderr.strip(),
                "grpc_status": grpc_status,
                "request_timestamp": request_timestamp,
            }

            logging.info("Result: %s", json.dumps(result, indent=2))

        except subprocess.TimeoutExpired:
            logging.error("%s: timed out", target)

            result = {
                "target": target,
                "product": entry["product"],
                "service": entry["service_match"],
                "method": entry["method"],
                "priority": entry["priority"],
                "returncode": -1,
                "stdout": "",
                "stderr": "local timeout",
                "grpc_status": None,
                "request_timestamp": request_timestamp,
            }
            logging.error("Result: %s", json.dumps(result, indent=2))
            
            

def main():

    
    parser = argparse.ArgumentParser(
        description="Invoke the low-impact RPCs to test authentication configurations of the targets"
    )

    parser.add_argument("--base-path", required=True, help="Path to the input JSONL file containing gRPC scan results (_final.jsonl)")
    parser.add_argument("--port", required = True, help = "Port number to filter the input file")
    parser.add_argument("--rpc-dict-path",required = True, help = "Path to the RPC dictionary JSON file to create the requests from")
    args = parser.parse_args()
    port = args.port
    
    rpc_dict = json.load(open(args.rpc_dict_path, "r")) 
   
    base_path = os.path.join(args.base_path, port)
    setup_logging(os.path.join(base_path, "product_requests.log"))
    
    for mode in ["Plaintext", "TLS"]:
        product_results = defaultdict(list)
        input_file = os.path.join(base_path, mode , f"{port}_matched_results.jsonl")
        data = json.load(open(input_file, "r"))
        
        # send_product_specific_request_test(rpc_dict)
        for item in data:
            try:
                result = send_product_specific_request(rpc_dict, item, port)     
                if result is not None:
                     product_results[result["product"]].append(result)  
               
            except Exception as e:
                logging.error(f"Error processing {item}. Error: {e}")
                continue
        
        output_dir = os.path.join(base_path, mode )
        for product, results in product_results.items():
            filename = product.lower().replace(" ", "_") + "_auth_test.jsonl"
            outfile = os.path.join(output_dir, filename)
            if product!= "sonic" or mode !="TLS":
                continue
            
            with open(outfile, "w") as f:
                for result in results:
                    f.write(json.dumps(result) + "\n")

            logging.info("Saved %d results to %s", len(results), outfile)
                
if __name__ == "__main__":
    main()