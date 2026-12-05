# Constraint-Verified Industrial Energy Dispatch Under Numerical Stress

**A reproducible study using synthetic and ERCOT-derived generation profiles**

Resource Logics × JIT Frontier | RL-ED-001 | Version 1.0.0 | 5 December 2026

Technical research report — not peer reviewed. Organizational byline: Resource Logics (research program; JIT Frontier framework).

## Abstract

An optimization solver's success flag does not itself guarantee feasibility in original physical units. This study compares unnormalized HiGHS optimization with row-normalized optimization followed by a separate schedule validator, using 24-hour industrial dispatch models. We evaluated 144 linear-program (LP) runs, 72 synthetic mixed-integer linear-program (MILP) runs, and 72 hybrid MILP runs informed by a single day's ERCOT aggregate generation profile. Deliberate equivalent row scalings produced 28 successful but invalid baseline schedules and 17 false infeasibility reports across 144 baseline runs. The normalized, validated pipeline released 84 feasible schedules and rejected 60 constructed infeasible instances, with no invalid schedules released. All 48 feasible verified LP solutions passed rational primal-dual certificate checks. A fresh execution reproduced all 288 classifications. These results establish a benefit on this deliberately stressed test suite, not a field failure rate, a novel optimization algorithm, or a production safety guarantee.

## 1. Research question and model

Does equivalent row normalization combined with separately computed physical feasibility checks prevent invalid industrial dispatch schedules from being released? Both arms use HiGHS through SciPy. The LP has 121 decision variables; the MILP has 265. The synthetic 24-hour model includes grid purchase, generator output, battery charging and withdrawal, energy inventory, and peak import. Nominal grid and generator limits are 1,250 and 650 kW, respectively. Battery inventory is bounded by 200–1,200 kWh; initial and terminal inventory are 600 kWh. Charge and internal withdrawal are limited to 400 kW. Charging and discharging efficiencies are each 0.9 (81% round trip). Costs and tariff assumptions are synthetic, including grid energy prices of $30–350/MWh, generator energy of $0.19/kWh and allocated peak cost of $3/kW. The MILP adds binary commitment, startup/shutdown and battery modes, 150 kW minimum generator output, 250 kW/h online ramp limits, 300 kW startup/shutdown ramp limits, 3 h minimum up and 2 h minimum down times, $80 startup cost, $12/h online cost, and 150 kW reserve from contracted grid headroom and online generation. The horizon disallows certain late transitions to avoid obligations outside the model.

## 2. Method

For each scenario, rows are multiplied by positive factors spanning 10^-6 to 10^6 or 10^-12 to 10^12, or one selected peak-load balance equation is scaled by 10^-12. Unscaled runs are controls. Three seeds (17, 380, 379) determine row permutations or the target equation; unscaled repeats are not statistically independent. The verified arm divides each row and its bounds by the maximum absolute row coefficient. A separate physical replay recalculates power balance, battery inventory, equipment limits, and, for MILP, commitment, reserve and ramp constraints. It uses absolute residual tolerance 10^-6 in the corresponding units. A schedule is considered releasable only with successful solve and passing verification; the LP additionally checks a rational reconstruction of primal and dual quantities for exact feasibility, sign conditions, stationarity and equality of objective values. MILP optimality is not independently certified. No hardware commands are generated.

The hybrid replay uses 288 five-minute observations from ERCOT's December 4, 2026 fuel-mix dashboard, aggregated to 24 hourly means. Net aggregate generation (including net storage) is a shape proxy, not measured industrial demand. The proxy is scaled to a hypothetical 1,800 kW peak, and statewide renewable generation divided by reported monthly capacity is scaled to assumed 150 kW solar and 300 kW wind installations. Subtracting these yields model demand; tariffs and equipment are hypothetical. No individual plant data are used.

## 3. Results

