# Does the measured change survive new seeds?

The two runs apply identical implementations and generators to disjoint seed ranges. A positive aggregate may coexist with a decrease on a family of requests. This comparison was specified before the extension's final results. It shows the candidate-minus-baseline change for each experiment in each run, the change after giving the named families equal weight, and the weakest extension family. It also counts experiments with a family that declined in both runs.

The disjoint-seed check uses half-open intervals. Each family records four paired cells in order: both correct, baseline alone correct, candidate alone correct, both wrong. The program verifies that these cells sum to the lane's recorded totals. A trial with only the baseline correct is a lost correct result, including in experiments with positive overall change. Neither weighting is an estimate of production demand.

From this directory run `python -B compare.py` for the full counts, or `python -B compare.py --format markdown` for the table. Each run's archive has independent timing and replay evidence. [Earlier run](../../results/README.md) · [Extension registration](../registration.json)
