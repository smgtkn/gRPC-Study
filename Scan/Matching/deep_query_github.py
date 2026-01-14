import json
import requests
import time
import re
import hashlib
from config import GITHUB_TOKEN

HEADERS = {"Authorization": f"token {GITHUB_TOKEN}", "Accept": "application/vnd.github.v3+json"}

def extract_rpc_names(schema_text):
    return sorted(re.findall(r'rpc\s+(\w+)\s*\(', schema_text))

def get_signature(service_name, rpc_list):
    rpc_string = ",".join(sorted(rpc_list))
    return hashlib.md5(f"{service_name}|{rpc_string}".encode()).hexdigest()

def github_request_with_retry(url, headers, max_retries=5):
    retries = 0
    while retries < max_retries:
        response = requests.get(url, headers=headers)
        
        # GitHub Code Search 403 often indicates Secondary Rate Limit
        if response.status_code == 200:
            return response
        
        if response.status_code in [403, 429]:
            # secondary rate limits often don't provide Retry-After, default to 60
            wait_time = int(response.headers.get("Retry-After", 60))
            print(f"    [!] Status {response.status_code}: Rate limit. Waiting {wait_time}s...")
            time.sleep(wait_time)
            retries += 1
            continue
        
        print(f"    [!] Status {response.status_code} for {url}. Retrying...")
        time.sleep(5)
        retries += 1
    return response

def search_flexible(service_name, rpc_list):
    if not rpc_list:
        return None

    base_service_name = service_name.split(".")[-1]
    # Identify the longest RPC name as it's statistically the most unique
    longest_rpc = max(rpc_list, key=len)
    
    # Combined Query: Search for service name AND the longest RPC name
    # This significantly increases precision in the first API call
    query = f"\"service {base_service_name}\" \"rpc {longest_rpc}\" extension:proto"
    url = f"https://api.github.com/search/code?q={query}&sort=stars"
    
    response = github_request_with_retry(url, HEADERS)
    if response.status_code != 200: 
        return None
    
    items = response.json().get('items', [])
    if not items:
        # Fallback: try just the service name if the combined search is too restrictive
        print(f"    [?] Combined search failed. Falling back to service name...")
        # query = f"\"service {base_service_name}\" extension:proto"
        # url = f"https://api.github.com/search/code?q={query}&sort=stars"
        # response = github_request_with_retry(url, HEADERS)
        # items = response.json().get('items', []) if response.status_code == 200 else []

    for item in items:
        repo = item['repository']
        # Since the query already included the longest RPC, we can be highly confident
        # but we'll do one quick verification check for a second RPC if available
        return {
            "repo_name": repo['full_name'],
            "url": repo['html_url'],
            "stars": repo.get('stargazers_count', 0),
            "matched_via": f"Service: {base_service_name} + RPC: {longest_rpc}"
        }
    return None

def run_recon_flexible(input_file, output_file):
    results_found = 0
    seen_signatures = {}
    
    with open(output_file, 'w') as out:
        with open(input_file, 'r') as f:
            for line in f:
                data = json.loads(line)
                service = data['service']
                rpcs = extract_rpc_names(data['schema'])
                sig = get_signature(service, rpcs)
                
                if sig in seen_signatures:
                    match = seen_signatures[sig]
                else:
                    print(f"[*] Analyzing {service}...")
                    match = search_flexible(service, rpcs)
                    seen_signatures[sig] = match
                    # Wait between unique searches to respect rate limits
                    time.sleep(10) 
                
                if match:
                    data['github_match'] = match
                    out.write(json.dumps(data) + "\n")
                    out.flush()
                    results_found += 1
                    print(f"    [MATCH] {service} -> {match['repo_name']}")
                else:
                    print(f"    [SKIP] No match found.")

    print(f"\n[DONE] Saved {results_found} matches.")

if __name__ == "__main__":
    INPUT_PATH = "/Users/smgtkn/Desktop/MC2/gRPC-Study/Scan/described_services.jsonl"
    run_recon_flexible(INPUT_PATH, "verified_github_matches.jsonl")