| Experiment | Arm | Feasible accepted | Infeasible correctly rejected | Invalid success | False infeasible |
|---|---|---:|---:|---:|---:|
| Synthetic LP | Baseline | 24 | 24 | 12 | 12 |
| Synthetic LP | Verified | 48 | 24 | 0 | 0 |
| Synthetic MILP | Baseline | 12 | 12 | 9 | 3 |
| Synthetic MILP | Verified | 24 | 12 | 0 | 0 |
| Hybrid MILP | Baseline | 6 | 21 | 7 | 2 |
| Hybrid MILP | Verified | 12 | 24 | 0 | 0 |
| Total | Baseline | 42 | 57 | 28 | 17 |
| Total | Verified | 84 | 60 | 0 | 0 |

The baseline classified 99/144 constructed cases correctly; the verified arm classified 144/144 correctly. A repeat execution on Linux using NumPy 2.3.5 and SciPy 1.17.0 matched every recorded status, success flag, validator acceptance and LP certificate flag. Runtime and individual floating-point schedules are not claimed bit-identical. The original synthetic MILP run's largest baseline power-balance residual was 1,900 kW; the hybrid MILP maximum was 1,939.459 kW. Verified feasible MILP residuals were below 10^-6 in the tested model. Median validator runtime in the fresh run was approximately 0.37 ms for feasible synthetic MILP schedules and 0.39 ms for feasible hybrid schedules; this excludes solver and normalization time.

Hybrid derating provides an analytical negative control: with grid and generator limits of 1,150 and 550 kW and 150 kW reserve, dispatchable supply is at most 1,550 kW before battery output. Across hours 12–21, net demand exceeds that ceiling by a cumulative 917.757 kWh. Even starting at maximum inventory, the battery can deliver only 0.9 × (1,200 − 200) = 900 kWh. Thus the derated case cannot satisfy all constraints, independent of the solver's infeasibility status.

## 4. Scope and limitations

The comparator intentionally omits explicit original-unit checking and is subjected to extreme synthetic scaling. Modern production systems may already implement scaling, residual checks and other safeguards. The observed error frequency is not an estimate of normal operational failure rates. The experiment does not isolate normalization from the validator in a full factorial ablation; both contribute to the proposed workflow. Identical unscaled repeats and related scenarios are not independent samples. The LP rational reconstruction certifies the represented rational model, not physical equipment. MILP solutions have independently checked feasibility but solver-reported optimality gaps; no general independent MILP optimality or infeasibility certificate is claimed. Grid headroom assumes contractual availability; the model excludes network power flow, transient dynamics, uncertainty, protection coordination and field validation. All findings are simulation-only and cannot authorize live equipment operation. Family 380 inspired the investigation, but its full strongly polynomial algorithm was not implemented; Family 379 is outside the dispatch experiment. Neither novelty nor commercial savings is established.

## 5. Reproducibility and source notes

Python scripts, pinned dependency versions, original synthetic receipts, rerun classifications and checksum manifest accompany this release. Run in a scratch copy to avoid overwriting receipts. Hybrid execution requires the original authorized source profile, which is withheld pending reuse review; its raw SHA-256 is 6b00c7f92eb9d0fb3b0c0241ed54387672c2478f3b5507cd0f2399d88220410f (149,494 bytes; update timestamp 2026-12-05 08:46:00 -0600). ERCOT terms permit public redistribution subject to preserving unmodified contents and notices; transformed profiles and per-hour replay receipts are not included in this release. Independent replication of the hybrid result by a third party remains conditional on obtaining the source snapshot and permitted use.

Sources: [ERCOT Fuel Mix Dashboard](https://www.ercot.com/gridmktinfo/dashboards/fuelmix); [ERCOT Terms of Use](https://www.ercot.com/help/terms); [SciPy optimization documentation](https://docs.scipy.org/doc/scipy/reference/optimize.html); [HiGHS](https://highs.dev/); [OpenAI mathematics research repository, pinned commit](https://github.com/openai/math/tree/231fff3d84657fd4e36282e32c099d048bbe6b68) (research inspiration, not an implementation claim).

## 6. Disclosure

AI assistance was used for code development, analysis, and manuscript preparation. Resource Logics is the organizational byline; no individual authorship or external reviewer is asserted. No peer review, endorsement, facility partnership, or hardware validation is claimed. The release is subject to the accompanying RIGHTS.md; a DOI, if registered, identifies the archived version and does not certify the findings.
