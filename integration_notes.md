# Integration Notes for Current DexterousHand Codebase

## Existing files to reuse first
- `main/env.py`: existing observation, reward, and action path.
- `main/train.py`: baseline PPO training/evaluation loop.
- `main/train_expert.py`: imitation + RL path already scaffolded.
- `meshes/ArmHand_PPtac.xml`: current MJCF with touch sensors and hand-arm kinematics.

## Recommended integration order
1. Keep simulation code runnable before touching algorithm complexity.
2. Add a hardware adapter module outside `main/` first (avoid destabilizing current training scripts).
3. Define a single sensor dictionary schema shared by sim and real.
4. Add replay logger for sim and real with same field names.

## Minimal module split for next implementation step
- `adapter/modbus_client.py`: raw Modbus read/write and reconnect.
- `adapter/register_codec.py`: register encode/decode and clamp by contract.
- `adapter/safety_guard.py`: error/temp/force interlock.
- `pipeline/sample_buffer.py`: timestamp-aligned sensor windows.
- `policy/force_scheduler.py`: force threshold adaptation logic.

## Mapping proposal (sim -> real)
- Sim touch sensors (`<touch ...>`) -> real tactile blocks (3000+ ranges).
- Sim joint control -> `ANGLE_SET(m)` and `SPEED_SET(m)`.
- Sim contact force estimate -> `FORCE_ACT(m)` trend supervision.

## Non-goals for first implementation
- No MJX/JAX migration in first pass.
- No large model stack before register/safety closure.
- No direct end-to-end policy on hardware without staged guardrails.
