#!/bin/bash

echo "=============================="
echo "CHAOS TEST STARTED"
echo "=============================="

echo ""
echo "Step 1: Current running containers"
docker ps

echo ""
echo "Step 2: Sending normal Paxos transactions"
docker exec client python src/client.py --mode paxos --count 2

echo ""
echo "Step 3: Crashing leader node5"
docker stop node5
sleep 6

echo ""
echo "Step 4: Sending Paxos transactions after node5 crash"
docker exec client python src/client.py --mode paxos --count 2

echo ""
echo "Step 5: Crashing node4 also"
docker stop node4
sleep 6

echo ""
echo "Step 6: Sending Paxos transactions with only 3 nodes alive"
docker exec client python src/client.py --mode paxos --count 2

echo ""
echo "Step 7: Restarting node4 and node5"
docker start node4
docker start node5
sleep 10

echo ""
echo "Step 8: Running PBFT transactions"
docker exec client python src/client.py --mode pbft --count 2

echo ""
echo "Step 9: Triggering adversary attack"
curl -X POST http://localhost:8006/attack/bad-prepare

echo ""
echo "Step 10: Final container status"
docker ps

echo ""
echo "=============================="
echo "CHAOS TEST COMPLETED"
echo "=============================="