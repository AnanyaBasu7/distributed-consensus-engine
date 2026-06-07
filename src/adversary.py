import time
import requests
from fastapi import FastAPI
import uvicorn

from src.crypto_utils import generate_key_pair


app = FastAPI()

ADVERSARY_ID = "adversary"

generate_key_pair(ADVERSARY_ID)


NODES = {
    "node1": "http://node1:8000",
    "node2": "http://node2:8000",
    "node3": "http://node3:8000",
    "node4": "http://node4:8000",
    "node5": "http://node5:8000",
}


@app.get("/health")
def health():
    return {
        "status": "malicious_alive",
        "node_id": ADVERSARY_ID
    }


@app.post("/attack/bad-prepare")
def bad_prepare():
    fake_prepare = {
        "data": {
            "phase": "prepare",
            "sender": ADVERSARY_ID,
            "sequence": 999,
            "digest": "bad-digest-from-adversary",
            "transaction": {
                "txn_id": "malicious-txn",
                "operation": "steal",
                "source": "victim",
                "destination": "attacker",
                "amount": 999999
            },
            "signature": "invalid-signature"
        }
    }

    print("[adversary] Sending fake PBFT PREPARE messages", flush=True)

    for node_id, url in NODES.items():
        try:
            response = requests.post(
                f"{url}/pbft/prepare",
                json=fake_prepare,
                timeout=3
            )
            print(f"[adversary] Sent fake prepare to {node_id}: {response.text}", flush=True)
        except Exception as e:
            print(f"[adversary] Failed to send to {node_id}: {e}", flush=True)

    return {
        "status": "fake_prepare_sent"
    }


if __name__ == "__main__":
    print("[adversary] Malicious adversary service running", flush=True)
    uvicorn.run(app, host="0.0.0.0", port=8000)