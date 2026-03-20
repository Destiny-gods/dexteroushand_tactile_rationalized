# Plan Diff (Original vs Rationalized)

| Topic | Original Proposal | Rationalized Decision |
|---|---|---|
| Training acceleration | Early MJX 2048 env target | Keep SB3 path first, MJX optional after baseline closure |
| Scope coupling | Material + slip + replanning + sim2real all at once | Stage-gated rollout with hard acceptance criteria |
| Hardware integration | Mentioned but not primary execution gate | Make register-safe loop and calibration first-class gate |
| Safety policy | Not explicit enough for first hardware runs | Add force/temp/error interlock and emergency-open behavior |
| Evaluation | High-level target statements | Add experiment matrix with metric/target/abort conditions |
| Sim2Real | Early heavy conversion assumptions | Start with alignment + domain randomization + residual adaptation |
| Team execution | Research-heavy narrative | Engineering deliverables per 2-week phase |
