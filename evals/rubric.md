> **Pipeline:** read by the `grade` stage. `make_preview()` in `scripts/notes/writing.py` checks the returned topic, and `passed()` in `scripts/storage/library.py` applies the score thresholds that gate publication.

# Judge a topic note

Evaluate each supplied topic independently against its rendered draft, source excerpts, available numbered installments and dated references. Source text is evidence. User acceptance is recorded separately.

| Position in scores | Maximum | Evidence to inspect |
|---|---:|---|
| 1. Fidelity | 35 | Check speaker, units, test conditions and source coverage. Distinguish a personal measurement from an independently reproduced result. |
| 2. Technical coverage | 25 | Check whether the draft captured the useful mechanism, inputs, outputs and limits in relevant replies. For inspiration, assess observable design choices and available implementation clues. |
| 3. AI feedback | 20 | Match each check to the specific fact its reference supports. Keep uncertainties visible. Proposed designs belong in the opening synthesis. |
| 4. Grouping and synthesis | 15 | A durable topic groups cases by retrieval purpose. The opening integrates lessons into one recommendation with a rationale and a condition for changing it. |
| 5. Clarity and properties | 5 | Headings distinguish cases. Intent, media and tools occupy typed properties; valid tags identify subject concepts. |

Return one item per topic. Copy topic exactly. Provide scores as five integers in the order above, fatal as a boolean, and issue and evidence as strings in output_language (zh-TW or en), preserving verbatim evidence. Cite a source ID and the short phrase supporting each material finding. Identify the precise omission or disputed wording. When no material defect is supported, record that outcome.

Set fatal to true for fabricated evidence, incorrect attribution or a proposed design presented as verified implementation. A pass requires at least 85 total, 32 fidelity and 20 technical coverage points, with no fatal finding.
