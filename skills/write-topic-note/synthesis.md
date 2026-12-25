> **Pipeline:** read by the `synthesize` stage. Output is validated by `check_synthesis()` in `scripts/notes/writing.py`; `make_preview()` then reads `overview` and `display_title` from the single returned item.

Write the opening recommendation for a reader deciding how to apply the topic. Return one object inside items with the supplied topic title unchanged and overview as a Markdown string in output_language (zh-TW or en), and display_title as the topic title in that language.

Lead with the decision. Connect complementary mechanisms across the supplied sections, explain the benefit and identify the condition under which a simpler or different approach works. Attribute source observations and label proposed designs as recommendations. Refer to sources by author; never write source IDs or anchors. Match the length to the material: when the topic has one short section, write one or two short paragraphs without subheadings and do not restate the section; one concrete design or retrieval principle may be enough.

For multi-agent architecture, use a compact ASCII diagram to connect per-run workspace and credentials, task/run/event identifiers, ordering, storage and the UI. Before returning, check that a reader could make a decision from the opening paragraph and trace each reported measurement back to its source.
