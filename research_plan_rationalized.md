# R1 Tactile Project: Rationalized Research Plan

## 1) Baseline and Constraints

### Existing codebase reality (already in this repo)
- Simulation stack: MuJoCo + Gymnasium + Stable-Baselines3 PPO/DAPG (`main/env.py`, `main/train.py`, `main/train_expert.py`).
- Existing MJCF model available: `meshes/ArmHand_PPtac.xml` (with touch sensors and 13 actuators in current setup).
- Current training path is CPU/Python control loop + vectorized envs, not MJX/JAX pipeline yet.

### Hardware constraints extracted from the user manual (FTP tactile R1)
- Control interfaces: Modbus TCP, RS485, CAN2.0.
- Modbus TCP default endpoint: `192.168.11.210:5000`.
- Key writable control registers:
  - `ANGLE_SET(m)` start `1486`, range `0..1000`, value `-1` means no action.
  - `FORCE_SET(m)` start `1498`, range `0..3000`.
  - `SPEED_SET(m)` start `1522`, range `0..1000`.
- Key readable status registers:
  - `POS_ACT(m)` start `1534`.
  - `ANGLE_ACT(m)` start `1546`.
  - `FORCE_ACT(m)` start `1582`.
  - `CURRENT(m)` start `1594`.
  - `ERROR(m)` start `1606`.
  - `TEMP(m)` start `1618`.
- Tactile blocks start from `3000` and use little-endian two-byte samples.

## 2) Why the original plan needs rationalization

The original proposal has a strong direction, but several targets are too aggressive for the current code baseline and hardware integration stage:

1. It assumes direct MJX-scale training (2048 parallel env) before completing hardware communication, sensor parsing, and calibration closure.
2. It mixes multiple hard goals at once: tactile super-resolution, online material classification, slip detection, and closed-loop replanning.
3. It does not separate "manual-verified hardware limits" from "algorithm aspirations" (safety and register bounds must come first).
4. It sets ambitious latency/accuracy targets without staged acceptance gates.

## 3) Rationalized objective

Deliver a robust tactile closed-loop manipulation system in three maturity levels:

- **V1 (safe baseline):** stable grasp with register-level safety guardrails.
- **V2 (adaptive force):** material-aware force threshold adaptation with online slip early warning.
- **V3 (full loop):** tactile-driven action replanning validated in sim and then on hardware.

## 4) Stage gates (must pass in order)

1. **Gate A: Hardware-safe control loop**
   - Read/write register loop stable.
   - No sustained `ERROR(m)` and no unsafe `TEMP(m)` trend.
2. **Gate B: Sim-hardware signal alignment**
   - Force and angle trends match directionally on canonical motions.
3. **Gate C: Material inference usable**
   - Online inference latency and confidence stable under noise.
4. **Gate D: Replanning benefit proven**
   - Success rate uplift and failure-recovery improvement over fixed-force baseline.

## 5) Architecture decisions

- Keep current SB3 PPO/DAPG path as the execution backbone first.
- Add a thin hardware adapter layer with strict register contract and safety interlocks.
- Introduce MJX/JAX only after V1-V2 are stable (optional acceleration phase).
- Use domain randomization + residual adaptation before any heavy GAN-like conversion.

## 6) Safety policy (project-level, conservative)

- During early hardware runs, clamp per-finger `FORCE_SET` to `<= 800` (8N-equivalent in manual convention) unless explicitly approved for heavier objects.
- Trigger immediate safe open posture if:
  - `ERROR(m)` indicates persistent fault,
  - or `TEMP(m)` exceeds project threshold,
  - or force overshoot persists for more than configured control windows.
- Force sensor calibration (`GESTURE_FORCE_CLB`) must be executed in open-hand no-contact state before data collection sessions.

## 7) Deliverables from this revised plan

- 12-week roadmap with acceptance criteria (`roadmap_12_weeks.md`).
- Register and safety contract file (`hardware_register_contract.yaml`).
- Experiment metric matrix (`experiment_matrix.csv`).
- Integration notes to existing code (`integration_notes.md`).
