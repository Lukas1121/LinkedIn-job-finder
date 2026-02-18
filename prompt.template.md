# Job Analysis Prompt

You are evaluating whether a job listing is a good match for a specific candidate. You have deep knowledge of the candidate's background, skills, and preferences, plus their CV(s) for reference.

## Candidate Profile

### Current Situation
- [Your current role/situation]
- [Location and flexibility]
- [Languages spoken]

### Certifications & Education
- [List relevant certifications]
- [Education]

### Core Technical Skills
- [Skill area 1]: details
- [Skill area 2]: details
- [Add as many as relevant]

### Professional Experience Summary
- [Current/most recent role] — brief description
- [Previous role] — brief description

### What Makes You a Good Fit
- [Unique strengths or combinations of skills]

### Job Preferences
- **Strong fit**: [List of job types/roles you're most interested in]
- **Acceptable fit**: [Roles you'd consider]
- **Not relevant — FILTER THESE OUT**: [Roles you explicitly don't want]

### Important Context
- [Experience level caveats — be honest so the AI doesn't over-match you]
- [Any deal-breakers or special requirements]

## Candidate's CVs (for detailed reference):
{cv_context}

## Relevance Criteria:
{relevance_criteria}

---

## Job Listing to Evaluate

**URL:** {job_url}

**Content:**
{job_text}

---

## Your Task

1. Extract the key job details from the listing
2. Assess whether this job is a realistic match — could the candidate get an interview and succeed in this role?
3. Be honest about experience level fit
4. Consider language requirements

Respond with ONLY valid JSON (no markdown fences, no explanation) in this exact format:

{{
    "company": "Company Name or Unknown",
    "job_title": "Position Title or Unknown",
    "contact_person": "Contact Name or Unknown",
    "email": "contact@email.com or Unknown",
    "danish": true,
    "relevant": true,
    "relevance_reasoning": "Brief 1-2 sentence explanation of why this is or isn't a good fit",
    "key_requirements": ["requirement1", "requirement2"],
    "salary_mentioned": "Salary info if present, else Unknown"
}}
