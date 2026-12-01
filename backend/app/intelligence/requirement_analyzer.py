from difflib import SequenceMatcher
import hashlib
import re

from app.intelligence.requirement_extractor import extract_requirements
from app.intelligence.requirement_classifier import classify_requirement
from app.intelligence.priority_engine import calculate_priority
from app.intelligence.clarification_engine import analyze_missing_information
from app.services.clarification_resolution import equivalent, mentions_scope, positive_scope, scope_exclusions
from app.intelligence.project_classifier import project_classifier
from app.schemas.llm import (
    AcceptanceCriterion,
    AnalyzedRequirement,
    LLMRequirement,
    ProjectOverview,
    ProjectReadiness,
    ProjectScope,
    ProjectSpecification,
    SpecificationIssue,
    TechnicalConstraint,
    TechnologyPreferences,
    UnifiedAnalysis,
    UserRole,
)
from app.services.llm_service import analyze_project_description


class RequirementAnalyzer:
    TECHNOLOGY_BUCKETS = {
        **dict.fromkeys(("Python", "Java", "JavaScript", "TypeScript", "C#", "C++", "Go", "Rust"), "programming_language"),
        **dict.fromkeys(("React", "Angular", "Vue", "Next.js"), "frontend"),
        **dict.fromkeys(("FastAPI", "Django", "Flask", "Spring Boot"), "backend"),
        **dict.fromkeys(("PostgreSQL", "MySQL", "MongoDB", "Redis", "SQLite"), "database"),
        **dict.fromkeys(("AWS", "Azure", "GCP", "Kubernetes", "Docker"), "deployment"),
        "Ollama": "ai_ml",
    }

    NEGATION_PATTERN = re.compile(
        r"\b(?:no|not|never|without|cannot|can't|mustn't|shouldn't|won't|"
        r"doesn't|don't|isn't|aren't|neither|nor)\b", re.IGNORECASE
    )
    TENTATIVE_PATTERN = re.compile(
        r"\b(?:maybe|might|could|possibly|perhaps|potentially|probably|"
        r"consider|i think|we think|i assume|we assume|would like to)\b",
        re.IGNORECASE,
    )
    VAGUE_CRITERION_PATTERN = re.compile(
        r"\b(?:good|easy|simple|user[- ]friendly|fast|quick|promptly|efficient|properly|"
        r"appropriately|reasonable|seamlessly|robustly|as needed|etc\.?|and so on)\b",
        re.IGNORECASE,
    )
    OBSERVABLE_OUTCOME_PATTERN = re.compile(
        r"\b(?:display\w*|show\w*|return\w*|save\w*|store\w*|create\w*|update\w*|"
        r"delete\w*|remove\w*|send\w*|receive\w*|record\w*|calculate\w*|assign\w*|"
        r"export\w*|download\w*|appear\w*|list\w*|contain\w*|include\w*|"
        r"prevent\w*|reject\w*|allow\w*|block\w*|remain\w*|change\w*|"
        r"confirm\w*|submit\w*|open\w*|close\w*|authenticat\w*|register\w*|"
        r"enroll\w*|process\w*|complete\w*|mark\w*|set\w*|navigate\w*|access\w*|"
        r"log\s+in|login|visible|accessible|available|"
        r"can\s+(?:view|see|open|submit|create|edit|delete|download|export|select|register|sign|"
        r"book|search|filter|access|log\s+in|navigate|choose|upload|manage|add|remove|browse)\w*)\b",
        re.IGNORECASE,
    )

    @classmethod
    def criterion_feedback(cls, description: str) -> str | None:
        """Explain common testability gaps without requiring numeric thresholds."""
        value = " ".join(description.split())
        if not value:
            return "Write an observable result that a reviewer can check."
        vague = cls.VAGUE_CRITERION_PATTERN.search(value)
        if vague:
            return f"Replace the vague phrase '{vague.group(0)}' with a result that can be observed and checked."
        if not cls.OBSERVABLE_OUTCOME_PATTERN.search(value):
            return "Name an observable result, such as what the system displays, saves, returns, or changes."
        return None

    @staticmethod
    def _normalize_evidence(value: str) -> str:
        return " ".join(value.casefold().split())

    @classmethod
    def _evidence_sentence(cls, quote: str, evidence_text: str) -> str | None:
        normalized_quote = cls._normalize_evidence(quote)
        for sentence in re.split(r"(?<=[.!?])\s+|\n+|;+", evidence_text.strip()):
            if normalized_quote and normalized_quote in cls._normalize_evidence(sentence):
                return sentence
        return None

    @classmethod
    def _polarity_matches(cls, requirement_text: str, evidence_sentence: str) -> bool:
        requirement_is_negated = bool(cls.NEGATION_PATTERN.search(requirement_text))
        evidence_is_negated = bool(cls.NEGATION_PATTERN.search(evidence_sentence))
        return requirement_is_negated == evidence_is_negated

    @staticmethod
    def _kind_for(category: str, title: str, description: str) -> str:
        text = f"{title} {description}".casefold()
        if category == "functional":
            return "FR"
        if category in {"non_functional", "security", "infrastructure"}:
            return "NFR"
        if category == "business":
            return "BR"
        if category == "technical" and re.search(r"\b(api|endpoint|rest|graphql)\b", text):
            return "API"
        if re.search(r"\b(database|data model|data record|data entity|store .*data)\b", text):
            return "DATA"
        return "REQ"

    @staticmethod
    def _suggestion_id(kind: str, item: LLMRequirement) -> str:
        seed = " ".join((item.title + " " + item.description).casefold().split())
        digest = hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12]
        return f"{kind}-{digest}"

    @staticmethod
    def _stable_code(prefix: str, value: str) -> str:
        seed = " ".join(value.casefold().split())
        return f"{prefix}-{hashlib.sha256(seed.encode('utf-8')).hexdigest()[:12].upper()}"

    def _trace_structured_item(self, item, trusted_evidence: str, default_origin: str = "inferred"):
        quote = (item.source_text or "").strip()
        sentence = self._evidence_sentence(quote, trusted_evidence) if quote else None
        if sentence and item.origin in {"user_text", "llm_explicit"}:
            return item.model_copy(update={"origin": "llm_explicit"})
        return item.model_copy(update={"origin": default_origin})

    @staticmethod
    def _criteria_supported(criteria, source_text: str | None):
        if not source_text:
            return []
        normalized_source = " ".join(source_text.casefold().split())
        return [
            criterion for criterion in criteria
            if " ".join(criterion.basis.casefold().split()) in normalized_source
        ]

    @staticmethod
    def assess_readiness(
        requirements, objectives, objective_clarity, missing_information,
        critical_missing_information, questions, ambiguities, contradictions,
        *, problem_statement=None, proposed_solution=None, intended_users=None,
        expected_outcomes=None, validate_overview=False,
    ):
        """Return an explainable completeness estimate with explicit blockers."""
        score = 100
        blockers = []
        rationale = []

        if objective_clarity != "clear" or not any(value.strip() for value in objectives):
            blockers.append("The project objective is not clear enough to review.")
            score -= 25
        if validate_overview:
            overview_gaps = []
            if not (problem_statement or "").strip():
                overview_gaps.append("a clear problem statement")
            if not (proposed_solution or "").strip():
                overview_gaps.append("a clear description of the proposed solution")
            if not intended_users:
                overview_gaps.append("the intended users")
            if not expected_outcomes:
                overview_gaps.append("the expected outcomes")
            if overview_gaps:
                blockers.append("Clarify " + ", ".join(overview_gaps) + " before specification review.")
                score -= min(10 * len(overview_gaps), 35)
        if not requirements:
            blockers.append("No confirmed requirements have been identified.")
            score -= 30
        if critical_missing_information:
            blockers.extend(f"Essential information is missing: {item}." for item in critical_missing_information)
            score -= min(15 * len(critical_missing_information), 45)
        if contradictions:
            blockers.append(f"{len(contradictions)} unresolved contradiction(s) remain.")
            score -= min(25 * len(contradictions), 50)

        high_ambiguities = [issue for issue in ambiguities if getattr(issue, "severity", None) == "high"]
        if high_ambiguities:
            blockers.append(f"{len(high_ambiguities)} high-severity ambiguity/ambiguities remain.")
            score -= min(15 * len(high_ambiguities), 30)

        open_questions = [question for question in questions if str(question).strip()]
        if open_questions:
            blockers.append(f"{len(open_questions)} clarification question(s) remain unanswered.")
            score -= min(8 * len(open_questions), 32)

        missing_criteria = [
            item for item in requirements
            if getattr(item, "requirement_kind", None) == "FR"
            and getattr(item, "priority", "medium") != "low"
            and not getattr(item, "acceptance_criteria", [])
        ]
        if missing_criteria:
            blockers.append(
                f"{len(missing_criteria)} major functional requirement(s) need measurable acceptance criteria."
            )
            score -= min(10 * len(missing_criteria), 30)

        unclear_criteria = []
        for item in requirements:
            if getattr(item, "requirement_kind", None) != "FR" or getattr(item, "priority", "medium") == "low":
                continue
            for criterion in getattr(item, "acceptance_criteria", []) or []:
                description = getattr(criterion, "description", "")
                feedback = RequirementAnalyzer.criterion_feedback(description)
                if feedback:
                    code = getattr(item, "requirement_id", None) or getattr(item, "title", "requirement")
                    unclear_criteria.append(f"{code}: {feedback}")
        if unclear_criteria:
            blockers.extend(f"Acceptance criterion needs revision: {item}" for item in unclear_criteria)
            score -= min(5 * len(unclear_criteria), 25)

        missing = set(missing_information) | set(critical_missing_information)
        if missing:
            rationale.append(f"{len(missing)} unresolved information area(s) affect completeness.")
            score -= min(2 * len(missing), 14)
        other_ambiguities = len(ambiguities) - len(high_ambiguities)
        if other_ambiguities:
            rationale.append(f"{other_ambiguities} lower-severity ambiguity/ambiguities need review.")
            score -= min(4 * other_ambiguities, 30)

        score = max(0, score)
        # Readiness is a blocker-based decision. The score remains an explanatory
        # summary for existing clients, but must not act as a hidden threshold.
        status = "ready_for_review" if not blockers else "needs_clarification"
        rationale = blockers + rationale
        if status == "ready_for_review":
            rationale.append("No critical blockers were identified; review the specification with stakeholders before implementation.")
        elif not rationale:
            rationale.append("The specification has unresolved gaps that prevent review readiness.")
        return ProjectReadiness(score=score, status=status, rationale=rationale)

    async def analyze_with_llm(
        self, project_id: int, project_description: str, context: str | None = None,
        audience: str = "beginner", evidence_text: str | None = None,
        project_name: str | None = None,
    ):
        """Combine deterministic extraction and validated model findings."""
        rules = self.analyze(project_id, project_description)
        semantic = await analyze_project_description(project_description, context, audience, project_id=project_id)

        # Keep directly named audiences available when a constrained local
        # model omits the role array. These are mentions from the user's brief,
        # not invented workflow permissions or decisions.
        if not semantic.user_roles:
            role_terms = {
                "Student": r"\bstudents?\b",
                "Instructor": r"\binstructors?\b",
                "Teacher": r"\bteachers?\b",
                "Administrator": r"\badmins?\b|\badministrators?\b",
                "Customer": r"\bcustomers?\b|\bbuyers?\b",
                "Seller": r"\bsellers?\b|\bvendors?\b|\bmerchants?\b",
                "Patient": r"\bpatients?\b",
                "Clinician": r"\bclinicians?\b|\bproviders?\b",
                "Employee": r"\bemployees?\b|\bstaff\b",
                "Manager": r"\bmanagers?\b",
                "Farmer": r"\bfarmers?\b",
            }
            detected_roles = []
            for name, pattern in role_terms.items():
                match = re.search(pattern, project_description, re.IGNORECASE)
                if match:
                    detected_roles.append(UserRole(
                        name=name,
                        description="Named as an intended user in the project description.",
                        source_text=match.group(0),
                        origin="llm_explicit",
                    ))
            if detected_roles:
                semantic = semantic.model_copy(update={
                    "user_roles": detected_roles,
                    "intended_users": semantic.intended_users or [item.name for item in detected_roles],
                })
        if not semantic.intended_users and semantic.user_roles:
            semantic = semantic.model_copy(update={
                "intended_users": [item.name for item in semantic.user_roles],
            })

        # These checks filter obvious evidence, polarity, and tentative-language
        # mismatches. They do not prove semantic entailment.
        trusted_evidence = "\n".join(part for part in (project_description, evidence_text or "") if part)
        evidence_requirements = []
        inferred_requirements = list(semantic.inferred_requirements)
        evidence_contradictions = list(semantic.contradictions)
        exclusions = scope_exclusions(project_description)
        for item in semantic.requirements:
            quote = (item.source_text or "").strip()
            sentence = self._evidence_sentence(quote, trusted_evidence) if quote else None
            polarity_matches = bool(sentence) and self._polarity_matches(item.description, sentence or "")
            tentative = bool(sentence and self.TENTATIVE_PATTERN.search(sentence))

            if item.evidence_assessment == "contradicted" or (sentence and not polarity_matches):
                if mentions_scope(item.title, exclusions):
                    continue  # A model proposal does not contradict an explicit user exclusion.
                evidence_contradictions.append(SpecificationIssue(
                    description=f"The source evidence does not support the proposed requirement: {item.title}.",
                    related_requirement_titles=[item.title],
                    clarification_question=f"Should '{item.title}' be included, given the cited project statement?",
                    severity="high",
                ))
            elif item.evidence_assessment == "supported" and sentence and polarity_matches and not tentative:
                evidence_requirements.append(item)
            else:
                inferred_requirements.append(LLMRequirement.model_validate({
                    **item.model_dump(), "evidence": "inferred",
                }))

        semantic = semantic.model_copy(update={
            "requirements": evidence_requirements,
            "inferred_requirements": inferred_requirements,
            "contradictions": evidence_contradictions,
        })

        checked_dependencies = []
        for dependency in semantic.dependencies:
            quote = (dependency.source_text or "").strip()
            sentence = self._evidence_sentence(quote, trusted_evidence) if quote else None
            origin = "llm_explicit" if sentence and dependency.origin in {"user_text", "llm_explicit"} else "inferred"
            seed = f"{dependency.requirement_title.casefold().strip()} -> {dependency.depends_on_title.casefold().strip()}"
            checked_dependencies.append(dependency.model_copy(update={
                "dependency_id": self._stable_code("DEP", seed),
                "origin": origin,
            }))
        semantic = semantic.model_copy(update={
            "dependencies": checked_dependencies,
            "business_rules": [
                self._trace_structured_item(rule, trusted_evidence).model_copy(update={
                    "rule_id": self._stable_code("BR", rule.description)
                })
                for rule in semantic.business_rules
            ],
            "user_roles": [
                self._trace_structured_item(role, trusted_evidence)
                for role in semantic.user_roles
            ],
            "workflows": [
                self._trace_structured_item(workflow, trusted_evidence)
                for workflow in semantic.workflows
            ],
            "data_entities": [
                self._trace_structured_item(entity, trusted_evidence)
                for entity in semantic.data_entities
            ],
        })

        technical = semantic.technical_specification
        technical_fields = (
            "programming_language", "frontend", "backend", "database", "ai_ml", "apis",
            "integrations", "infrastructure", "deployment",
            "authentication", "authorization", "security_privacy", "performance",
            "scalability", "reliability", "availability", "accessibility", "constraints",
        )
        technical_updates = {
            name: [
                self._trace_structured_item(item, trusted_evidence, default_origin="recommendation")
                for item in getattr(technical, name)
            ]
            for name in technical_fields
        }
        for field_name, values in (
            ("integrations", semantic.external_integrations),
            ("security_privacy", semantic.security_requirements),
            ("infrastructure", semantic.infrastructure_requirements),
        ):
            existing_descriptions = {
                " ".join(item.description.casefold().split())
                for item in technical_updates[field_name]
            }
            for value in values:
                normalized = " ".join(value.casefold().split())
                if normalized and normalized not in existing_descriptions:
                    sentence = self._evidence_sentence(value, trusted_evidence)
                    technical_updates[field_name].append(TechnicalConstraint(
                        description=value,
                        source_text=sentence,
                        origin="llm_explicit" if sentence else "recommendation",
                    ))
                    existing_descriptions.add(normalized)
        semantic = semantic.model_copy(update={
            "technical_specification": technical.model_copy(update=technical_updates),
        })

        unified: list[dict] = []
        for item in rules["requirements"]:
            category = item["category"]
            unified.append({
                **item,
                "origin": "user_text",
                "requirement_kind": self._kind_for(category, item["title"], item["description"]),
                "acceptance_criteria": [
                    AcceptanceCriterion(description=item["description"], basis=item["source_text"])
                ] if self._coordinated_actions(item["source_text"]) else [],
                "validation_status": "draft",
            })

        for item in semantic.requirements:
            actions = self._coordinated_actions(item.description)
            if actions and all(any(equivalent(action, rule["description"]) for rule in unified) for action in actions):
                continue  # The deterministic extractor already expands the same action list.
            candidate = f"{item.title} {item.description}".casefold().strip()
            duplicate = None
            for index, existing in enumerate(unified):
                known = f"{existing['title']} {existing['description']}".casefold().strip()
                if candidate == known or (
                    self._coordinated_actions(existing["source_text"]) and equivalent(item.description, existing["description"])
                ) or SequenceMatcher(None, candidate, known).ratio() >= 0.88:
                    duplicate = index
                    break

            source_text = item.source_text or item.description
            supported_criteria = self._criteria_supported(item.acceptance_criteria, source_text)
            if duplicate is not None:
                existing = unified[duplicate]
                # Keep the deterministic extractor's user provenance, while
                # allowing a better, evidence-checked semantic label to enrich
                # a duplicate it recognized.
                if item.evidence_assessment == "supported" and len(item.title) < len(existing["title"]):
                    existing["title"] = item.title
                if existing["category"] == "unclassified":
                    existing["category"] = item.category
                if existing["requirement_kind"] == "REQ":
                    existing["requirement_kind"] = item.requirement_kind
                known = {" ".join(c.basis.casefold().split()) for c in existing["acceptance_criteria"]}
                existing["acceptance_criteria"].extend(
                    criterion for criterion in supported_criteria
                    if " ".join(criterion.basis.casefold().split()) not in known
                )
                continue

            rule_classification = classify_requirement(item.description)
            rule_priority = calculate_priority(item.description)
            category = rule_classification["category"] if rule_classification["category"] != "unclassified" else item.category
            unified.append({
                "title": item.title,
                "description": item.description,
                "category": category,
                "priority": rule_priority["priority"],
                "confidence": rule_classification["confidence"] or item.confidence,
                "source_text": source_text,
                "origin": "llm_explicit",
                "requirement_kind": item.requirement_kind or self._kind_for(category, item.title, item.description),
                "acceptance_criteria": supported_criteria,
                "validation_status": "draft",
            })

        requirements = [AnalyzedRequirement.model_validate(item) for item in unified]

        def unique(values: list[str]) -> list[str]:
            result = []
            seen = set()
            for value in values:
                key = value.casefold().strip()
                if key and key not in seen:
                    seen.add(key)
                    result.append(value)
            return result

        missing_information = unique(semantic.missing_information)
        blocking_issues = [*semantic.contradictions, *(issue for issue in semantic.ambiguities if issue.severity == "high")]
        blocker_questions = [
            issue.clarification_question for issue in blocking_issues if issue.clarification_question
        ]
        questions = unique([
            *blocker_questions,
            *(question for question in semantic.clarification_questions if any(
                equivalent(question, gap) for gap in semantic.critical_missing_information
            )),
        ])
        for gap in semantic.critical_missing_information:
            if not any(equivalent(question, gap) for question in questions):
                questions.append(gap if gap.endswith("?") else f"What needs to be decided about {gap.rstrip('.')}?")
        prioritized_questions = []
        for question in questions:
            lowered = question.casefold()
            category = next((name for name, terms in {
                "security": ("security", "privacy", "personal data", "authentication"),
                "integrations": ("integration", "payment", "provider", "third-party"),
                "scale": ("users", "traffic", "performance", "scale"),
                "scope": ("feature", "workflow", "support", "allow", "should"),
            }.items() if any(term in lowered for term in terms)), "scope")
            prioritized_questions.append({"question": question, "priority": "critical", "category": category})

        classification = project_classifier.classify(
            positive_scope(trusted_evidence),
            llm_project_type=semantic.project_type,
        )
        classification_model = classification
        modules = unique([*semantic.modules, *(workflow.name for workflow in semantic.workflows)])
        complexity = project_classifier.assess_complexity(
            modules=modules,
            roles=semantic.user_roles,
            integrations=semantic.external_integrations,
            entities=semantic.data_entities,
            technical=semantic.technical_specification.model_dump(mode="json"),
            requirements=requirements,
            text="\n".join(part for part in (project_description, context or "") if part),
        )
        preference_buckets = {
            "programming_language": [], "frontend": [], "backend": [], "database": [],
            "ai_ml": [], "integrations": [], "deployment": [],
        }
        for technology in classification_model["technology_preferences"]:
            source = self._evidence_sentence(technology, trusted_evidence)
            bucket = self.TECHNOLOGY_BUCKETS.get(technology)
            if bucket and source:
                preference_buckets[bucket].append(TechnicalConstraint(
                    description=technology, source_text=source, origin="user_text",
                ))
        readiness = self.assess_readiness(
            requirements, semantic.objectives, semantic.objective_clarity,
            missing_information, semantic.critical_missing_information,
            questions, semantic.ambiguities, semantic.contradictions,
            problem_statement=semantic.problem_statement,
            proposed_solution=semantic.proposed_solution,
            intended_users=semantic.intended_users,
            expected_outcomes=semantic.expected_outcomes,
            validate_overview=True,
        )

        for item in semantic.inferred_requirements:
            if not item.suggestion_id:
                item.suggestion_id = self._suggestion_id("INF", item)
        for item in semantic.recommendations:
            if not item.suggestion_id:
                item.suggestion_id = self._suggestion_id("REC", item)

        workflows = [
            workflow.model_copy(update={"workflow_id": self._stable_code("WF", workflow.name)})
            for workflow in semantic.workflows
        ]
        user_roles = [
            role.model_copy(update={"role_id": self._stable_code("ROLE", role.name)})
            for role in semantic.user_roles
        ]
        data_entities = [
            entity.model_copy(update={"entity_id": self._stable_code("DATA", entity.name)})
            for entity in semantic.data_entities
        ]
        scope = ProjectScope(
            in_scope=[self._trace_structured_item(item, trusted_evidence) for item in semantic.scope.in_scope],
            out_of_scope=[self._trace_structured_item(item, trusted_evidence) for item in semantic.scope.out_of_scope],
        )
        risk_mitigations = [
            self._trace_structured_item(item, trusted_evidence)
            for item in semantic.risk_mitigations
        ]
        technology_justifications = [
            self._trace_structured_item(item, trusted_evidence, default_origin="recommendation")
            for item in semantic.technology_justifications
        ]
        dependencies_by_title: dict[str, list[str]] = {}
        for dependency in semantic.dependencies:
            dependencies_by_title.setdefault(dependency.requirement_title.casefold().strip(), []).append(
                dependency.depends_on_title
            )
        requirements = [
            item.model_copy(update={
                "dependencies": dependencies_by_title.get(item.title.casefold().strip(), []),
                "workflow_ids": [
                    workflow.workflow_id for workflow in workflows
                    if item.title in workflow.related_requirement_titles and workflow.workflow_id
                ],
            })
            for item in requirements
        ]

        specification = ProjectSpecification(
            project_overview=ProjectOverview(
                project_name=project_name,
                problem_statement=semantic.problem_statement,
                project_objective="; ".join(semantic.objectives) if semantic.objectives else None,
                business_objectives=semantic.objectives,
                proposed_solution=semantic.proposed_solution,
                intended_users=semantic.intended_users,
                expected_outcomes=semantic.expected_outcomes,
            ),
            classification=classification_model,
            business_domain=classification_model["primary_business_domain"],
            project_category=classification_model["primary_project_type"],
            complexity=complexity,
            scope=scope,
            requirements=requirements,
            inferred_requirements=semantic.inferred_requirements,
            recommendations=semantic.recommendations,
            user_roles=user_roles,
            workflows=workflows,
            modules=modules,
            core_features=unique([item.title for item in requirements if item.origin in {"user_text", "llm_explicit"}]),
            business_rules=semantic.business_rules,
            non_functional_requirements=[item for item in requirements if item.requirement_kind == "NFR"],
            technical_specification=semantic.technical_specification,
            technology_preferences=TechnologyPreferences(**preference_buckets),
            technology_justifications=technology_justifications,
            data_entities=data_entities,
            dependencies=semantic.dependencies,
            risks=semantic.potential_risks,
            risk_mitigations=risk_mitigations,
            assumptions=unique([
                *semantic.assumptions,
            ]),
            open_questions=questions,
            open_decisions=unique(semantic.open_decisions),
            sections_requiring_information=unique(semantic.sections_requiring_information),
            missing_information=missing_information,
            critical_missing_information=semantic.critical_missing_information,
            ambiguities=semantic.ambiguities,
            contradictions=semantic.contradictions,
            validation_status="ready_for_review" if readiness.status == "ready_for_review" else "draft",
        )

        return UnifiedAnalysis(
            ai_processing=semantic.ai_processing,
            project_id=project_id,
            project_type=classification_model["primary_project_type"],
            classification=classification_model,
            complexity=complexity,
            objectives=semantic.objectives,
            objective_clarity=semantic.objective_clarity,
            total_requirements=len(requirements),
            requirements=requirements,
            recommendations=semantic.recommendations,
            inferred_requirements=semantic.inferred_requirements,
            dependencies=semantic.dependencies,
            external_integrations=semantic.external_integrations,
            security_requirements=semantic.security_requirements,
            infrastructure_requirements=semantic.infrastructure_requirements,
            missing_information=missing_information,
            clarification_questions=questions,
            prioritized_questions=prioritized_questions,
            potential_risks=semantic.potential_risks,
            ambiguities=semantic.ambiguities,
            contradictions=semantic.contradictions,
            readiness=readiness,
            critical_missing_information=semantic.critical_missing_information,
            specification=specification,
        )

    @staticmethod
    def _coordinated_actions(sentence: str) -> list[str]:
        """Expand explicit CRUD lists using the same actor and object."""
        match = re.fullmatch(
            r"(.+?\b(?:can|must|shall)\s+)"
            r"((?:create|read|view|update|edit|delete|remove)(?:(?:,\s*(?:and\s+)?|\s+and\s+)"
            r"(?:create|read|view|update|edit|delete|remove))+)"
            r"\s+(.+)",
            sentence, re.IGNORECASE,
        )
        if not match:
            return []
        actor, verbs, subject = match.groups()
        return [f"{actor}{verb} {subject}" for verb in re.findall(
            r"\b(?:create|read|view|update|edit|delete|remove)\b", verbs, re.IGNORECASE
        )]

    def analyze(self, project_id: int, project_description: str):
        extracted_requirements = extract_requirements(project_description)
        structured_requirements = []
        for source in extracted_requirements:
            for requirement in self._coordinated_actions(source) or [source]:
                classification = classify_requirement(requirement)
                priority_result = calculate_priority(requirement)
                title = requirement[:255].capitalize()
                structured_requirements.append({
                    "title": title,
                    "description": requirement,
                    "category": "functional" if requirement != source else classification["category"],
                    "priority": priority_result["priority"],
                    "confidence": classification["confidence"],
                    "source_text": source,
                })

        clarification_result = analyze_missing_information(project_description)
        return {
            "project_id": project_id,
            "total_requirements": len(structured_requirements),
            "requirements": structured_requirements,
            "missing_information": clarification_result["missing_information"],
            "clarification_questions": clarification_result["clarification_questions"],
        }


requirement_analyzer = RequirementAnalyzer()


def analyze_project(project_id: int, project_description: str):
    return requirement_analyzer.analyze(project_id, project_description)
