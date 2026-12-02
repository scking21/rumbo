# Proof of elapsed testing

The first public checkpoint covers 17,452,552 paired executions in 3,915 committed batches across twenty deterministic workers. The common first-to-last span was 1,570.119 seconds. The shortest worker accumulated 1,563.356 seconds of credited batch time. Reconstructing the gaps across all twenty gives a conservative lower bound of 1,463.434 seconds during which all workers had credited batches. The checkpoint independently replayed 20 complete batches containing 87,896 trials. [Worker chain tips and capture time](checkpoint-1628.anchor.json) · [Exact timing and calculation](checkpoint-1628.metrics.json)

![Twenty workers through the 4:28 p.m. Central checkpoint](checkpoint-1628.png)

The upper trace increments when a batch is committed. The lower chart shows each worker's coverage in one-minute bins and counts the time outside recorded batch intervals. The common span can include gaps. The calculation intersects the recorded batch intervals and subtracts internal time that could have been uncredited in any lane. CPU time is the sum of the individual worker processes' CPU clocks. The workers shared the same host.

To reproduce the final plot from the published archive, run `python3 -B plot.py ../timed activity.png` here with Matplotlib installed. The script checks the archive manifest and reconciles each lane's paired counts, elapsed time and process CPU using the compressed ledgers. It writes the PNG and a JSON file with the values used in the plot. [Plotting and audit code](plot.py)
