# 12-Week Roadmap (R1 Tactile Rationalized)

## Phase P0 (Week 1-2): Interface and Safety Baseline
- Build Modbus TCP read/write wrapper with timeout and retry.
- Implement register parser with little-endian conversion.
- Add safety interlock policy (force clamp, temp/error abort).
- Acceptance:
  - Continuous 30 min communication without protocol crash.
  - No unsafe command outside defined register ranges.

## Phase P1 (Week 3-4): Hardware Data Pipeline
- Create standardized logs: timestamp, ANGLE_ACT, FORCE_ACT, CURRENT, ERROR, TEMP, tactile blocks.
- Add force calibration session workflow.
- Build quick sanity scripts for packet consistency and missing frames.
- Acceptance:
  - At least 20 clean sessions with no schema errors.
  - Reproducible sensor baseline after calibration.

## Phase P2 (Week 5-6): Sim-Hardware Alignment
- Align `meshes/ArmHand_PPtac.xml` actuation behavior with observed hardware trends.
- Tune friction/damping and action scaling in `main/env.py` wrappers (do not break existing training scripts).
- Build canonical motion benchmark (open-close, pinch, hold, release).
- Acceptance:
  - Directional match for force/angle trajectories in benchmark motions.

## Phase P3 (Week 7-8): Material and Slip Module (offline-first)
- Build tactile temporal encoder for sparse tactile + force sequence.
- Train initial material classifier/regressor offline.
- Add incipient-slip detector with threshold + lightweight model fallback.
- Acceptance:
  - Offline material classification reaches predefined baseline.
  - Slip detection lead time measurable and stable.

## Phase P4 (Week 9-10): Online Force Adaptation and Replanning
- Implement policy head for dynamic `FORCE_SET` updates.
- Add replanning policy for arm-hand coordination when slip risk rises.
- Compare against fixed-force controller baseline.
- Acceptance:
  - Improvement in success rate and reduced object drops.

## Phase P5 (Week 11-12): Integrated Validation and Hardening
- Full scenario validation on selected object set.
- Stress test with disturbances and repeated cycles.
- Freeze runbook and produce reproducible experiment package.
- Acceptance:
  - Meets target metrics in experiment matrix.
  - No high-severity safety violations in final validation set.

## Optional Phase P6 (After Week 12): MJX/JAX Acceleration
- Migrate stable parts to MJX only after baseline closure.
- Goal is throughput gain, not algorithm redesign.
