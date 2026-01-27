import json
import sys
import argparse
import os
import glob
from collections import Counter

def analyze_grpc_directory(directory_path):
    # Sets to track unique IPs across ALL files
    successful_reflection_ips = set()
    successful_grpc_ips = set()
    grpc_related_headers_not_present = set()
    service_counter = Counter()
    error_counter = Counter()
    total_ips = 0
    
    excluded_keywords = ["grpc.reflection", "grpc.health"]
    
    # Find all .json files in the specified directory
    json_pattern = os.path.join(directory_path, "*.jsonl")
    file_list = glob.glob(json_pattern)
    
    if not file_list:
        print(f"Warning: No .json files found in {directory_path}")
        return 0, 0, 0, service_counter, error_counter

    for file_path in file_list:
        try:
            with open(file_path, 'r') as f:
                for line in f:
                    try:
                        record = json.loads(line)
                        total_ips += 1
                        ip = record.get("ip")
                        grpc_data = record.get("data", {}).get("grpc", {})
                        attempts = grpc_data.get("result", {}).get("attempts", [])
                        
                        error_seen_in_record = False
                        
                        for attempt in attempts:
                            # 1. Reflection Success Logic
                            services = attempt.get("services", [])
                            if services and "error" not in attempt:
                                successful_reflection_ips.add(ip)
                                for service in services:
                                    if not any(kw in service.lower() for kw in excluded_keywords):
                                        service_counter[service] += 1
                            
                            # 2. Error Categorization
                            if "error" in attempt:
                                error_seen_in_record = True
                                # Clean error string for reporting
                                err_msg = attempt["error"].split(":")[0]
                                if "dialing IP" in attempt["error"]:
                                    err_msg = "rate limit / timeout during dial"
                                error_counter[err_msg] += 1
                                
                            # 3. grpc-status or grpc-message headers present
                            trailers=attempt.get('trailers',{})
                            headers=attempt.get('headers',{})
                            
                            if 'grpc-status' in headers or 'grpc-status' in trailers or \
                            'grpc-message' in headers or 'grpc-message' in trailers:
                                successful_grpc_ips.add(ip)
                            else: # validity check, were there any responses with listed services where grpc related headers were not present?
                                if services and "error" not in attempt:
                                    grpc_related_headers_not_present.add(ip)
                                    

                        # # 3. Successful gRPC (No errors in any attempt for this IP)
                        # if not error_seen_in_record:
                        #     successful_grpc_ips.add(ip)
                                        
                    except json.JSONDecodeError:
                        continue
        except Exception as e:
            print(f"Error reading {file_path}: {e}")

    return total_ips, len(successful_grpc_ips), len(successful_reflection_ips), service_counter, error_counter, len(grpc_related_headers_not_present)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Analyze all gRPC JSON logs in a directory.")
    parser.add_argument("dir_path", help="Path to the directory containing JSON files.")
    args = parser.parse_args()

    if not os.path.isdir(args.dir_path):
        print(f"Error: '{args.dir_path}' is not a valid directory.")
        sys.exit(1)

    total, success_grpc, success_refl, services, errors, wrong_headers = analyze_grpc_directory(args.dir_path)

    print(f"{'='*55}")
    print(f"gRPC MULTI-FILE SECURITY ANALYSIS")
    print(f"{'='*55}")
    print(f"Total Records Processed:     {total}")
    print(f"Unique Successful gRPC IPs:  {success_grpc}")
    print(f"Services listed but grpc headers not present:   {wrong_headers}")
    print(f"Unique Reflection Successes: {success_refl}")
    print(f"Total Unique Service Hits:   {sum(services.values())}")
    
    print(f"\n[+] TOP EXPOSED PRODUCTION SERVICES (AGGREGATED)")
    for service, count in services.most_common(15):
        print(f" - {service:<45} | {count} hits")

    print(f"\n[-] ERROR DISTRIBUTION (ACROSS ALL FILES)")
    for error, count in errors.most_common():
        print(f" - {error:<45} | {count} occurrences")