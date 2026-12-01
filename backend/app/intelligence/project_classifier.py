"""Deterministic, extensible project classification and complexity signals."""
import re


class ProjectClassifier:
    """Classify common project language without inventing a technology stack.

    The vocabularies are data, so deployments can extend them without changing
    the analysis pipeline. A semantic project type from the LLM is used only
    when these explicit cues do not identify a type.
    """

    PROJECT_TYPES = {
        "website": ("website", "landing page", "marketing site"),
        "web application": ("web application", "web app", "portal", "online platform", "online learning", "learning platform", "web-based"),
        "mobile application": ("mobile app", "mobile application", "ios app", "android app"),
        "desktop application": ("desktop app", "desktop application"),
        "enterprise application": ("enterprise system", "enterprise application", "erp", "crm"),
        "AI application": ("artificial intelligence", " ai ", " ai-based", "llm", "generative ai", "chatbot"),
        "machine learning application": ("machine learning", " ml model", "predictive model"),
        "API/backend system": ("api service", "rest api", "graphql api", "backend service", "back-end system", "microservice"),
        "SaaS platform": ("saas", "subscription platform", "multi-tenant"),
        "e-commerce application": ("e-commerce", "ecommerce", "online store", "shopping platform"),
        "data analytics platform": ("analytics platform", "data analytics", "business intelligence", "dashboard"),
        "data platform": ("data platform", "data lake", "data warehouse", "etl pipeline"),
        "automation system": ("automation system", "automate", "workflow automation", "RPA"),
    }
    BUSINESS_DOMAINS = {
        "Healthcare": ("healthcare", "hospital", "patient", "clinical", "medical"),
        "Finance": ("finance", "financial", "investment", "accounting", "expense tracker", "expenses"),
        "Education": ("education", "learning", "course", "student", "teacher", "school", "university", "college", "students"),
        "E-commerce": ("e-commerce", "ecommerce", "online store", "shopping", "product catalog"),
        "Logistics": ("logistics", "shipping", "delivery", "fleet", "shipment"),
        "Manufacturing": ("manufacturing", "factory", "production line"),
        "Banking": ("bank", "banking", "loan", "payment account"),
        "Human resources": ("human resources", "hr system", "employee", "recruitment", "recruiter", "recruiters", "payroll"),
        "Retail": ("retail", "point of sale", "store inventory"),
        "Agriculture": ("agriculture", "farming", "farmer", "crop"),
        "Entertainment": ("entertainment", "streaming", "media platform", "gaming"),
        "Government": ("government", "public service", "municipal", "citizen services"),
        "Enterprise": ("enterprise", "workflow system", "purchase request"),
        "Social": ("community app", "social platform", "members publish", "follow topics"),
    }
    TECHNOLOGIES = (
        "Python", "Java", "JavaScript", "TypeScript", "C#", "C++", "Go", "Rust",
        "FastAPI", "Django", "Flask", "Spring Boot", "React", "Angular", "Vue", "Next.js",
        "PostgreSQL", "MySQL", "MongoDB", "Redis", "SQLite", "AWS", "Azure", "GCP", "Kubernetes", "Docker", "Ollama",
        "Firebase", "OpenAI API", "Stripe API", "AWS Lambda", "AWS S3", "Amazon S3",
        "Azure Functions", "Azure SQL Database", "Google Gemini API", "Google Sheets",
    )

    @staticmethod
    def _has(text: str, phrase: str) -> bool:
        phrase = phrase.casefold().strip()
        if not phrase:
            return False
        if re.fullmatch(r"[a-z0-9+#.]+", phrase):
            return bool(re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", text))
        return phrase in text

    def classify(self, text: str, *, llm_project_type: str | None = None) -> dict:
        normalized = f" {text.casefold()} "
        type_signals = {name: [cue.strip() for cue in cues if self._has(normalized, cue)]
                        for name, cues in self.PROJECT_TYPES.items()}
        types = [name for name, cues in type_signals.items() if cues]
        if not types and self._has(normalized, "api"):
            types.append("API/backend system")
            type_signals["API/backend system"] = ["api"]
        channels = {"web application", "mobile application", "desktop application"}
        if len(channels.intersection(types)) > 1 or self._has(normalized, "hybrid application"):
            types.insert(0, "hybrid application")
            type_signals["hybrid application"] = ["multiple application channels"] if len(channels.intersection(types)) > 1 else ["hybrid application"]
        explicit_type = bool(types)
        domains = [name for name, cues in self.BUSINESS_DOMAINS.items()
                   if any(self._has(normalized, cue) for cue in cues)]
        preferences = [name for name in self.TECHNOLOGIES if self._has(normalized, name)]
        if not types and llm_project_type:
            types = [llm_project_type]
        return {
            "project_types": types or ["Other software system"],
            "primary_project_type": types[0] if types else "Other software system",
            "business_domains": domains or ["Other"],
            "primary_business_domain": domains[0] if domains else "Other",
            "technology_preferences": preferences,
            "type_signals": {name: cues for name, cues in type_signals.items() if cues},
            "classification_basis": "explicit_text" if (explicit_type or domains or preferences)
            else "semantic_fallback" if llm_project_type else "fallback",
        }

    @staticmethod
    def assess_complexity(*, modules=(), roles=(), integrations=(), entities=(), technical=None,
                          requirements=(), text="") -> dict:
        """Explainable rule score; each signal contributes at most once."""
        technical = technical or {}
        integrations = list(integrations or [])
        modules, roles, entities = list(modules or []), list(roles or []), list(entities or [])
        requirements = list(requirements or [])
        signals = [
            ("modules", len(modules), 2 if len(modules) >= 6 else 1 if len(modules) >= 3 else 0),
            ("user_roles", len(roles), 2 if len(roles) >= 5 else 1 if len(roles) >= 3 else 0),
            ("external_integrations", len(integrations), 2 if len(integrations) >= 4 else 1 if integrations else 0),
            ("data_entities", len(entities), 2 if len(entities) >= 8 else 1 if len(entities) >= 4 else 0),
            ("requirements", len(requirements), 2 if len(requirements) >= 25 else 1 if len(requirements) >= 12 else 0),
        ]
        text = text.casefold()
        keyword_signals = {
            "security_requirements": ("security", "encryption", "compliance", "hipaa", "pci", "gdpr"),
            "scale_or_performance": ("concurrent users", "high availability", "low latency", "millions of", "real-time"),
            "infrastructure_constraints": ("on-premises", "multi-region", "kubernetes", "disaster recovery"),
            "ai_or_ml": ("machine learning", "artificial intelligence", "generative ai", "llm", "model training"),
        }
        reasons = []
        score = 0
        for name, count, points in signals:
            if points:
                score += points
                reasons.append(f"{count} {name.replace('_', ' ')} contribute {points} point(s).")
        for name, cues in keyword_signals.items():
            present = any(ProjectClassifier._has(text, cue) for cue in cues)
            if present:
                score += 2 if name in {"ai_or_ml", "infrastructure_constraints"} else 1
                reasons.append(f"{name.replace('_', ' ').capitalize()} signals were found in the description.")
        for name in ("security_privacy", "performance", "scalability", "reliability", "availability", "infrastructure"):
            constraints = technical.get(name, [])
            if constraints:
                score += 1
                reasons.append(f"The analysis identified {len(constraints)} {name.replace('_', ' ')} constraint(s).")
        level = "simple" if score <= 1 else "moderate" if score <= 4 else "complex" if score <= 8 else "enterprise-level"
        return {"level": level, "score": score, "reasons": reasons or ["Few scope and delivery complexity signals were identified."],
                "method": "deterministic_rule_score"}


project_classifier = ProjectClassifier()
