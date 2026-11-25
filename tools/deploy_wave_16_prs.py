import os
import csv
import subprocess
import requests
from dotenv import load_dotenv

load_dotenv()
token = os.environ.get("GITHUB_TOKEN")
headers = {"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"}

NETWORKS = [
    ("ancient8", "Ancient8"),
    ("apechain", "ApeChain"),
    ("astar", "Astar"),
    ("bevm", "BEVM"),
    ("cronos", "Cronos"),
]

SETTLEMENT_WALLET = "0x8366bCe3a2D379De7656D7A67015789FaF999f20"
REPO_DIR = os.path.abspath("scratch/chain-love")

def run(cmd, cwd=REPO_DIR):
    res = subprocess.run(cmd, shell=True, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed ({cmd}):\n{res.stderr}\n{res.stdout}")
    return res.stdout.strip()

def validate_file(filepath):
    v_script = os.path.abspath("tools/validate_csv.py")
    res = subprocess.run(["python3", v_script, filepath], cwd=REPO_DIR, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if res.returncode != 0 or "All checks passed" not in res.stdout:
        raise ValueError(f"CSV Validation failed for {filepath}:\n{res.stderr}\n{res.stdout}")
    return True

def deploy_pr(network, net_title, tool_type):
    branch = f"data/{network}-{tool_type}-bridge"
    csv_rel = f"listings/specific-networks/{network}/bridges.csv"
    csv_abs = os.path.join(REPO_DIR, csv_rel)

    if not os.path.exists(csv_abs):
        raise FileNotFoundError(f"{csv_abs} does not exist!")

    if tool_type == "bungee":
        row_slug = "bungee-exchange-mainnet"
        row_offer = "!offer:bungee-exchange"
        commit_msg = f"data({network}): add Bungee Exchange cross-chain bridge aggregator for {net_title}"
        pr_title = commit_msg
        pr_desc = f"""### Description
Adds **Bungee Exchange** (`bungee-exchange`) cross-chain liquidity and bridge aggregator to `{network}` (`{net_title}`) `bridges.csv`.

- **Type:** Bridge aggregator & liquidity router
- **Network:** `{network}` (`mainnet`)
- **Offer link:** `{row_offer}`

---
*Settlement Details:*
- Settlement Wallet: `{SETTLEMENT_WALLET}`
- Preferred Rail: USDC on Base mainnet (ERC-20 `0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913`)
"""
    else:
        row_slug = "gas-zip-mainnet"
        row_offer = "!offer:gas-zip"
        commit_msg = f"data({network}): add Gas.zip instant refuel bridge for {net_title}"
        pr_title = commit_msg
        pr_desc = f"""### Description
Adds **Gas.zip** (`gas-zip`) instant cross-chain gas refuel bridge to `{network}` (`{net_title}`) `bridges.csv`.

- **Type:** Instant gas refuel bridge
- **Network:** `{network}` (`mainnet`)
- **Offer link:** `{row_offer}`

---
*Settlement Details:*
- Settlement Wallet: `{SETTLEMENT_WALLET}`
- Preferred Rail: USDC on Base mainnet (ERC-20 `0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913`)
"""

    print(f"\n==========================================")
    print(f"Deploying {branch} ...")

    # 1. Reset to clean upstream/main
    run("git fetch upstream main && git checkout main && git reset --hard upstream/main")
    
    # 2. Delete branch locally if exists, create fresh
    run(f"git branch -D {branch} || true")
    run(f"git checkout -b {branch}")

    # 3. Read CSV, check if row exists, append and sort
    with open(csv_abs, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        rows = [r for r in reader if r]

    # Check if already present
    existing_slugs = [r[0] for r in rows]
    if row_slug not in existing_slugs:
        new_row = [row_slug, "", row_offer, "", "mainnet"] + [""] * (len(header) - 5)
        rows.append(new_row)

    # Sort strictly by slug (ascending)
    rows.sort(key=lambda r: r[0])

    # Write back
    with open(csv_abs, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)

    # 4. Validate
    validate_file(csv_rel)
    print(f"Validation passed for {csv_rel}")

    # 5. Commit
    run(f"git add {csv_rel}")
    run(f'git commit -m "{commit_msg}"')

    # 6. Push to origin
    run(f"git push -f origin {branch}")
    print(f"Pushed {branch} to origin")

    # 7. Create PR
    pr_data = {
        "title": pr_title,
        "body": pr_desc,
        "head": f"dextermos-dev:{branch}",
        "base": "main"
    }
    r = requests.post("https://api.github.com/repos/Chain-Love/chain-love/pulls", json=pr_data, headers=headers)
    if r.status_code in [200, 201]:
        pr_info = r.json()
        print(f"PR created successfully: {pr_info.get('html_url')} (#{pr_info.get('number')})")
        return pr_info
    elif "A pull request already exists" in r.text:
        print(f"PR already exists for {branch}")
        return {"status": "already_exists"}
    else:
        raise RuntimeError(f"Failed to create PR: {r.status_code} {r.text}")

def main():
    results = []
    for net, title in NETWORKS:
        for tool in ["bungee", "gaszip"]:
            res = deploy_pr(net, title, tool)
            results.append((net, tool, res))
    
    print("\n--- ALL 10 WAVE 16 PRS DEPLOYED ---")
    for net, tool, res in results:
        url = res.get('html_url') if isinstance(res, dict) else res
        print(f"- {net} ({tool}): {url}")

if __name__ == "__main__":
    main()
