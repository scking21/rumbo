# Portable receipts and replay

The code order is frozen at candidate `fbe37eb821f1b5be944548f9ade056c4cfa24141` against base `38acc5c8638cfa4d9c95b322cdc62c23fc4ee75a`. Each incremental export stores exact parsed stdout, raw-output hashes, stderr and child timings, with the parent hash in the snapshot. Use a clone with both commits in its local object database. From this directory run:

```sh
python3 -B portable.py restore --out /tmp/rumbo-pressure-replay
python3 -B pressure.py audit --out /tmp/rumbo-pressure-replay --sample
```

The second command rechecks all paired rows and reruns the preselected indices available in the snapshot. Each receipt reports its actual number of completed cells. A larger execution span includes time between command pairs. Byte comparisons ignore only the named additive review field when assessing the previous output contract.
