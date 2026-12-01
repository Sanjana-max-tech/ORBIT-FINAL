class RequirementPriorityEngine:

    def __init__(self):

        self.high_priority_keywords = [
            "security",
            "authentication",
            "authorization",
            "payment",
            "data protection",
            "data loss",
            "critical",
            "mandatory",
            "essential",
            "failure"
        ]

        self.medium_priority_keywords = [
            "report",
            "dashboard",
            "notification",
            "analytics",
            "monitoring",
            "export",
            "search"
        ]

        self.low_priority_keywords = [
            "theme",
            "animation",
            "customization",
            "appearance",
            "optional",
            "cosmetic"
        ]

    def calculate_priority(self, requirement: str) -> dict:

        text = requirement.lower()

        high_matches = [
            word for word in self.high_priority_keywords
            if word in text
        ]

        medium_matches = [
            word for word in self.medium_priority_keywords
            if word in text
        ]

        low_matches = [
            word for word in self.low_priority_keywords
            if word in text
        ]

        if high_matches:
            priority = "high"
            reason = f"Important keywords identified: {high_matches}"

        elif low_matches:
            priority = "low"
            reason = f"Optional or cosmetic functionality: {low_matches}"

        elif medium_matches:
            priority = "medium"
            reason = f"Supporting functionality identified: {medium_matches}"

        else:
            priority = "medium"
            reason = "Default priority assigned; further assessment required."

        return {
            "requirement": requirement,
            "priority": priority,
            "reason": reason
        }


priority_engine = RequirementPriorityEngine()


def calculate_priority(requirement: str) -> dict:

    return priority_engine.calculate_priority(requirement)