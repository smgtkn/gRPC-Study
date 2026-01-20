import json
from collections import Counter
import argparse
import os

def analyze_results(input_file):
    if not os.path.exists(input_file):
        print(f"[!] File {input_file} not found.")
        return

    unique_ips = set()
    repo_urls = Counter()

    with open(input_file, 'r') as f:
        for line in f:
            try:
                data = json.loads(line)


                # Track unique repo URLs and IPs
                github_match = data.get('github_match')
                ip = data.get('ip')
                if github_match and ip:
                   
                    url = github_match.get('url')
                    if ip not in unique_ips and url:
                        unique_ips.add(ip)
                        repo_urls[url] += 1
                        
            except json.JSONDecodeError:
                continue

    print(f"--- Analysis Results for {input_file} ---")
    print(f"Total Unique IPs: {len(unique_ips)}")
    print("\nUnique Repository URLs | Unique IP counts")
    for url, count in repo_urls.most_common():
        print(f"{url}:  {count}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Analyze gRPC-GitHub matches.")
    parser.add_argument("file", help="The .jsonl file to analyze")
    args = parser.parse_args()
    
    analyze_results(args.file)