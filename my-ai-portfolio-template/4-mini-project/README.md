# Library Catalogue Search

A Streamlit app for exploring a library catalogue with natural-language search. It previews an uploaded CSV, extracts search filters with Groq, applies all filtering and availability logic with pandas, and displays book details with a short explanation for each result.

## Dataset

The bundled `data/sample_catalogue.csv` is copied from the catalogue CSV supplied with this project. Its original external source was not provided. It contains book ID, title, author, subject, level, available copies, and shelf. No real personal or confidential data is included.

Required CSV columns: `title`, `author`, `subject`, `level`, `copies_available`, and `shelf`. `book_id` is optional; when absent, the app generates an internal row ID. `copies_available` must be a non-negative whole number. An empty file, missing required columns, or invalid row values produces a clear error.

## Run locally

1. Install dependencies: `pip install -r requirements.txt`
2. Set `GROQ_API_KEY` in Streamlit secrets or copy `.env.example` to `.env` and add your key. Do not commit `.env`.
3. Start with `streamlit run app.py`.
4. Upload a CSV, or try the bundled sample catalogue, then enter a search request.

Use Python 3.10 or later.

For Streamlit Community Cloud, add `GROQ_API_KEY` under the app's Secrets settings. No API key is stored in this repository.

## AI workflow and prompts

Model: `llama-3.3-70b-versatile` through the Groq API.

1. `prompts/filter_extraction.txt` asks the model to return JSON search filters for subject, level, and availability.
2. Pandas applies the validated filters and computes availability. The model never calculates counts or filters rows.
3. `prompts/result_explanations.txt` receives only the displayed matches and the columns needed to explain them (`book_id`, `title`, `subject`, `level`, and `copies_available`). It returns one concise reason per result.
4. If there are no matches, `prompts/related_subjects.txt` receives the request and the distinct subject names—not the full CSV—and may return only catalogue subjects.

All model responses are schema-validated. Unknown requested subjects can yield no matches; suggested subjects are checked against the catalogue. API and invalid-response errors are surfaced in the UI. Rows with zero copies are highlighted and labelled **Reserve only**. Results are capped at 25 per search to limit prompt size.

## Tests and verification

Automated test cases are in `tests/test_app.py`. `test-log.md` lists 12 planned inputs, including the misspelling `databse` and a request for a non-existent book. **Tests were not run** because the project request explicitly said not to run tests or launch Streamlit; outcomes are marked NOT RUN rather than reported as passes.

Five manual-filter scenarios and their expected pandas filter outcomes are documented in `test-log.md`. They have not been executed, so they are not claimed as verified. The requested prompt change and re-test are also recorded there as pending for the same reason.

## Responsible AI checks

- Never place a real API key in source control; use Streamlit Secrets or a local `.env`.
- Do not upload personal or confidential data.
- The app does not ask the model to invent or generate ISBNs or authors; displayed authors come only from the uploaded catalogue.
- The model receives only the request, available subject names, or the limited catalogue rows/columns needed for the specific step.
- Model output is validated before display; availability is calculated from CSV values with pandas.

## Live app

Not deployed. Add the Streamlit Community Cloud URL here after deployment.
