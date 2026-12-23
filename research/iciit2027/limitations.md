# Limitations (draft section)

Unless marked as development, numbers are from the external run: 1,000 cases for clean logs, 300 of them for damaged logs and planted violations. The hypotheses and thresholds were fixed before that run, and it was made once. Ten of the eleven hypotheses held.

## What no checker can decide from the log alone

Take a rule that requires event *e* before event *f*. In history *A* the bank never did *e*: a breach. In history *B* the bank did *e* and the record was lost: no breach. When nothing else in the log depends on *e*, both histories leave the same log. A checker that reads only the log gives both the same answer, so it is wrong on one of them or concludes on neither. More training data or a stronger model does not change this. Only a source outside the log can, such as the sent message or the signed document.

Our system leaves such cases open and names the assumption that blocks a conclusion. The cost is visible. When a planted breach consists only of a missing event and the viewer has limited access, the system points to it in 10% of the cases. The same argument covers the loss of a whole offer, or of every record from the offer system: v9.0 does no better there than its predecessor, v8.9.

## Reference labels

Accuracy is measured against closed-world SQL verdicts on the complete, clean log. They encode operational rules inspired by Directive 2008/48/EC. They are not legal findings, and no credit-law expert has confirmed them. "Violation" in this paper means a breach of such a rule.

Six points of the reading are open, for example whether an offer sent only online counts as sent. Of the 251 violations in the development cases, 14 hold under every reading of these points; of the 1,636 in the external cases, 73 do. Even the 14 are not established breaches of the Directive: they concern offers that were never sent, and none of those offers was accepted.

We reviewed the six points with the help of a language model that also assisted in building the system, so this review is not independent. On its reading, the 14-day and 30-day rules (72 of the 251 violations) do not apply to offers that nobody signed, and the log is insufficient to decide the other points. We kept the labels, because the external run had already been scored against them.

The rule that a call must precede validation is the weakest. It counts only completed calls, and accounts for 85 of the 251 violations. All 113 calls marked as aborted in the development cases had been started, and all were closed within three seconds of the application moving to validation or being cancelled. This suggests that the system closes the task automatically. The checker of an earlier system that uses the same rules counts these calls and reports none of the 85 as violations.

## Data

- **One event log.** All results come from BPI Challenge 2017. The dependencies between events were learned from this process and must be learned again for another.
- **Few rules with real violations.** Only 8 of the 21 scored rules are ever violated in the development cases. For the other 13, always answering "satisfied" would also be right. We report the 8 rules separately and use planted violations for the rest, which show that the mechanism works but not how often it would succeed in practice.
- **Simulated log errors.** The error types F1–F18 and the outages are synthetic.
- **Inferred access rights.** The log records who did what, not who was allowed to see what. Roles were proposed from behaviour. No claim is made about the bank's real access policy. On the development cases we varied the policy with the models held fixed. For viewers who see 61% to 89% of a case, the upper 95% bound on wrong statements stayed below our 1% limit. When people see only their own work, about 14% of a case, the bound reached 1.66% and the limit was not met; we have not tested whether retraining under such a policy would fix this.
- **Narrower roles outside development.** The roles proposed from the external sample see less than those from the development sample, so coverage under limited access is lower there for every method. Plain SQL over the visible part drops from 66.3% to 50.5%, and v9.0 from 45.5% to 32.3%. Coverage under limited access therefore depends on the access policy and should not be quoted without it.
- **External cases.** Earlier versions of the system processed the external cases in aggregate form, so they are not untouched data. A further 512 cases remain sealed.

## Price of the design choices

- **Coverage under limited access.** v9.0 concludes on 32.3% of the pairs over all 21 rules, against 36.4% for v8.9. It no longer says "satisfied" about a rule whose evidence the viewer cannot see. On the 8 rules with real violations coverage rises from 31.2% to 44.0%.
- **The 1% limit holds over all 21 rules, not on the 8 violated ones.** Over all statements on 21 rules the upper 95% bound stays at or below 0.75% in every situation. On the 8 rules alone, 1.17% of the conclusions are wrong under errors F1–F9 (95% interval 1.04% to 1.31%) and 1.30% when access is also limited (1.10% to 1.53%).
- **One hypothesis failed.** We required that v9.0 be wrong at most 0.25 points more often than v8.9 (upper 95% bound) in every situation. With limited access and errors F10–F18 the bound is 0.27 points. The other four situations meet the limit.
- **Damaged logs can still hide a breach.** When the log is damaged, 14% of the planted breaches that the original log recorded are reported as satisfied, leaning to satisfied or not applicable. With an undamaged log none are (0 of 3,596).
- **Ranking under altered values.** Errors F10 and F11 replace values by zero, which looks like a real breach. Under F10–F18 the first 20% of the review queue holds 69.6% of the violations, against 99.4% for v8.9.
- **False damage alarms.** Of 1,714 views of clean logs, 134 (7.8%) were flagged as damaged, against 11 of 773 (1.4%) in development.
- **The breach answer discloses information.** An administrator may let a role hear whether a rule was broken without showing the evidence. This is controlled disclosure, not zero disclosure. An attacker model learned from other cases gains 2.66 bits per view on damaged logs with three possible messages, and 1.22 bits with two. A stronger attacker may gain more. No informative answer can bring this to zero.
- **Rules are written by hand.** The step from legal text to rule is outside this evaluation.
