# Where extraction fails

Run `python evaluate_intake.py` from the repository root. The deterministic parser matched both expected fields in 8 of 10 handcrafted synthetic cases. Each field matched in 9 of 10. These are regression examples, too few to estimate production accuracy.

| Input pattern | Expected | Observed | Why |
| --- | --- | --- | --- |
| Inline urgency after DEMO-2 | routine | unknown | The parser expects a label on its own line. |
| Quoted old reference plus current reference | DEMO-4 | missing | The parser treats both IDs as candidates. |

Four inputs produced complete fields. Six went to review with missing fields, including four intentionally incomplete or ambiguous examples. An expected unknown counts as a match. A withheld result with no fields receives zero credit. All ten require review.

## Model comparison protocol

Start Ollama with the model named in the README. Run `python evaluate_intake.py --model` and record the model version, elapsed time, extraction failures and disagreements alongside exact matches. The script exits unsuccessfully on a transport or parsing failure or fewer than eight complete matches. The threshold guards against regression on these examples only.

The model can veto an extraction. It cannot recover either missed field while strict agreement is required. An alternative for a future pilot is to show a separate proposed value with the matching span highlighted for a reviewer. Compare reviewer corrections and time per case before accepting that extra complexity. No live model results are claimed.
