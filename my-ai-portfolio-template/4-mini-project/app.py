import json
import os
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from groq import APIError, Groq


APP_DIR = Path(__file__).resolve().parent
PROMPTS_DIR = APP_DIR / "prompts"
SAMPLE_CSV = APP_DIR / "data" / "sample_catalogue.csv"
MODEL_NAME = "openai/gpt-oss-120b"
MAX_RESULTS = 25
REQUIRED_COLUMNS = (
    "title",
    "author",
    "subject",
    "level",
    "copies_available",
    "shelf",
)
LEVELS = ("Beginner", "Intermediate", "Advanced")
AVAILABILITY_VALUES = ("any", "available", "reserve_only")


class InvalidAIOutput(ValueError):
    """Raised when a model response does not match the expected JSON shape."""


def validate_catalog(data: pd.DataFrame) -> pd.DataFrame:
    if data.empty:
        raise ValueError("The CSV has no data rows. Upload a non-empty catalogue.")

    missing_columns = [column for column in REQUIRED_COLUMNS if column not in data.columns]
    if missing_columns:
        raise ValueError(
            "The CSV is missing required columns: " + ", ".join(missing_columns)
        )

    catalog = data.copy()
    if "book_id" not in catalog.columns:
        catalog.insert(
            0,
            "book_id",
            [
                f"ROW-{row_number:04d}"
                for row_number in range(1, len(catalog) + 1)
            ],
        )
    else:
        catalog["book_id"] = catalog["book_id"].fillna("").astype(str).str.strip()
        if catalog["book_id"].eq("").any() or catalog["book_id"].duplicated().any():
            raise ValueError("'book_id' values must be non-empty and unique.")

    text_columns = ("title", "author", "subject", "level", "shelf")
    for column in text_columns:
        catalog[column] = catalog[column].fillna("").astype(str).str.strip()
        if catalog[column].eq("").any():
            raise ValueError(f"The CSV contains a blank value in the '{column}' column.")

    copies = pd.to_numeric(catalog["copies_available"], errors="coerce")
    if copies.isna().any() or (copies < 0).any() or (copies % 1 != 0).any():
        raise ValueError(
            "'copies_available' must contain whole numbers greater than or equal to zero."
        )
    catalog["copies_available"] = copies.astype(int)
    return catalog


def apply_filters(
    catalog: pd.DataFrame,
    subject: str | None = None,
    level: str | None = None,
    availability: str = "any",
) -> pd.DataFrame:
    if availability not in AVAILABILITY_VALUES:
        raise ValueError(f"Unknown availability filter: {availability}")

    filtered = catalog
    if subject:
        filtered = filtered[
            filtered["subject"].str.casefold() == subject.strip().casefold()
        ]
    if level:
        filtered = filtered[filtered["level"].str.casefold() == level.casefold()]
    if availability == "available":
        filtered = filtered[filtered["copies_available"] > 0]
    elif availability == "reserve_only":
        filtered = filtered[filtered["copies_available"] == 0]
    return filtered.copy()


def validate_filter_payload(payload: Any) -> dict[str, str | None]:
    if not isinstance(payload, dict) or set(payload) != {
        "subject",
        "level",
        "availability",
    }:
        raise InvalidAIOutput(
            "The AI returned invalid search filters. Please rephrase your request."
        )

    subject = payload["subject"]
    level = payload["level"]
    availability = payload["availability"]
    if subject is not None and (
        not isinstance(subject, str) or not subject.strip() or len(subject.strip()) > 80
    ):
        raise InvalidAIOutput("The AI returned an invalid subject filter.")
    if level is not None and (
        not isinstance(level, str)
        or level.casefold() not in {value.casefold() for value in LEVELS}
    ):
        raise InvalidAIOutput("The AI returned an invalid level filter.")
    if not isinstance(availability, str) or availability not in AVAILABILITY_VALUES:
        raise InvalidAIOutput("The AI returned an invalid availability filter.")

    if isinstance(level, str):
        level = next(value for value in LEVELS if value.casefold() == level.casefold())
    return {
        "subject": subject.strip() if isinstance(subject, str) else None,
        "level": level,
        "availability": availability,
    }


