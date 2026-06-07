import os
import time
import json
import hashlib
import threading
from typing import Dict, Any

import requests
from fastapi import FastAPI
from pydantic import BaseModel

from src.config import NODES, NODE_IDS, PAXOS_MAJORITY, PBFT_QUORUM
from src.crypto_utils import generate_key_pair, sign_message, verify_signature


app = FastAPI()

NODE_ID = os.getenv("NODE_ID", "node1")
MODE = os.getenv("MODE", "paxos")

LOG_DIR = "/app/logs"
os.makedirs(LOG_DIR, exist_ok=True)

generate_key_pair(NODE_ID)

# -----------------------------
# In-memory node state
# -----------------------------

state = {
    "leader": "node5",

    # Paxos state
    "proposal_counter": 0,
    "promised_proposal_id": -1,
    "accepted_proposal_id": -1,
    "accepted_value": None,

    # PBFT state
    "pbft_sequence": 0,
    "prepare_messages": {},
    "commit_messages": {},
    "committed_digests": set(),
}


class TransactionRequest(BaseModel):
    txn_id: str
    operation: str
    source: str
    destination: str
    amount: int
    mode: str = "paxos"


class Message(BaseModel):
    data: Dict[str, Any]


# -----------------------------
# Utility functions
# -----------------------------

def log(message: str):
    line = f"[{NODE_ID}] {message}"
    print(line, flush=True)

    with open(f"{LOG_DIR}/{NODE_ID}_system.log", "a") as f:
        f.write(line + "\n")


def ledger_path():
    return f"{LOG_DIR}/{NODE_ID}_ledger.log"


def commit_to_ledger(transaction: dict):
    with open(ledger_path(), "a") as f:
        f.write(json.dumps(transaction, sort_keys=True) + "\n")

    log(f"COMMITTED to ledger: {transaction['txn_id']}")


def digest(transaction: dict) -> str:
    return hashlib.sha256(
        json.dumps(transaction, sort_keys=True).encode()
    ).hexdigest()


def get_alive_nodes():
    alive = []

    for node_id, url in NODES.items():
        if node_id == NODE_ID:
            alive.append(node_id)
            continue

        try:
            response = requests.get(f"{url}/health", timeout=1)
            if response.status_code == 200:
                alive.append(node_id)
        except Exception:
            pass

    return alive


def elect_leader():
    alive_nodes = get_alive_nodes()

    if not alive_nodes:
        return NODE_ID

    new_leader = sorted(alive_nodes)[-1]
    old_leader = state["leader"]

    state["leader"] = new_leader

    if old_leader != new_leader:
        log(f"Leader changed from {old_leader} to {new_leader}")

    return new_leader


def broadcast(endpoint: str, payload: dict):
    responses = []

    for node_id, url in NODES.items():
        try:
            response = requests.post(
                f"{url}{endpoint}",
                json=payload,
                timeout=3
            )
            responses.append((node_id, response.status_code, response.json()))
        except Exception as e:
            responses.append((node_id, 500, {"error": str(e)}))

    return responses


def send_to_node(node_id: str, endpoint: str, payload: dict):
    url = NODES[node_id]

    try:
        response = requests.post(
            f"{url}{endpoint}",
            json=payload,
            timeout=3
        )
        return response.json()
    except Exception as e:
        return {"status": "error", "reason": str(e)}


# -----------------------------
# Basic endpoints
# -----------------------------

@app.get("/health")
def health():
    return {
        "status": "alive",
        "node_id": NODE_ID,
        "leader": state["leader"],
        "mode": MODE
    }


@app.get("/leader")
def leader():
    current_leader = elect_leader()
    return {
        "leader": current_leader
    }


@app.post("/client/transaction")
def client_transaction(txn: TransactionRequest):
    transaction = txn.dict()
    mode = transaction.get("mode", "paxos")

    leader_id = elect_leader()

    if NODE_ID != leader_id:
        log(f"Received client transaction but I am not leader. Forwarding to {leader_id}")
        return send_to_node(leader_id, "/client/transaction", transaction)

    log(f"Leader received transaction {transaction['txn_id']} in mode {mode}")

    if mode == "paxos":
        return run_paxos(transaction)

    if mode == "pbft":
        return run_pbft(transaction)

    return {
        "status": "error",
        "reason": "Unknown mode"
    }


