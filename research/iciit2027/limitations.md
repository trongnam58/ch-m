# Limitations (draft section)

Unless marked otherwise, numbers are from the external run: 1,000 cases for clean logs, 300 of them for damaged logs and planted violations. A second run used 512 cases that had been kept sealed until the end (300 of them for damaged logs); we call it the sealed run. The hypotheses and thresholds were fixed before both runs, and each run was made once. In each run ten of the eleven hypotheses held, and the same one failed.

## What no checker can decide from the log alone

Take a rule that requires event *e* before event *f*. In history *A* the bank never did *e*: a breach. In history *B* the bank did *e* and the record was lost: no breach. When nothing else in the log depends on *e*, both histories leave the same log. A checker that reads only the log gives both the same answer, so it is wrong on one of them or concludes on neither. More training data or a stronger model does not change this. Only a source outside the log can, such as the sent message or the signed document.

Our system leaves such cases open and names the assumption that blocks a conclusion. The cost is visible. When a planted breach consists only of a missing event and the viewer has limited access, the system points to it in 10% of the cases (9% in the sealed run). The same argument covers the loss of a whole offer, or of every record from the offer system: v9.0 does no better there than its predecessor, v8.9.

## Reference labels

Accuracy is measured against closed-world SQL verdicts on the complete, clean log. They encode operational rules inspired by Directive 2008/48/EC. They are not legal findings, and no credit-law expert has confirmed them. "Violation" in this paper means a breach of such a rule.

Six points of the reading are open, for example whether an offer sent only online counts as sent. Of the 251 violations in the development cases, 14 hold under every reading of these points; of the 1,636 in the external cases, 73 do, and of the 858 in the sealed cases, 44 do. Even the 14 are not established breaches of the Directive: they concern offers that were never sent, and none of those offers was accepted.

We reviewed the six points with the help of a language model that also assisted in building the system, so this review is not independent. On its reading, the 14-day and 30-day rules (72 of the 251 violations) do not apply to offers that nobody signed, and the log is insufficient to decide the other points. We kept the labels, because the external run had already been scored against them.

A separate layer marks which conclusions survive every reading. We required that at most 1% of the conclusions it marks as safe be wrong (upper 95% bound). This failed in development, in the external run and in the sealed run. In the sealed run the bound is 2.08% under errors F10–F18 and 13.77% when access is also limited, where only 352 conclusions carry the mark. All these errors come from v9.0 itself; the layer added none to this mark.

The rule that a call must precede validation is the weakest. It counts only completed calls, and accounts for 85 of the 251 violations. All 113 calls marked as aborted in the development cases had been started, and all were closed within three seconds of the application moving to validation or being cancelled. This suggests that the system closes the task automatically. The checker of an earlier system that uses the same rules counts these calls and reports none of the 85 as violations.

## Data

- **One event log.** All results come from BPI Challenge 2017. The dependencies between events were learned from this process and must be learned again for another.
- **Few rules with real violations.** Only 8 of the 21 scored rules are ever violated in the development cases. For the other 13, always answering "satisfied" would also be right. We report the 8 rules separately and use planted violations for the rest, which show that the mechanism works but not how often it would succeed in practice.
- **Simulated log errors.** The error types F1–F18 and the outages are synthetic.
- **Inferred access rights.** The log records who did what, not who was allowed to see what. Roles were proposed from behaviour. No claim is made about the bank's real access policy. On the development cases we varied the policy with the models held fixed. For viewers who see 61% to 89% of a case, the upper 95% bound on wrong statements stayed below our 1% limit. When people see only their own work, about 14% of a case, the bound reached 1.66% and the limit was not met; we have not tested whether retraining under such a policy would fix this.
- **Narrower roles outside development.** The roles proposed from the external sample see less than those from the development sample, so coverage under limited access is lower there for every method. Plain SQL over the visible part drops from 66.3% to 50.5%, and v9.0 from 45.5% to 32.3%. The sealed run used the development roles, and there v9.0 covers 45.3%. Coverage under limited access therefore depends on the access policy and should not be quoted without it.
- **External cases.** Earlier versions of the system processed the external cases in aggregate form, so they are not untouched data. The 512 sealed cases were first read in the sealed run. They come from the same log and the same bank, so they test new cases, not a new process.

## Price of the design choices

- **Coverage under limited access.** v9.0 concludes on 32.3% of the pairs over all 21 rules, against 36.4% for v8.9. It no longer says "satisfied" about a rule whose evidence the viewer cannot see. On the 8 rules with real violations coverage rises from 31.2% to 44.0%. The sealed run shows the same pattern: 45.3% against 53.3% over all rules, and 50.4% against 44.7% on the 8 rules.
- **The 1% limit holds over all 21 rules, not on the 8 violated ones.** Over all statements on 21 rules the upper 95% bound stays at or below 0.75% in every situation. On the 8 rules alone, 1.17% of the conclusions are wrong under errors F1–F9 (95% interval 1.04% to 1.31%) and 1.30% when access is also limited (1.10% to 1.53%). In the sealed run the bound over 21 rules is at most 0.73%, and on the 8 rules 1.17% are wrong under F1–F9, 1.24% under F10–F18 and 1.05% under F1–F9 with limited access.
- **One hypothesis failed twice.** We required that v9.0 be wrong at most 0.25 points more often than v8.9 (upper 95% bound) in every situation. With limited access and errors F10–F18 the bound is 0.27 points in the external run and 0.30 in the sealed run, where the whole interval (0.03 to 0.30) lies above zero. So v9.0 is slightly more often wrong than v8.9 in this situation. The other four situations meet the limit in both runs. Under F10–F18 with full access, v9.0 covers no more than v8.9, and on the 8 rules it is also slightly more often wrong (by 0.05 to 0.24 points in the sealed run).
- **Damaged logs can still hide a breach.** When the log is damaged, 14% of the planted breaches that the original log recorded are reported as satisfied, leaning to satisfied or not applicable. With an undamaged log none are (0 of 3,596). The sealed run gives 14% and 0 of 3,728.
- **Ranking under altered values.** Errors F10 and F11 replace values by zero, which looks like a real breach. Under F10–F18 the first 20% of the review queue holds 69.6% of the violations, against 99.4% for v8.9 (78.5% against 97.6% in the sealed run).
- **False damage alarms.** Of 1,714 views of clean logs, 134 (7.8%) were flagged as damaged, against 11 of 773 (1.4%) in development and 116 of 1,639 (7.1%) in the sealed run.
- **The breach answer discloses information.** An administrator may let a role hear whether a rule was broken without showing the evidence. This is controlled disclosure, not zero disclosure. An attacker model learned from other cases gains 2.66 bits per view on damaged logs with three possible messages, and 1.22 bits with two (2.31 and 0.89 in the sealed run). A stronger attacker may gain more. No informative answer can bring this to zero.
- **Rules are written by hand.** The step from legal text to rule is outside this evaluation.