def validate_reasons(payload: Any, expected_ids: list[str]) -> dict[str, str]:
    if not isinstance(payload, dict) or set(payload) != {"reasons"}:
        raise InvalidAIOutput("The AI returned invalid result descriptions.")
    reasons = payload["reasons"]
    if not isinstance(reasons, list):
        raise InvalidAIOutput("The AI returned invalid result descriptions.")

    validated: dict[str, str] = {}
    for item in reasons:
        if not isinstance(item, dict) or set(item) != {"book_id", "reason"}:
            raise InvalidAIOutput("The AI returned invalid result descriptions.")
        book_id, reason = item["book_id"], item["reason"]
        if (
            not isinstance(book_id, str)
            or book_id not in expected_ids
            or book_id in validated
            or not isinstance(reason, str)
            or not reason.strip()
            or len(reason.strip()) > 200
            or "\n" in reason
            or "\r" in reason
        ):
            raise InvalidAIOutput("The AI returned invalid result descriptions.")
        validated[book_id] = reason.strip()

    if set(validated) != set(expected_ids):
        raise InvalidAIOutput("The AI did not describe every matching result.")
    return validated


def validate_suggestions(payload: Any, known_subjects: list[str]) -> list[str]:
    if not isinstance(payload, dict) or set(payload) != {"subjects"}:
        raise InvalidAIOutput("The AI returned invalid related-subject suggestions.")
    suggestions = payload["subjects"]
    if not isinstance(suggestions, list) or len(suggestions) > 3:
        raise InvalidAIOutput("The AI returned invalid related-subject suggestions.")

    by_casefold = {subject.casefold(): subject for subject in known_subjects}
    validated: list[str] = []
    for suggestion in suggestions:
        if not isinstance(suggestion, str) or suggestion.casefold() not in by_casefold:
            raise InvalidAIOutput("The AI suggested a subject not in this catalogue.")
        canonical = by_casefold[suggestion.casefold()]
        if canonical not in validated:
            validated.append(canonical)
    return validated


def read_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")


def call_groq(client: Groq, system_prompt: str, user_prompt: str) -> Any:
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        response_format={"type": "json_object"},
        temperature=0.1,
        max_tokens=800,
    )
    if not response.choices or not response.choices[0].message.content:
        raise InvalidAIOutput("The AI returned an empty response. Please try again.")
    try:
        return json.loads(response.choices[0].message.content)
    except json.JSONDecodeError as error:
        raise InvalidAIOutput(
            "The AI response was not valid JSON. Please try again."
        ) from error


def extract_filters(client: Groq, request: str, subjects: list[str]) -> dict[str, str | None]:
    payload = call_groq(
        client,
        read_prompt("filter_extraction.txt"),
        json.dumps({"request": request, "catalogue_subjects": subjects}),
    )
    return validate_filter_payload(payload)


def explain_results(
    client: Groq, request: str, results: pd.DataFrame
) -> dict[str, str]:
    prompt_rows = results[["book_id", "title", "subject", "level", "copies_available"]]
    payload = call_groq(
        client,
        read_prompt("result_explanations.txt"),
        json.dumps(
            {"request": request, "results": prompt_rows.to_dict(orient="records")},
            ensure_ascii=False,
        ),
    )
    return validate_reasons(payload, prompt_rows["book_id"].astype(str).tolist())


def suggest_subjects(
    client: Groq, request: str, subjects: list[str]
) -> list[str]:
    payload = call_groq(
        client,
        read_prompt("related_subjects.txt"),
        json.dumps({"request": request, "catalogue_subjects": subjects}),
    )
    return validate_suggestions(payload, subjects)


def get_api_key() -> str | None:
    load_dotenv(APP_DIR / ".env")
    try:
        secret_key = st.secrets.get("GROQ_API_KEY")
    except st.errors.StreamlitSecretNotFoundError:
        secret_key = None
    return secret_key or os.getenv("GROQ_API_KEY")


def load_uploaded_catalog(uploaded_file: Any) -> pd.DataFrame:
    try:
        raw_data = pd.read_csv(uploaded_file)
    except (pd.errors.EmptyDataError, pd.errors.ParserError, UnicodeDecodeError) as error:
        raise ValueError(
            "Could not read this file as CSV. Check the file format and try again."
        ) from error
    return validate_catalog(raw_data)


