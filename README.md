# CAD and Inventor for civil and architecture

Area 6 of 10 under [ai-agent-skills](https://github.com/hussainaty/ai-agent-skills), which installs every area together.

## Skills

- [`structural-precheck`](skills/structural-precheck): preliminary beam and column sizing: bending, shear, deflection, buckling. Not a substitute for an engineer
- [`concrete-precheck`](skills/concrete-precheck): preliminary reinforced concrete to Eurocode 2: beam steel, stirrups, columns with second-order effects. Not a substitute for an engineer

Every script is read-only and tested; `SKILL.md` says what was measured and what was not.

## Check

```
python tools/validate_skills.py skills
python tools/skill_pack.py verify
```
