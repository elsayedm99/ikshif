# Governance

Ikshif is meant to be owned and governed by the clinics that use it, individually and together as a co-op.

## Decision rights

| Decision | Who decides | How |
| --- | --- | --- |
| Which tasks are switched on | Each clinic's staff | Co-design sessions; any task can be turned off locally |
| Whether the box is used for a given patient | The patient and clinician | Patients are told in plain Arabic and may decline; staff can always work without it |
| Which model versions are approved | Co-op members | A model ships only after passing the shared Arabic test suite on member hardware |
| What usage data is shared outside a clinic | Each clinic | Off by default; when on, aggregate counts only |
| How incidents are handled | The co-op, with the affected clinic | A written playbook for wrong outputs, data loss and device loss |
| Who holds the update signing key | Co-op maintainers named in writing | The private key stays offline; at least two maintainers can rotate it (see the [exit plan](EXIT_PLAN.md)) |
| Whether consented corrections are kept, and who may use them | Each clinic opts in; the co-op votes on every use | The [co-op data terms](DATA_TERMS.md); patients can withdraw by receipt |
| Which fitness labels the co-op publishes | Clinicians who reviewed the results | Signed labels name their reviewer; merged results list how many clinics stand behind them |

## Principles

1. **Built with, not for.** Clinic staff choose the tasks, test each release and can stop a deployment.
2. **Data stays where care happens.** The defaults meet strict data-localisation rules, such as Egypt's limits on moving personal data abroad.
3. **Open by default.** Code, prompts, test cases and evaluation results are public, so any clinic or ministry can check them.
4. **Maintainable without the founder.** Documentation, recovery guides and the co-op model exist so the system outlives any one person, vendor or grant.
