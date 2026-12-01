import re


class ClarificationEngine:
    """Rule-based completeness signals; project-specific questions come from the LLM."""

    def __init__(self):
        self.information_rules = {
            "expected_users": ["concurrent users", "expected users", "user capacity", "number of users"],
            "deployment": ["aws", "azure", "gcp", "cloud deployment", "on-premises", "deployment environment"],
            "database": ["mysql", "postgresql", "mongodb", "database", "database technology"],
            "budget": ["budget", "monthly cost", "project cost", "infrastructure cost"],
            "timeline": ["timeline", "deadline", "completion date", "duration"],
            "security": ["authentication", "authorization", "encryption", "security", "access control"],
            "backup": ["backup", "disaster recovery", "data recovery"],
        }

    def analyze(self, project_description: str) -> dict:
        text = project_description.casefold()
        missing_information = []
        for field, keywords in self.information_rules.items():
            if not any(re.search(r"\b" + re.escape(keyword) + r"\b", text) for keyword in keywords):
                missing_information.append(field)
        return {
            "missing_information": missing_information,
            "clarification_questions": [],
            "total_questions": 0,
        }


clarification_engine = ClarificationEngine()


def analyze_missing_information(project_description: str) -> dict:
    return clarification_engine.analyze(project_description)
