"""Fictional fixtures validated at import time."""

from .models import CandidateProfile, Job

JOBS = (
    Job(
        job_id="job-001",
        title="Backend Engineering Intern",
        company="Lantern Finch Labs",
        location="Remote",
        skills=("Python", "SQL", "Git"),
        description="Build inventory APIs and test database queries for a board game library.",
    ),
    Job(
        job_id="job-002",
        title="Junior Data Analyst",
        company="Cobalt Acorn Analytics",
        location="Pune",
        skills=("Python", "SQL", "Pandas"),
        description="Clean bicycle trip data and report on weekly ridership.",
    ),
    Job(
        job_id="job-003",
        title="Frontend Engineering Intern",
        company="Orbit Thimble Studio",
        location="Remote",
        skills=("TypeScript", "React", "CSS"),
        description="Create accessible scheduling components for community workshops.",
    ),
)

PROFILE = CandidateProfile(
    name="Demo Candidate",
    education="BSc Software Engineering student",
    skills=("Python", "Git", "SQL"),
    preferred_location="Remote",
)