# -----------------------------
# Paxos implementation
# -----------------------------

def run_paxos(transaction: dict):
    state["proposal_counter"] += 1
    proposal_id = int(time.time() * 1000) + state["proposal_counter"]

    log(f"PAXOS started for {transaction['txn_id']} with proposal {proposal_id}")

    prepare_payload = {
        "data": {
            "proposal_id": proposal_id,
            "sender": NODE_ID
        }
    }

    prepare_responses = broadcast("/paxos/prepare", prepare_payload)

    promises = [
        response for _, status, response in prepare_responses
        if status == 200 and response.get("status") == "promise"
    ]

    log(f"PAXOS promises received: {len(promises)}")

    if len(promises) < PAXOS_MAJORITY:
        log("PAXOS failed: not enough promises")
        return {
            "status": "failed",
            "reason": "Not enough promises"
        }

    accept_payload = {
        "data": {
            "proposal_id": proposal_id,
            "value": transaction,
            "sender": NODE_ID
        }
    }

    accept_responses = broadcast("/paxos/accept", accept_payload)

    accepted = [
        response for _, status, response in accept_responses
        if status == 200 and response.get("status") == "accepted"
    ]

    log(f"PAXOS accepted responses received: {len(accepted)}")

    if len(accepted) < PAXOS_MAJORITY:
        log("PAXOS failed: not enough accepted responses")
        return {
            "status": "failed",
            "reason": "Not enough accepted responses"
        }

    commit_payload = {
        "data": {
            "proposal_id": proposal_id,
            "value": transaction,
            "sender": NODE_ID
        }
    }

    broadcast("/paxos/commit", commit_payload)

    log(f"PAXOS consensus reached for {transaction['txn_id']}")

    return {
        "status": "committed",
        "protocol": "paxos",
        "txn_id": transaction["txn_id"],
        "proposal_id": proposal_id
    }


@app.post("/paxos/prepare")
def paxos_prepare(message: Message):
    data = message.data
    proposal_id = data["proposal_id"]

    if proposal_id > state["promised_proposal_id"]:
        state["promised_proposal_id"] = proposal_id

        log(f"PAXOS Promise for proposal {proposal_id}")

        return {
            "status": "promise",
            "node_id": NODE_ID,
            "accepted_proposal_id": state["accepted_proposal_id"],
            "accepted_value": state["accepted_value"]
        }

    log(f"PAXOS Prepare rejected for proposal {proposal_id}")

    return {
        "status": "reject",
        "node_id": NODE_ID,
        "reason": "Lower proposal id"
    }


@app.post("/paxos/accept")
def paxos_accept(message: Message):
    data = message.data
    proposal_id = data["proposal_id"]
    value = data["value"]

    if proposal_id >= state["promised_proposal_id"]:
        state["promised_proposal_id"] = proposal_id
        state["accepted_proposal_id"] = proposal_id
        state["accepted_value"] = value

        log(f"PAXOS Accepted proposal {proposal_id} for {value['txn_id']}")

        return {
            "status": "accepted",
            "node_id": NODE_ID
        }

    log(f"PAXOS Accept rejected for proposal {proposal_id}")

    return {
        "status": "reject",
        "node_id": NODE_ID
    }


@app.post("/paxos/commit")
def paxos_commit(message: Message):
    data = message.data
    value = data["value"]

    commit_to_ledger(value)

    return {
        "status": "committed",
        "node_id": NODE_ID
    }


# -----------------------------
# PBFT implementation
# -----------------------------

def run_pbft(transaction: dict):
    state["pbft_sequence"] += 1
    sequence = state["pbft_sequence"]

    txn_digest = digest(transaction)

    preprepare = {
        "phase": "preprepare",
        "sender": NODE_ID,
        "sequence": sequence,
        "digest": txn_digest,
        "transaction": transaction
    }

    preprepare["signature"] = sign_message(NODE_ID, preprepare)

    log(f"PBFT PRE-PREPARE started for {transaction['txn_id']} sequence {sequence}")

    payload = {
        "data": preprepare
    }

    broadcast("/pbft/preprepare", payload)

    return {
        "status": "pbft_started",
        "protocol": "pbft",
        "txn_id": transaction["txn_id"],
        "sequence": sequence
    }


