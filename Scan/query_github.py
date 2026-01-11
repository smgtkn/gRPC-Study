import requests
import time

# --- CONFIGURATION ---
GITHUB_TOKEN = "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"

# Add your discovered package and service names here
TARGETS = [
    {"package": "grpc.health.v1", "service": "Health"},
]
def get_repo_stars(repo_url, headers):
    try:
        response = requests.get(repo_url, headers=headers)
        if response.status_code == 200:
            return response.json().get('stargazers_count', 0)
    except:
        return 0
    return 0

def find_proto_on_github(package, service):
    # This specifically searches for:
    # 1. The package declaration: package name;
    # 2. The service declaration: service Name
    # 3. Restricted to .proto files
    query = f'"package {package}" "service {service}" extension:proto'
    url = f"https://api.github.com/search/code?q={query}"
    
    headers = {
        "Authorization": f"token {GITHUB_TOKEN}",
        "Accept": "application/vnd.github.v3+json"
    }

    print(f"🔍 Querying: {query}")
    
    response = requests.get(url, headers=headers)
    
    if response.status_code == 200:
        items = response.json().get('items', [])
        if not items:
            print(f"❌ No exact match for {package}.{service}")
            return None

        matches = []
        # Fetch stars for the top results to find the most "reputable" source
        for item in items[:5]:
            repo_info = item['repository']
            stars = get_repo_stars(repo_info['url'], headers)
            matches.append({
                "repo": repo_info['full_name'],
                "file": item['name'],
                "stars": stars,
                "url": item['html_url'],
                "raw_url": item['html_url'].replace("github.com", "raw.githubusercontent.com").replace("/blob/", "/")
            })

        # Sort by stars descending
        matches.sort(key=lambda x: x['stars'], reverse=True)
        return matches[0]
    
    elif response.status_code == 403:
        print("⚠️ Rate limit or Auth issue. Sleeping...")
        time.sleep(30)
        return None
    else:
        print(f"Error: {response.status_code}")
        return None

if __name__ == "__main__":
    for target in TARGETS:
        winner = find_proto_on_github(target['package'], target['service'])
        if winner:
            print(f"🏆 TOP MATCH: {winner['repo']} ({winner['stars']} stars)")
            print(f"📂 File: {winner['file']}")
            print(f"🔗 Link: {winner['url']}")
            print(f"💾 Raw Download: {winner['raw_url']}\n")
        time.sleep(2) # Respect GitHub API limits