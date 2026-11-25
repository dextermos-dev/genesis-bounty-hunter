import subprocess
import time

repo_dir = "/Users/Administrador/Documents/Genesis_Autonomo_Bounties/scratch/chain-love"

branches = [
    "data/optimism-bungee-bridge",
    "data/polygon-bungee-bridge",
    "data/avalanche-bungee-bridge",
    "data/linea-bungee-bridge",
    "data/scroll-bungee-bridge",
    "data/zksync-bungee-bridge"
]

for b in branches:
    print(f"Reverting duplicate canonical edit on {b}...")
    subprocess.run(["git", "checkout", b], cwd=repo_dir, check=True)
    subprocess.run(["git", "reset", "--hard", "HEAD~1"], cwd=repo_dir, check=True)
    subprocess.run(["git", "push", "-f", "origin", b], cwd=repo_dir, check=True)
    print(f"  Pushed clean single-file state for {b}")
    time.sleep(1)

print("Done! All branches now touch only their respective specific-network bridges.csv.")
