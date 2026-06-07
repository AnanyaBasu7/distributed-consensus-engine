NODES = {
    "node1": "http://node1:8000",
    "node2": "http://node2:8000",
    "node3": "http://node3:8000",
    "node4": "http://node4:8000",
    "node5": "http://node5:8000",
}

NODE_IDS = list(NODES.keys())

TOTAL_NODES = 5
PAXOS_MAJORITY = 3

PBFT_F = 1
PBFT_QUORUM = 2 * PBFT_F + 1

HEARTBEAT_INTERVAL = 2
HEARTBEAT_TIMEOUT = 5