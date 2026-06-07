import argparse
import time
import uuid
import requests


NODES = {
    "node1": "http://node1:8000",
    "node2": "http://node2:8000",
    "node3": "http://node3:8000",
    "node4": "http://node4:8000",
    "node5": "http://node5:8000",
}


def get_leader():
    for node_id, url in NODES.items():
        try:
            response = requests.get(f"{url}/leader", timeout=2)
            if response.status_code == 200:
                return response.json()["leader"]
        except Exception:
            pass

    return "node1"


def submit_transaction(mode: str, number: int):
    leader = get_leader()
    leader_url = NODES[leader]

    txn = {
        "txn_id": f"txn-{number}-{uuid.uuid4().hex[:6]}",
        "operation": "transfer",
        "source": "alice",
        "destination": "bob",
        "amount": 100 + number,
        "mode": mode
    }

    print(f"[client] Sending {txn['txn_id']} to leader {leader} using {mode}")

    try:
        response = requests.post(
            f"{leader_url}/client/transaction",
            json=txn,
            timeout=10
        )

        print("[client] Response:", response.json())

    except Exception as e:
        print("[client] Error:", e)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", choices=["paxos", "pbft"], default="paxos")
    parser.add_argument("--count", type=int, default=1)
    parser.add_argument("--delay", type=float, default=1)

    args = parser.parse_args()

    for i in range(1, args.count + 1):
        submit_transaction(args.mode, i)
        time.sleep(args.delay)


if __name__ == "__main__":
    main()