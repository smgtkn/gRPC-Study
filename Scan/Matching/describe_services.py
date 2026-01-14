import json
import subprocess
import os
import glob
import argparse

def describe_and_save(directory_path, output_file, port, timeout, insecure_tls):
    # Setup output file
    if os.path.exists(output_file): os.remove(output_file)
    
    # Matching .jsonl files as per your latest snippet
    json_files = glob.glob(os.path.join(directory_path, "*.jsonl"))
    
    for file_path in json_files:
        print(f"[*] Processing file: {file_path}")
        with open(file_path, 'r') as f:
            for line in f:
                try:
                    record = json.loads(line)
                    ip = record.get("ip")
                    target = f"{ip}:{port}"
                    grpc_data = record.get("data", {}).get("grpc", {})
                    
                    # Extract services from attempts
                    services = []
                    for attempt in grpc_data.get("result", {}).get("attempts", []):
                        if "services" in attempt:
                            services = attempt["services"]
                            break

                    for service in services:
                        # Skip standard internal gRPC services
                        if any(kw in service.lower() for kw in ["grpc.reflection", "grpc.health"]):
                            continue
                        
                        print(f"    [+] Describing {service} @ {ip}")
                        
                        # Build command based on TLS preference
                        base_cmd = ["grpcurl", "-plaintext"] if not insecure_tls else ["grpcurl", "-insecure"]
                        cmd = base_cmd + [target, "describe", service]
                        
                        try:
                            res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
                            schema = res.stdout if res.returncode == 0 else f"Error: {res.stderr.strip()}"
                            
                            # Log result to output file
                            with open(output_file, 'a') as out:
                                json.dump({
                                    "ip": ip, 
                                    "port": port, 
                                    "insecure_tls": insecure_tls, 
                                    "service": service, 
                                    "schema": schema
                                }, out)
                                out.write("\n")
                                
                        except subprocess.TimeoutExpired:
                            print(f"    [!] Timeout on {ip}. Skipping all remaining services for this IP.")
                            # Break the service loop to skip this IP entirely for this record
                            break 
                            
                except Exception as e:
                    print(f"    [!] Unexpected error processing record: {e}")
                    continue

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Describe gRPC services from scan results and skip timed-out IPs.")
    parser.add_argument("dir", help="Directory containing .jsonl scan results")
    parser.add_argument("--out", default="described_services.jsonl", help="Output JSONL file")
    parser.add_argument("--port", default="50051", help="Target gRPC port")
    parser.add_argument("--timeout", type=int, default=10, help="Timeout in seconds")
    parser.add_argument("--insecure-tls", action='store_true', help="Use -insecure instead of -plaintext")
    args = parser.parse_args()
    
    describe_and_save(args.dir, args.out, args.port, args.timeout, args.insecure_tls)