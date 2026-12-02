# Portable receipts and replay

The code order is frozen at candidate `fbe37eb821f1b5be944548f9ade056c4cfa24141` against base `38acc5c8638cfa4d9c95b322cdc62c23fc4ee75a`. Each incremental export stores exact parsed stdout, raw-output hashes, stderr and child timings, with the parent hash in the snapshot. Use a clone with both commits in its local object database. From this directory run:

```sh
python3 -B portable.py restore --out /tmp/rumbo-pressure-replay
python3 -B pressure.py audit --out /tmp/rumbo-pressure-replay --sample
```

The second command rechecks all paired rows and reruns the preselected indices available in the snapshot. Each receipt reports its actual number of completed cells. A larger execution span includes time between command pairs. Byte comparisons ignore only the named additive review field when assessing the previous output contract.

### Correction to the first aggregate

The frozen runner labeled a target missing when it could not find an `id` field for the target. The CLI puts item pointers in a different field, `--item`. That original label pooled visible pointers with genuinely absent targets. The immutable raw stdout hashes, parsed rows and time receipts retain both. Use each checkpoint's `display.json` for retrieval outcomes. It independently verifies the compressed streams and chained entries, then reports whole target quotations, target pointers, and absent targets for each product and budget. The first prefix had three visible pointers at 200 characters and a genuine omission at 800. The frozen runner classified all four as missing. [Corrected 17-pair display count](checkpoints/1006/display.json) · [Independent row reader](display.py)

Reproduce the cumulative counts at any checkpoint with `python -B display.py --through HHMM`. The first-visible-pointer measure only identifies what a one-step reader could choose. Following a pointer and interpreting the resulting item are separate caller behaviors.
