import os
import subprocess
import time
from dotenv import load_dotenv
import requests

load_dotenv()
token = os.environ.get("GITHUB_TOKEN")
headers = {
    "Authorization": f"token {token}",
    "Accept": "application/vnd.github.v3+json"
}

repo_dir = "/Users/Administrador/Documents/Genesis_Autonomo_Bounties/scratch/chain-love"
canonical_bridges = os.path.join(repo_dir, "references/offers/bridges.csv")

# Verified targets in Socket v3 (Chain ID, Display Name, slug)
targets = [
    ("sonic", 146, "Sonic"),
    ("unichain", 130, "Unichain"),
    ("soneium", 1868, "Soneium"),
    ("world-chain", 480, "World Chain"),
    ("sei", 1329, "Sei"),
    ("katana", 747474, "Katana")
]

# Ensure git remote is configured
subprocess.run(["git", "fetch", "upstream"], cwd=repo_dir, check=True)

deployed_prs = []

for net_slug, chain_id, display_name in targets:
    branch_name = f"data/{net_slug}-bungee-bridge-verified"
    print(f"\n=======================================================")
    print(f"Deploying {display_name} ({net_slug}) [Chain ID {chain_id}]...")
    print(f"=======================================================")

    # Checkout clean upstream/main
    subprocess.run(["git", "checkout", "upstream/main"], cwd=repo_dir, check=True)
    subprocess.run(["git", "checkout", "-B", branch_name], cwd=repo_dir, check=True)

    # 1. Update canonical offer in references/offers/bridges.csv to use direct swap endpoint
    with open(canonical_bridges, "r", encoding="utf-8") as f:
        content = f.read()
    
    target_url = "https://www.bungee.exchange/"
    swap_url = "https://www.bungee.exchange/swap"
    if target_url in content:
        content = content.replace(target_url, swap_url)
        with open(canonical_bridges, "w", encoding="utf-8") as f:
            f.write(content)
        print("  Canonical offer updated to /swap.")

    # 2. Add row to specific-network bridges.csv
    net_bridges = os.path.join(repo_dir, f"listings/specific-networks/{net_slug}/bridges.csv")
    with open(net_bridges, "r", encoding="utf-8") as f:
        lines = [l.strip() for l in f if l.strip()]

    header = lines[0]
    data_rows = lines[1:]

    new_row = "bungee-exchange-mainnet,,!offer:bungee-exchange,,mainnet,,,,,,,,,,,,,,,,,,"
    
    # Avoid duplicate
    if any(r.startswith("bungee-exchange-mainnet,") for r in data_rows):
        print(f"  Row already present in {net_slug}/bridges.csv, skipping.")
        continue

    data_rows.append(new_row)
    # Sort alphabetically by slug (column 0)
    data_rows.sort(key=lambda x: x.split(",")[0])

    with open(net_bridges, "w", encoding="utf-8") as f:
        f.write(header + "\n" + "\n".join(data_rows) + "\n")
    print(f"  Row inserted and sorted in {net_slug}/bridges.csv.")

    # 3. Validate CSVs
    val_1 = subprocess.run(["python3", "/Users/Administrador/Documents/Genesis_Autonomo_Bounties/tools/validate_csv.py", canonical_bridges], capture_output=True, text=True)
    val_2 = subprocess.run(["python3", "/Users/Administrador/Documents/Genesis_Autonomo_Bounties/tools/validate_csv.py", net_bridges], capture_output=True, text=True)

    if "All checks passed" not in val_1.stdout or "All checks passed" not in val_2.stdout:
        print("  Validation failed!")
        print("Val 1:", val_1.stdout, val_1.stderr)
        print("Val 2:", val_2.stdout, val_2.stderr)
        continue
    print("  Validation passed successfully.")

    # 4. Commit and push
    subprocess.run(["git", "add", canonical_bridges, net_bridges], cwd=repo_dir, check=True)
    commit_msg = f"data({net_slug}): add Bungee Exchange cross-chain bridge aggregator for {display_name}"
    subprocess.run(["git", "commit", "-m", commit_msg], cwd=repo_dir, check=True)
    subprocess.run(["git", "push", "-f", "origin", branch_name], cwd=repo_dir, check=True)
    print("  Branch pushed to origin.")

    # 5. Open PR
    pr_body = f"""### Summary
Adds Bungee Exchange (`bungee-exchange`) cross-chain bridge aggregator to the `{net_slug}` network listings (`listings/specific-networks/{net_slug}/bridges.csv`).

### Network & Verification Evidence
- **Network**: {display_name} (Chain ID `{chain_id}`)
- **Routing API Status**: First-party verified active on Socket v3 (`https://public-backend.socket.tech/v3/swap/supported-chains`) with native quote support for Chain ID `{chain_id}`.
- **Canonical Offer**: Canonical bridge target points to direct transfer interface `https://www.bungee.exchange/swap` per Common Columns requirements.
- **Validation**: All checks passed via `tools/validate_csv.py`.

### Settlement Details
- **Settlement Wallet (Base L2)**: `0x8366bCe3a2D379De7656D7A67015789FaF999f20`
"""

    pr_payload = {
        "title": commit_msg,
        "head": f"dextermos-dev:{branch_name}",
        "base": "main",
        "body": pr_body
    }

    r_pr = requests.post("https://api.github.com/repos/Chain-Love/chain-love/pulls", json=pr_payload, headers=headers)
    if r_pr.status_code == 201:
        pr_data = r_pr.json()
        print(f"  PR #{pr_data.get('number')} created: {pr_data.get('html_url')}")
        deployed_prs.append((pr_data.get("number"), display_name, pr_data.get("html_url")))
    else:
        print(f"  PR creation failed: {r_pr.status_code} - {r_pr.text}")

    time.sleep(2)

print("\n=======================================================")
print(f"Deployment complete! Created {len(deployed_prs)} verified PRs.")
for num, name, url in deployed_prs:
    print(f"- PR #{num}: {name} -> {url}")