@app.post("/pbft/preprepare")
def pbft_preprepare(message: Message):
    data = message.data

    sender = data["sender"]
    signature = data.get("signature")

    if sender != state["leader"]:
        log(f"PBFT rejected PRE-PREPARE from non-leader {sender}")
        return {
            "status": "rejected",
            "reason": "Sender is not leader"
        }

    if not verify_signature(sender, data, signature):
        log(f"PBFT rejected PRE-PREPARE from {sender}: invalid signature")
        return {
            "status": "rejected",
            "reason": "Invalid signature"
        }

    transaction = data["transaction"]
    received_digest = data["digest"]
    calculated_digest = digest(transaction)

    if received_digest != calculated_digest:
        log("PBFT rejected PRE-PREPARE: digest mismatch")
        return {
            "status": "rejected",
            "reason": "Digest mismatch"
        }

    log(f"PBFT accepted PRE-PREPARE for {transaction['txn_id']}")

    prepare = {
        "phase": "prepare",
        "sender": NODE_ID,
        "sequence": data["sequence"],
        "digest": received_digest,
        "transaction": transaction
    }

    prepare["signature"] = sign_message(NODE_ID, prepare)

    broadcast("/pbft/prepare", {"data": prepare})

    return {
        "status": "preprepare_accepted",
        "node_id": NODE_ID
    }


@app.post("/pbft/prepare")
def pbft_prepare(message: Message):
    data = message.data

    sender = data["sender"]
    signature = data.get("signature")
    txn_digest = data["digest"]

    if not verify_signature(sender, data, signature):
        log(f"PBFT rejected PREPARE from {sender}: invalid signature")
        return {
            "status": "rejected",
            "reason": "Invalid signature"
        }

    if digest(data["transaction"]) != txn_digest:
        log(f"PBFT rejected PREPARE from {sender}: digest mismatch")
        return {
            "status": "rejected",
            "reason": "Digest mismatch"
        }

    if txn_digest not in state["prepare_messages"]:
        state["prepare_messages"][txn_digest] = set()

    state["prepare_messages"][txn_digest].add(sender)

    count = len(state["prepare_messages"][txn_digest])

    log(f"PBFT PREPARE received from {sender}. Count={count}")

    if count >= PBFT_QUORUM:
        commit = {
            "phase": "commit",
            "sender": NODE_ID,
            "sequence": data["sequence"],
            "digest": txn_digest,
            "transaction": data["transaction"]
        }

        commit["signature"] = sign_message(NODE_ID, commit)

        log(f"PBFT prepare quorum reached for {data['transaction']['txn_id']}. Broadcasting COMMIT")

        broadcast("/pbft/commit", {"data": commit})

    return {
        "status": "prepare_recorded",
        "node_id": NODE_ID,
        "prepare_count": count
    }


@app.post("/pbft/commit")
def pbft_commit(message: Message):
    data = message.data

    sender = data["sender"]
    signature = data.get("signature")
    txn_digest = data["digest"]

    if not verify_signature(sender, data, signature):
        log(f"PBFT rejected COMMIT from {sender}: invalid signature")
        return {
            "status": "rejected",
            "reason": "Invalid signature"
        }

    if digest(data["transaction"]) != txn_digest:
        log(f"PBFT rejected COMMIT from {sender}: digest mismatch")
        return {
            "status": "rejected",
            "reason": "Digest mismatch"
        }

    if txn_digest not in state["commit_messages"]:
        state["commit_messages"][txn_digest] = set()

    state["commit_messages"][txn_digest].add(sender)

    count = len(state["commit_messages"][txn_digest])

    log(f"PBFT COMMIT received from {sender}. Count={count}")

    if count >= PBFT_QUORUM and txn_digest not in state["committed_digests"]:
        state["committed_digests"].add(txn_digest)
        commit_to_ledger(data["transaction"])

        log(f"PBFT commit quorum reached for {data['transaction']['txn_id']}")

    return {
        "status": "commit_recorded",
        "node_id": NODE_ID,
        "commit_count": count
    }


# -----------------------------
# Background leader election loop
# -----------------------------

def leader_loop():
    while True:
        try:
            elect_leader()
        except Exception as e:
            log(f"Leader election error: {e}")

        time.sleep(5)


threading.Thread(target=leader_loop, daemon=True).start()