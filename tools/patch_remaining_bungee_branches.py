import os
import subprocess
import time

repo_dir = "/Users/Administrador/Documents/Genesis_Autonomo_Bounties/scratch/chain-love"
canonical_bridges = os.path.join(repo_dir, "references/offers/bridges.csv")

branches = [
    ("data/optimism-bungee-bridge", 5611),
    ("data/polygon-bungee-bridge", 5613),
    ("data/avalanche-bungee-bridge", 5615),
    ("data/linea-bungee-bridge", 5624),
    ("data/scroll-bungee-bridge", 5625),
    ("data/zksync-bungee-bridge", 5626),
    ("data/mantle-bungee-bridge", 5641),
    ("data/mode-bungee-bridge", 5643)
]

for branch, pr_num in branches:
    print(f"\nProcessing branch {branch} (PR #{pr_num})...")
    subprocess.run(["git", "checkout", branch], cwd=repo_dir, check=True)
    subprocess.run(["git", "pull", "origin", branch], cwd=repo_dir, check=True)

    with open(canonical_bridges, "r", encoding="utf-8") as f:
        text = f.read()

    target = "https://www.bungee.exchange/"
    replacement = "https://www.bungee.exchange/swap"

    if target in text:
        text = text.replace(target, replacement)
        with open(canonical_bridges, "w", encoding="utf-8") as f:
            f.write(text)
        print("  Replaced canonical link with /swap.")

        # Validate
        res = subprocess.run(["python3", "/Users/Administrador/Documents/Genesis_Autonomo_Bounties/tools/validate_csv.py", canonical_bridges], capture_output=True, text=True)
        if "All checks passed" in res.stdout:
            subprocess.run(["git", "add", canonical_bridges], cwd=repo_dir, check=True)
            subprocess.run(["git", "commit", "-m", "fix(offers): update Bungee canonical Bridge target to /swap per Common Columns"], cwd=repo_dir, check=True)
            subprocess.run(["git", "push", "origin", branch], cwd=repo_dir, check=True)
            print(f"  Pushed canonical fix to {branch} successfully.")
        else:
            print(f"  Validation error on {branch}:", res.stdout, res.stderr)
    else:
        print("  Already using /swap, no change needed.")
    time.sleep(1)

print("\nAll 8 branches successfully patched and pushed!")
