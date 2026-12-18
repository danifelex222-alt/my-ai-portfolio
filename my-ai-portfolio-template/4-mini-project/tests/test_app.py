import pandas as pd
import pytest

from app import (
    InvalidAIOutput,
    apply_filters,
    validate_catalog,
    validate_filter_payload,
    validate_reasons,
    validate_suggestions,
)


@pytest.fixture
def catalogue() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "book_id": "BK001",
                "title": "Database Basics",
                "author": "A. Writer",
                "subject": "Database",
                "level": "Beginner",
                "copies_available": 2,
                "shelf": "A-01",
            },
            {
                "book_id": "BK002",
                "title": "Database Systems",
                "author": "B. Writer",
                "subject": "Database",
                "level": "Intermediate",
                "copies_available": 0,
                "shelf": "A-02",
            },
            {
                "book_id": "BK003",
                "title": "Python Basics",
                "author": "C. Writer",
                "subject": "Programming",
                "level": "Beginner",
                "copies_available": 3,
                "shelf": "B-01",
            },
        ]
    )


def test_validate_catalog_accepts_valid_rows(catalogue):
    validated = validate_catalog(catalogue)
    assert len(validated) == 3
    assert validated["copies_available"].dtype.kind in "iu"


def test_validate_catalog_rejects_empty_data():
    with pytest.raises(ValueError, match="no data rows"):
        validate_catalog(pd.DataFrame())


def test_validate_catalog_reports_missing_required_column(catalogue):
    with pytest.raises(ValueError, match="shelf"):
        validate_catalog(catalogue.drop(columns=["shelf"]))


def test_validate_catalog_generates_ids_when_optional_book_id_is_missing(catalogue):
    validated = validate_catalog(catalogue.drop(columns=["book_id"]))
    assert validated["book_id"].tolist() == ["ROW-0001", "ROW-0002", "ROW-0003"]


@pytest.mark.parametrize("copies", ["many", -1, 1.5])
def test_validate_catalog_rejects_invalid_copy_counts(catalogue, copies):
    catalogue["copies_available"] = catalogue["copies_available"].astype(object)
    catalogue.loc[0, "copies_available"] = copies
    with pytest.raises(ValueError, match="copies_available"):
        validate_catalog(catalogue)


def test_apply_filters_combines_subject_level_and_availability(catalogue):
    matches = apply_filters(
        catalogue, subject="database", level="Beginner", availability="available"
    )
    assert matches["book_id"].tolist() == ["BK001"]


def test_available_filter_excludes_zero_copies(catalogue):
    matches = apply_filters(catalogue, availability="available")
    assert matches["copies_available"].gt(0).all()


def test_reserve_only_filter_keeps_zero_copies(catalogue):
    matches = apply_filters(catalogue, availability="reserve_only")
    assert matches["book_id"].tolist() == ["BK002"]


def test_unknown_availability_filter_is_rejected(catalogue):
    with pytest.raises(ValueError, match="Unknown availability"):
        apply_filters(catalogue, availability="soon")


def test_filter_payload_normalizes_level_case():
    filters = validate_filter_payload(
        {"subject": "Database", "level": "beginner", "availability": "available"}
    )
    assert filters == {
        "subject": "Database",
        "level": "Beginner",
        "availability": "available",
    }


def test_filter_payload_rejects_invalid_availability():
    with pytest.raises(InvalidAIOutput, match="availability"):
        validate_filter_payload(
            {"subject": None, "level": None, "availability": "in_stock"}
        )


def test_result_reasons_require_exactly_one_reason_per_book():
    result = validate_reasons(
        {
            "reasons": [
                {"book_id": "BK001", "reason": "Matches the requested level."}
            ]
        },
        ["BK001"],
    )
    assert result["BK001"] == "Matches the requested level."


def test_result_reasons_reject_missing_or_multiline_reasons():
    with pytest.raises(InvalidAIOutput):
        validate_reasons({"reasons": []}, ["BK001"])
    with pytest.raises(InvalidAIOutput):
        validate_reasons(
            {"reasons": [{"book_id": "BK001", "reason": "First line\nSecond line"}]},
            ["BK001"],
        )


def test_suggestions_are_limited_to_catalogue_subjects():
    subjects = validate_suggestions(
        {"subjects": ["Programming", "Database"]}, ["Database", "Programming"]
    )
    assert subjects == ["Programming", "Database"]


def test_suggestions_reject_unknown_subjects():
    with pytest.raises(InvalidAIOutput, match="not in this catalogue"):
        validate_suggestions({"subjects": ["Astrophysics"]}, ["Database"])
