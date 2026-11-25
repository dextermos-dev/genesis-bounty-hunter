import os
import csv
import subprocess
import requests
from dotenv import load_dotenv

load_dotenv()
token = os.environ.get("GITHUB_TOKEN")
headers = {"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"}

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

def main():
    branch = "data/base-rabby-wallet"
    csv_rel = "listings/specific-networks/base/wallets.csv"
    csv_abs = os.path.join(REPO_DIR, csv_rel)

    print("=== Deploying Base Rabby Wallet Listing ===")
    run("git fetch upstream main && git checkout main && git reset --hard upstream/main")
    run(f"git branch -D {branch} || true")
    run(f"git checkout -b {branch}")

    with open(csv_abs, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        rows = [r for r in reader if r]

    row_slug = "rabby"
    existing_slugs = [r[0] for r in rows]
    if row_slug not in existing_slugs:
        new_row = [row_slug, "", "!offer:rabby"] + [""] * (len(header) - 3)
        rows.append(new_row)

    rows.sort(key=lambda r: r[0])

    with open(csv_abs, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)

    validate_file(csv_rel)
    print(f"Validation passed for {csv_rel}")

    commit_msg = "data(base): add Rabby open-source game-changing EVM wallet for Base"
    run(f"git add {csv_rel}")
    run(f'git commit -m "{commit_msg}"')

    run(f"git push -f origin {branch}")
    print(f"Pushed {branch} to origin")

    pr_desc = f"""### Description
Adds **Rabby Wallet** (`rabby`) open-source, security-focused multi-chain EVM wallet for `base` (`Base L2`) to `wallets.csv`.

- **Type:** Non-custodial open-source EVM wallet with pre-sign transaction simulation & risk scanning
- **Network:** `base` (`mainnet`)
- **Offer link:** `!offer:rabby`
- **Supported Platforms:** Web Extension (Chrome, Brave, Firefox, Edge), Desktop, Mobile (iOS, Android)

---
*Settlement Details:*
- Settlement Wallet: `{SETTLEMENT_WALLET}`
- Preferred Rail: USDC on Base mainnet (ERC-20 `0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913`)
"""

    pr_data = {
        "title": commit_msg,
        "body": pr_desc,
        "head": f"dextermos-dev:{branch}",
        "base": "main"
    }
    r = requests.post("https://api.github.com/repos/Chain-Love/chain-love/pulls", json=pr_data, headers=headers)
    if r.status_code in [200, 201]:
        pr_info = r.json()
        print(f"PR created successfully: {pr_info.get('html_url')} (#{pr_info.get('number')})")
    else:
        print(f"PR creation response: {r.status_code} {r.text}")

if __name__ == "__main__":
    main()
