# Co-op data terms (template)

A starting point for the clinics' own terms on consented corrections. Partner clinics adapt and adopt these together before any box switches `corrections_enabled` on. This is not legal advice; have it reviewed under local law, including Egypt's Personal Data Protection Law.

## 1. Who owns the data

The corrections belong to the clinics that collected them, held collectively by the co-op. No funder, maintainer or model maker acquires ownership by receiving a copy.

## 2. What may be kept

Only pairs of (model draft, clinician correction), after the patient agreed, after the clinician removed names and identifying details, and after automatic redaction. Never the clinician's original notes, never audio, never images.

## 3. Consent and withdrawal

- Consent is asked in plain Arabic, is optional, and never affects care.
- Each record has a receipt code the patient keeps.
- A withdrawal deletes the record from the box at once. Anyone who received an export must delete withdrawn records within 30 days of notice.

## 4. Allowed uses

The co-op votes on each request. Defaults:

| Use | Default |
| --- | --- |
| Improving Ikshif prompts and checks | Allowed |
| Building new test cases for the fitness-label suite | Allowed |
| Research by universities and non-profits, results published openly | Allowed with co-op approval |
| Training or fine-tuning a model released with open weights | Allowed with co-op approval |
| Training a closed commercial model | Only under a paid licence, with fees paid to member clinics |
| Re-identification attempts, sale to third parties, insurance or immigration uses | Never |

## 5. Sharing

Exports carry these terms in their header (`ikshif data export --terms`). The co-op may list approved datasets on a platform that lets data holders set access terms and keep their licence fees, such as Mozilla Data Collective.

## 6. Money

Licence fees, net of agreed costs, go to member clinics in proportion to their contributed records, or to a shared fund the members choose.

## 7. Review

The co-op reviews these terms every year, and after any incident, with at least one clinician and one patient or community representative in the review.
