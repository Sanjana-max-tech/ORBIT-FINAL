class RequirementClassifier:

    def __init__(self):

        self.categories = {

            "functional": [
                "create", "register", "login", "manage",
                "generate", "track", "upload", "download",
                "process", "allow", "enable", "provide"
            ],

            "non_functional": [
                "performance", "scalable", "availability",
                "reliability", "response time", "concurrent",
                "fast", "efficient", "uptime"
            ],

            "technical": [
                "python", "java", "react", "fastapi",
                "mysql", "mongodb", "api", "framework",
                "microservices", "architecture"
            ],

            "infrastructure": [
                "cloud", "server", "storage", "cpu",
                "memory", "ram", "gpu", "deployment",
                "container", "docker", "kubernetes"
            ],

            "security": [
                "authentication", "authorization",
                "encryption", "secure", "password",
                "access control", "role-based",
                "multi-factor", "audit"
            ],

            "business": [
                "revenue", "business", "customer satisfaction",
                "cost reduction", "profit", "business objective",
                "target market", "roi"
            ]
        }

    def classify(self, requirement: str) -> dict:

        text = requirement.lower()

        scores = {}

        for category, keywords in self.categories.items():

            score = sum(
                1 for keyword in keywords
                if keyword in text
            )

            if score > 0:
                scores[category] = score

        if not scores:
            return {
                "requirement": requirement,
                "category": "unclassified",
                "confidence": 0.0
            }

        best_category = max(scores, key=scores.get)

        total_matches = sum(scores.values())

        confidence = scores[best_category] / total_matches

        return {
            "requirement": requirement,
            "category": best_category,
            "confidence": round(confidence, 2)
        }


classifier = RequirementClassifier()


def classify_requirement(requirement: str) -> dict:

    return classifier.classify(requirement)