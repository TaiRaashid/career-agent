import pytest
from pydantic import TypeAdapter, ValidationError

from career_agent.models import CandidateProfile, Job, SearchResults, Text
from career_agent.samples import JOBS, PROFILE


def test_search_text_is_trimmed():
    assert TypeAdapter(Text).validate_python("  Python  ") == "Python"


@pytest.mark.parametrize("invalid", [" ", "x" * 201, 123])
def test_invalid_search_text(invalid):
    with pytest.raises(ValidationError):
        TypeAdapter(Text).validate_python(invalid)


def test_catalog_has_unique_ids_and_summaries_omit_descriptions():
    assert len({job.job_id for job in JOBS}) == len(JOBS)
    results = SearchResults(jobs=list(JOBS)).model_dump()
    assert all("description" not in item for item in results["jobs"])


def test_invalid_output_data_is_rejected():
    with pytest.raises(ValidationError):
        Job.model_validate({**JOBS[0].model_dump(), "job_id": "123"})
    with pytest.raises(ValidationError):
        CandidateProfile.model_validate({**PROFILE.model_dump(), "skills": []})
