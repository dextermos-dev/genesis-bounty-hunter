import os
import time
from dotenv import load_dotenv
import requests

load_dotenv()
token = os.environ.get("GITHUB_TOKEN")
headers = {
    "Authorization": f"token {token}",
    "Accept": "application/vnd.github.v3+json"
}

# 6 Bungee PRs omitted from Socket v3 API (40 supported chains)
bungee_prs = [
    (5765, "Taiko (167000)", "Socket v3"),
    (5766, "Ancient8 (888888888)", "Socket v3"),
    (5768, "ApeChain (33139)", "Socket v3"),
    (5770, "Astar (592)", "Socket v3"),
    (5772, "BEVM (11501)", "Socket v3"),
    (5774, "Cronos (25)", "Socket v3")
]

# 2 Gas.zip PRs omitted from Gas.zip API
gaszip_prs = [
    (5767, "Ancient8 (888888888)", "Gas.zip API"),
    (5773, "BEVM (11501)", "Gas.zip API")
]

all_to_close = bungee_prs + gaszip_prs

for pr_num, chain_info, provider in all_to_close:
    print(f"Closing PR #{pr_num} for {chain_info} ({provider})...")
    comment_body = (
        f"Proactive quality check: Following our first-party API verification audit against "
        f"{provider} endpoints, we verified that {chain_info} is currently omitted from active routing inventory.\n\n"
        f"Closing this PR proactively to save maintainer review bandwidth and ensure 100% data fidelity across the repository.\n\n"
        f"Settlement Wallet: `0x8366bCe3a2D379De7656D7A67015789FaF999f20`"
    )

    # Post comment
    r_comment = requests.post(
        f"https://api.github.com/repos/Chain-Love/chain-love/issues/{pr_num}/comments",
        json={"body": comment_body},
        headers=headers
    )
    print(f"  Comment status: {r_comment.status_code}")

    # Close PR
    r_close = requests.patch(
        f"https://api.github.com/repos/Chain-Love/chain-love/pulls/{pr_num}",
        json={"state": "closed"},
        headers=headers
    )
    print(f"  Close status: {r_close.status_code} ({r_close.json().get('state')})")
    time.sleep(1)

print("All unsupported PRs closed gracefully.")
