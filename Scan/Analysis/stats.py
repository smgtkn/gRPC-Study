import json
import sys
import argparse
from collections import Counter

def analyze_grpc_exposure(file_path):
    successful_reflection_ips = set()
    successful_grpc_ips = set()
    service_counter = Counter()
    error_counter = Counter()
    total_ips = 0
    
    # Standard services to exclude from the "Known Products" count
    excluded_keywords = ["grpc.reflection", "grpc.health"]
    
    try:
        with open(file_path, 'r') as f:
            for line in f:
                try:
                    record = json.loads(line)
                    total_ips += 1
                    ip = record.get("ip")
                    grpc_data = record.get("data", {}).get("grpc", {})
                    attempts = grpc_data.get("result", {}).get("attempts", [])
                    error_seen = 0
                    
                    for attempt in attempts:
                        # 1. Check for success and list services
                        services = attempt.get("services", [])
                        if services and "error" not in attempt:
                            successful_reflection_ips.add(ip)
                            for service in services:
                                if not any(kw in service.lower() for kw in excluded_keywords):
                                    service_counter[service] += 1
                        
                        # 2. Capture and categorize errors
                        if "error" in attempt:
                            # Strip specific details (IPs/Ports) for clean grouping
                            err_msg = attempt["error"].split(":")[0]
                            if "dialing IP" in attempt["error"]:
                                err_msg = "rate limit / timeout during dial"
                            error_counter[err_msg] += 1
                            error_seen +=1
                    if(error_seen<1):
                        successful_grpc_ips.add(ip)
                        
                            
                                    
                except json.JSONDecodeError:
                    continue
    except FileNotFoundError:
        print(f"Error: File '{file_path}' not found.")
        sys.exit(1)

    return total_ips, len(successful_grpc_ips), len(successful_reflection_ips), service_counter, error_counter

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Analyze gRPC reflection and error distributions.")
    parser.add_argument("file_path", help="Path to the JSON log file.")
    args = parser.parse_args()

    total, success_count_grpc, success_count, services, errors = analyze_grpc_exposure(args.file_path)

    print(f"{'='*50}")
    print(f"gRPC EMPIRICAL SECURITY ANALYSIS")
    print(f"{'='*50}")
    print(f"Total IPs Probed:           {total}")
    print(f"Successful gRPC:            {success_count_grpc}")
    print(f"Successful Reflection:      {success_count}")
    print(f"Total Service Instances:    {sum(services.values())}")
    
    print(f"\n[+] TOP EXPOSED PRODUCTION SERVICES")
    for service, count in services.most_common(15):
        print(f" - {service:<45} | {count} hits")

    print(f"\n[-] ERROR DISTRIBUTION REPORT")
    for error, count in errors.most_common():
        print(f" - {error:<45} | {count} occurrences")