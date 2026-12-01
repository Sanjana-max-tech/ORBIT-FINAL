import re


class RequirementExtractor:

    def __init__(self):

        self.sentence_endings = re.compile(r"(?<=[.!?])\s+|\n+|;+")
        self.requirement_pattern = re.compile(
            r"\b(?:must|shall|should|need(?:s|ed)?\s+to|have\s+to|"
            r"require(?:s|d)?|allow(?:s)?|enable(?:s)?|provide(?:s)?|"
            r"support(?:s)?|ensure(?:s)?|implement|create|manage|track|"
            r"generate|build|let(?:s)?\s+users?|users?\s+(?:can|should|must)|"
            r"i\s+(?:want|need)|we\s+(?:want|need))\b",
            re.IGNORECASE,
        )

    def extract(self, project_description: str) -> list:

        sentences = self.sentence_endings.split(project_description.strip())

        requirements = []

        for sentence in sentences:

            sentence = sentence.strip()
            sentence = re.sub(r"^(?:[-*•]+|\d+[.)])\s*", "", sentence)

            if not sentence:
                continue

            # An exclusion states a scope boundary, not a feature to implement.
            if re.search(r"\b(?:does|do) not (?:require|need)\b", sentence, re.IGNORECASE):
                sentence = re.split(r"\b(?:and\s+)?(?:does|do) not (?:require|need)\b",
                                    sentence, maxsplit=1, flags=re.IGNORECASE)[0].strip(" ,")

            if self.requirement_pattern.search(sentence):
                requirements.append(sentence)

        return requirements


extractor = RequirementExtractor()


def extract_requirements(project_description: str) -> list:

    return extractor.extract(project_description)
