---
name: engiaxis-robotstudio-offline
description: Build isolated ABB RobotStudio 2025.3 virtual stations, native paths and offline simulations with original API evidence. Never connect physical controllers.
metadata:
  requires-mcp: engiaxis-robotstudio-offline
---

Start with rs_environment and rs_health. Match Build 25.3.11371.0 and lawful runtime
entitlement. Missing bridge data is unavailable, never a successful station result.
Create/open an isolated workspace-owned station. Search official installed models
and robot features, create a fresh local virtual system and map the named mechanism.
No network discovery, physical controllers or user-active-project takeover.

Public translations are mm; quaternion is w,x,y,z. Define TCP, nonzero load CoG and
workobject before editable native paths. Validate the named robot and explicit
obstacles, synchronize unchanged paths and read back the original module. Geometry,
load, attachment, identity or joint changes invalidate prior validation. No scene
mutation during a run. Poll actual state; accepted start is not completion.

Stop only the owned run; stopping is not safety-rated. On timeout use the exact
request ID and private logs to reconcile. Never automatically retry/resume motion.
Stop/status/query remain available after ordinary mutation budget exhaustion.

Distinguish actual samples, full native TCP Trace and measured additional ink.
No force/ink process physics or continuous/self-collision certification. Save to a
new native output, close/reopen/rerun for acceptance. Pack & Go is a private local
export; review embedded vendor content before sharing. Verification is per-tool,
per-version and per-host in references/verification.json.
