import json
import requests
import time
import re
import hashlib
import argparse
import os
from config import GITHUB_TOKEN

HEADERS = {"Authorization": f"token {GITHUB_TOKEN}", "Accept": "application/vnd.github.v3+json"}

def clean_type(type_name):
    type_name = type_name.replace('stream', '').strip()
    return type_name.split('.')[-1]

def extract_rpc_details(schema_text):
    pattern = r'rpc\s+(\w+)\s*\(([^)]+)\)\s*returns\s*\(([^)]+)\)'
    matches = re.findall(pattern, schema_text)
    return [(m[0], clean_type(m[1]), clean_type(m[2])) for m in matches]

def get_signature(service_name, rpc_details):
    rpc_details.sort(key=lambda x: x[0])
    rpc_string = "|".join([f"{m}({req})->{res}" for m, req, res in rpc_details])
    return hashlib.md5(f"{service_name}|{rpc_string}".encode()).hexdigest()

def github_request_with_retry(url, headers, max_retries=5):
    retries = 0
    while retries < max_retries:
        response = requests.get(url, headers=headers)
        if response.status_code == 200:
            return response
        if response.status_code in [403, 429]:
            wait_time = int(response.headers.get("Retry-After", 60))
            print(f"    [!] Rate limit. Waiting {wait_time}s...")
            time.sleep(wait_time)
            retries += 1
            continue
        time.sleep(5)
        retries += 1
    return response

def get_repo_stars(repo_full_name):
    url = f"https://api.github.com/repos/{repo_full_name}"
    response = github_request_with_retry(url, HEADERS)
    if response and response.status_code == 200:
        return response.json().get('stargazers_count', 0)
    return 0

def search_strict(service_name,rpc_details):
    if not rpc_details:
        return None
    if service_name.count(".") < 1:
       return None
    
    package_name = service_name.split(".")[0]
    base_service_name = service_name.split(".")[-1]
    method, req, res = max(rpc_details, key=lambda x: len(x[0]) + len(x[1]) + len(x[2]))
    
    query = f"\"package {package_name}\" \"service {base_service_name}\" \"rpc {method}\" \"({req})\" \"returns\" \"({res})\" extension:proto"
    url = f"https://api.github.com/search/code?q={query}&sort=stars"
    
    response = github_request_with_retry(url, HEADERS)
    if not response or response.status_code != 200: 
        return None
    
    items = response.json().get('items', [])
    
    for item in items:
        repo_info = item['repository']
        full_name = repo_info['full_name']
        real_stars = get_repo_stars(full_name)
        
        return {
            "repo_name": full_name,
            "url": repo_info['html_url'],
            "stars": real_stars,
            "matched_via": f"Full RPC: {method}({req})->{res}",
            "search": 'STRICT'
        }
    return None

def search_flexible(service_name, rpc_details):
    if not rpc_details:
        return None

    base_service_name = service_name.split(".")[-1]
    # Pick the longest method signature to increase search specificity
    method, req, res = max(rpc_details, key=lambda x: len(x[0]) + len(x[1]) + len(x[2]))
    
    query = f"\"service {base_service_name}\" \"rpc {method}\" \"({req})\" \"returns\" \"({res})\" extension:proto"
    url = f"https://api.github.com/search/code?q={query}&sort=stars"
    
    response = github_request_with_retry(url, HEADERS)
    if not response or response.status_code != 200: 
        return None
    
    items = response.json().get('items', [])
    
    for item in items:
        repo_info = item['repository']
        full_name = repo_info['full_name']
        real_stars = get_repo_stars(full_name)
        
        return {
            "repo_name": full_name,
            "url": repo_info['html_url'],
            "stars": real_stars,
            "matched_via": f"Cleaned RPC: {method}({req})->{res}",
            "search": 'FLEXIBLE'
        }
    return None

def run_recon_flexible(input_file, output_file):
    if not os.path.exists(input_file):
        print(f"[!] Input file {input_file} not found.")
        return

    results_found = 0
    seen_signatures = {}
    
    with open(output_file, 'w') as out:
        with open(input_file, 'r') as f:
            for line in f:
                try:
                    data = json.loads(line)
                    service = data['service']
                    rpc_details = extract_rpc_details(data['schema'])
                    sig = get_signature(service, rpc_details)
                    
                    if sig in seen_signatures:
                        match = seen_signatures[sig]
                    else:
                        print(f"[*] Analyzing {service}... STRICT search")
                        match = search_strict(service, rpc_details)
                        if not match:
                            print(f"[*] No STRICT match. FLEXIBLE search...")
                            match = search_flexible(service, rpc_details)
                        seen_signatures[sig] = match
                        time.sleep(5) # Delay to respect search API limits
                    
                    if match:
                        data['github_match'] = match
                        out.write(json.dumps(data) + "\n")
                        out.flush()
                        results_found += 1
                        print(f"    [MATCH] {service} -> {match['repo_name']} ({match['stars']} stars)")
                    else:
                        print(f"    [SKIP] No repo found.")
                except Exception as e:
                    print(f"    [ERROR] Skipping line: {e}")

    print(f"\n[DONE] Saved {results_found} matches to {output_file}.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Recon gRPC services against GitHub code search.")
    parser.add_argument("--in", dest="input_path", default="../described_services.jsonl", help="Input .jsonl file with schemas")
    parser.add_argument("--out", dest="output_path", default="verified_github_matches.jsonl", help="Output .jsonl file for matches")
    args = parser.parse_args()
    
    run_recon_flexible(args.input_path, args.output_path)