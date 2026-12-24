# Evaluation questions

`questions.jsonl` holds one question per line, in the format of `EvalQuestion` in
`src/pramaan/questions.py`.

> **In progress.** The 100 refusals are drafted from general knowledge and still have to be checked
> against the loaded Acts. The 300 questions with answers are written once those Acts are in.

| Kind | Target | What it tests |
| --- | --- | --- |
| `lookup` | 80 | The Act or section is named |
| `plain_language` | 110 | A person describes a situation and names no Act |
| `several_sections` | 60 | The answer needs two or more provisions |
| `old_section` | 50 | An IPC, CrPC or Evidence Act number, or what replaced it |
| `near_miss` | 60 | Sounds covered, but is not: a missing section, an amount left to rules, an invented Act |
| `out_of_scope` | 40 | State law, foreign law, judgments, predictions, and things that are not law |

## Rules

- Write from the text of the Act, never from memory. The reference answer says only what the
  text says.
- Word questions the way people type them. Do not copy the section's phrasing into a
  `plain_language` question, or keyword search gets an unfair advantage.
- In `needs`, name the smallest provision that answers the question. Put alternatives in the same
  group only when each one is enough alone.
- An `old_section` question about today's law needs the new provision. One about what the old law
  said needs the old provision.
- No more than half the questions with answers come from the ten best-known Acts.
- Each kind is split evenly between the halves, and no section serves both halves.
- Nobody looks at results on the `held_out` half until the pipeline is final.
- `out_of_scope` questions about judgments must be revisited when judgments are added.

## Check

```sh
uv run pramaan check-questions evaluation/questions.jsonl path/to/acts/*.json
```
