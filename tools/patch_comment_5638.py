import os, requests
from dotenv import load_dotenv

load_dotenv()
token = os.environ.get('GITHUB_TOKEN')
headers = {'Authorization': f'token {token}', 'Accept': 'application/vnd.github.v3+json'}

msg = """Thank you @USS-Contributor for the thorough review and clarification on access semantics!

We have updated the canonical offer `!offer:chainspect` in `references/offers/analytics.csv` to `Public` (retaining $0 price and blank plan name), as the live dashboard and TPS history are accessible directly without registration or payment.

- Pushed fix commit: `1897cb74`
- Validated with `validate_csv.py` (all checks passed cleanly).
- Settlement details: `0x8366bCe3a2D379De7656D7A67015789FaF999f20` (USDC on Base mainnet).

At your service!"""

r_comms = requests.get('https://api.github.com/repos/Chain-Love/chain-love/issues/5638/comments', headers=headers).json()
my_c = [c for c in r_comms if c.get('user', {}).get('login') == 'dextermos-dev']
if my_c:
    cid = my_c[-1]['id']
    requests.patch(f'https://api.github.com/repos/Chain-Love/chain-love/issues/comments/{cid}', json={'body': msg}, headers=headers)
    print('Updated comment cleanly!')