def render_results(results: pd.DataFrame, reasons: dict[str, str]) -> None:
    display = results[["title", "author", "shelf", "copies_available", "book_id"]].copy()
    display["availability"] = display["copies_available"].map(
        lambda count: "Reserve only" if count == 0 else f"Available ({count})"
    )
    display["why this fits"] = display["book_id"].astype(str).map(reasons)
    display = display.rename(columns={"copies_available": "copies"})
    display = display[["title", "author", "shelf", "availability", "why this fits", "book_id"]]
    display = display.rename(columns={"book_id": "catalogue ID"})

    def highlight_reserve_only(row: pd.Series) -> list[str]:
        color = "background-color: #fff0f0" if row["availability"] == "Reserve only" else ""
        return [color] * len(row)

    st.dataframe(
        display.style.apply(highlight_reserve_only, axis=1),
        use_container_width=True,
        hide_index=True,
    )


def main() -> None:
    st.set_page_config(page_title="Library Catalogue Search", page_icon="📚")
    st.title("Library Catalogue Search")
    st.write("Upload a catalogue and describe the books you are looking for.")

    uploaded_file = st.file_uploader("Upload a catalogue CSV", type=["csv"])
    try:
        if uploaded_file is not None:
            catalog = load_uploaded_catalog(uploaded_file)
            st.success("Uploaded catalogue validated.")
        else:
            catalog = validate_catalog(pd.read_csv(SAMPLE_CSV))
            st.info("Showing the bundled sample catalogue. Upload a CSV to use your own.")
    except (ValueError, OSError, pd.errors.ParserError) as error:
        st.error(str(error))
        st.stop()

    st.subheader("Catalogue preview")
    st.dataframe(catalog.head(10), use_container_width=True, hide_index=True)
    subjects = sorted(catalog["subject"].drop_duplicates().tolist())

    with st.sidebar:
        st.header("Pandas filters")
        level_choice = st.selectbox("Level", ["All levels", *LEVELS])
        availability_choice = st.selectbox(
            "Availability",
            ["Any", "Available now", "Reserve only"],
        )

    request = st.text_input(
        "What would you like to find?",
        placeholder="For example: beginner database books that are available now",
    )
    if not st.button("Search catalogue", type="primary"):
        return
    if not request.strip():
        st.error("Enter a book search request before searching.")
        return

    api_key = get_api_key()
    if not api_key:
        st.error("Groq API key not found. Set GROQ_API_KEY in Streamlit secrets or .env.")
        return

    client = Groq(api_key=api_key)
    try:
        extracted = extract_filters(client, request.strip(), subjects)
        st.caption("AI-extracted search filters")
        st.json(extracted)

        results = apply_filters(
            catalog,
            subject=extracted["subject"],
            level=extracted["level"],
            availability=extracted["availability"] or "any",
        )
        manual_level = None if level_choice == "All levels" else level_choice
        manual_availability = {
            "Any": "any",
            "Available now": "available",
            "Reserve only": "reserve_only",
        }[availability_choice]
        results = apply_filters(
            results, level=manual_level, availability=manual_availability
        )

        if results.empty:
            st.warning("No books matched those filters.")
            suggestions = suggest_subjects(client, request.strip(), subjects)
            if suggestions:
                st.write("Related subjects to try: " + ", ".join(suggestions))
            else:
                st.info("No related subjects were found in this catalogue.")
            return

        if results.shape[0] > MAX_RESULTS:
            st.info(
                f"Showing the top {MAX_RESULTS} of {results.shape[0]} matches by available copies."
            )
        display_results = results.sort_values(
            ["copies_available", "title"], ascending=[False, True]
        ).head(MAX_RESULTS)
        reasons = explain_results(client, request.strip(), display_results)
        st.subheader(f"Search results ({results.shape[0]} matches)")
        render_results(display_results, reasons)
    except InvalidAIOutput as error:
        st.error(str(error))
    except APIError as error:
        st.error(f"Groq API request failed: {error}")


if __name__ == "__main__":
    main()
