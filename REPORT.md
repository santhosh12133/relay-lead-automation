# Evaluation • Relay

36 synthetic events including three repeat cases. Both models use the same examples and evidence rules. Each runs against a fresh SQLite file with a simulated outbox. Training and imports excluded. Latency includes storage. API cost is zero locally, excluding compute. No live LLM calls.

Model | Accuracy | Hot recall | Fields | Routes | Duplicates | Mean ms | P95 ms | API USD / event
---|---:|---:|---:|---:|---:|---:|---:|---:
bayes | 97.2% | 100.0% | 99.5% | 97.2% | 100.0% | 4.13 | 11.71 | 0
nearest | 97.2% | 100.0% | 99.5% | 97.2% | 100.0% | 5.53 | 11.97 | 0

## bayes

Actual ↓ / predicted → | Hot | Warm | Cold | Precision | Recall
---|---:|---:|---:|---:|---:
Hot | 9 | 0 | 0 | 100.0% | 100.0%
Warm | 0 | 10 | 1 | 100.0% | 90.9%
Cold | 0 | 0 | 16 | 94.1% | 100.0%

### Exceptions by CSV data row

- 35. Expected Warm, got Cold. Route Human review. Field mismatches ['need']

## nearest

Actual ↓ / predicted → | Hot | Warm | Cold | Precision | Recall
---|---:|---:|---:|---:|---:
Hot | 9 | 0 | 0 | 100.0% | 100.0%
Warm | 0 | 10 | 1 | 100.0% | 90.9%
Cold | 0 | 0 | 16 | 94.1% | 100.0%

### Exceptions by CSV data row

- 35. Expected Warm, got Cold. Route Human review. Field mismatches ['need']

## Interpretation


The 36 events represent 33 distinct synthetic people or anonymous enquiries. The cases cover six clear Hot, five Warm, five Cold, five incomplete, three repeats, six safety cases, five noisy inputs and one extra Warm case. Every event counts, so one of nine Hot events repeats an existing person. Fields are exact matches across six content fields, including nulls. Contact matching has separate identity tests. A duplicate passes only when it resolves to the earlier ID, emits nothing and correctly identifies an exact replay. Routing checks the resulting CRM state.

The first run missed case 34. “A fortnight” did not match the numeric urgency rule. Recognising that phrase as two weeks raised Hot recall from 8/9 to 9/9. A second change distinguished an identical cross-channel enquiry from a scheduling reply. Only the latter should enter the sales queue. The remaining miss, case 35, is a customer portal. Neither model gets past the shared service vocabulary gate. Review protects that opportunity. A useful next experiment is to remove that gate for a calibrated semantic model and evaluate a fresh, blind set of unfamiliar service descriptions.

The two classifiers tie on this small development set. Nearest neighbour is the default because a reviewer can trace a prediction back to a single example. Naive Bayes is a reasonable alternative if throughput matters. The shared vocabulary and rules dominate these results. The cases informed changes, so this is a regression benchmark, not an estimate of production accuracy. Use a separate holdout before launching.
