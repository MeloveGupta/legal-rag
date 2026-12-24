# Pramaan

Ask a question about Indian law in plain words and get an answer in which every statement carries
a section number and an exact quote. Code checks each quote against the text of the Act before
the answer is shown. When the Acts do not cover the question, Pramaan says so.

> **Version 2 is being built.** The Acts, search, answers and site are in place. Until
> the Acts are loaded into a database, the site runs on an invented sample Act.
> [Version 1](https://github.com/MeloveGupta/legal-rag/tree/e391ff7ebefe868012b0a867433af797fdf20089)
> remains in the history. Version 2 shares no code or data with it.

## How it fits together

| Folder | What it holds |
| --- | --- |
| `api/` | Python and FastAPI: the law's data format, checks, database and HTTP API |
| `web/` | Next.js site |
| `contract/` | The API's OpenAPI file, exported from `api/`. The site's TypeScript types come from it |
| `acts/`, `mappings/` | 825 central Acts and the Constitution, and links from the old criminal laws to the new |
| `docs/decisions/` | Why things are the way they are |

An Act is stored as a tree of chapters, sections, sub-sections and provisos, each with a stable
id such as `bns-2023/s103/1/a`. Citations point at those ids, not at arbitrary chunks of text.

## Run it

You need [uv](https://docs.astral.sh/uv/) and Node.js 24.

```sh
cd api && uv sync && uv run uvicorn pramaan.app:app --reload   # http://127.0.0.1:8000/api/docs
cd web && npm install && npm run dev                           # http://localhost:3000
```

Without a database the API serves the sample Act. To use Postgres, copy `api/.env.example` to
`api/.env`, set `DATABASE_URL`, and then:

```sh
uv run pramaan migrate
uv run pramaan check path/to/acts/*.json   # reports sections lost or invented by the parser
uv run pramaan load path/to/acts/*.json    # loads the files that pass the check
```

To fill the live database, run **Load the Acts** in the repository's Actions tab. It needs the
`DATABASE_URL` Actions secret, and loads `acts/*.json` and `mappings/old-to-new.json`.

To read the Acts again from [India Code](https://indiacode.gov.in)'s PDFs, in `api/`:

```sh
uv run python -m pramaan.corpus.catalog                                  # refresh the list of Acts
uv run python -m pramaan.corpus.build ../acts --cache /tmp/pdfs          # add ids to build only some
uv run python -m pramaan.corpus.mappings ../acts ../mappings/old-to-new.json --cache /tmp/pdfs
```

The Income-tax Act, 2025 comes from the Income Tax Department instead, whose site refuses programs.
Open the link in `INCOME_TAX` in `catalog.py`, and save the PDF as `/tmp/pdfs/income-tax-2025.pdf`.

[How the Acts are read and checked](docs/decisions/0009-acts-from-india-code.md), and what is
missing.

## Check it

```sh
cd api && uv run ruff check && uv run mypy && uv run pytest
cd web && npm run lint && npm run typecheck && npm run build
```

Database tests need `TEST_DATABASE_URL`. **They erase that database.** After changing a model in
`contract.py`, run `uv run pramaan export-contract ../contract/openapi.json` in `api/`, then
`npm run contract` in `web/`. CI fails if either file is out of date.

## Deploy

`vercel.json` deploys the site and the API as one Vercel project. Import the repository in Vercel
and leave the root directory as it is. Set `DATABASE_URL` in Vercel once there is a database.

---

Pramaan gives information, not legal advice.
