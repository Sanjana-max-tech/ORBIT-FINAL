import json
import os
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from pydantic import ValidationError

from app.core.config import Settings
from app.intelligence.requirement_analyzer import RequirementAnalyzer
from app.intelligence.requirement_extractor import extract_requirements
from app.llm.ollama_client import (
    OllamaClient,
    OllamaInvalidResponse,
    OllamaModelNotFound,
    OllamaOutputTruncated,
    OllamaRequestTimeout,
    OllamaResourceError,
    OllamaUnavailable,
)
from app.schemas.llm import ProjectSemanticAnalysis
from app.services.llm_service import analyze_project_description, validate_llm_response, _normalize_transport_response


VALID_ANALYSIS = {
    "project_type": "web application",
    "objectives": ["Manage bookings"],
    "problem_statement": "Users need a way to manage bookings.",
    "proposed_solution": "A web application for booking management.",
    "intended_users": ["end users"],
    "expected_outcomes": ["Users can book appointments"],
    "requirements": [{
        "title": "User login", "description": "Users must sign in", "category": "functional",
        "evidence": "explicit", "evidence_assessment": "supported",
        "requirement_kind": "FR",
        "acceptance_criteria": [{"description": "User can log in with credentials", "basis": "Users must sign in"}],
        "source_text": "Users must sign in", "confidence": 0.9,
    }],
    "inferred_requirements": [],
    "recommendations": [{
        "title": "Add MFA", "description": "Consider multi-factor authentication", "category": "security",
        "evidence": "inferred_recommendation",
    }],
    "user_roles": [], "workflows": [], "business_rules": [],
    "technical_specification": {},
    "data_entities": [],
    "dependencies": [], "external_integrations": [], "security_requirements": [],
    "infrastructure_requirements": [], "missing_information": [],
    "clarification_questions": [], "potential_risks": [],
    "ambiguities": [], "contradictions": [], "critical_missing_information": [],
    "objective_clarity": "clear",
}


class OllamaClientTests(unittest.IsolatedAsyncioTestCase):
    def test_model_and_resource_settings_are_configurable_with_a_timeout_ceiling(self):
        config_values = {
            "DB_HOST": "localhost", "DB_USER": "orbit", "DB_PASSWORD": "test",
            "DB_NAME": "orbit_test", "OLLAMA_MODEL": "qwen2.5:3b",
            "OLLAMA_TIMEOUT": 180, "OLLAMA_ANALYSIS_NUM_CTX": 2048,
            "OLLAMA_ANALYSIS_NUM_PREDICT": 384, "OLLAMA_KEEP_ALIVE": "2m",
        }
        configured = Settings(**config_values)
        self.assertEqual(configured.OLLAMA_MODEL, "qwen2.5:3b")
        self.assertEqual(configured.OLLAMA_TIMEOUT, 180)
        self.assertEqual(configured.OLLAMA_ANALYSIS_NUM_CTX, 2048)
        self.assertEqual(configured.OLLAMA_ANALYSIS_NUM_PREDICT, 384)
        self.assertEqual(configured.OLLAMA_KEEP_ALIVE, "2m")
        with self.assertRaises(ValidationError):
            Settings(**{**config_values, "OLLAMA_TIMEOUT": 301})

    @unittest.skipUnless(os.getenv("ORBIT_LIVE_OLLAMA_SMOKE") == "1", "set ORBIT_LIVE_OLLAMA_SMOKE=1 for local inference smoke test")
    async def test_local_qwen_structured_analysis(self):
        result = await analyze_project_description(
            "Build a booking web application. Users must create accounts and book appointments. Integrate Stripe for payments."
        )
        self.assertTrue(result.project_type)
        self.assertTrue(result.requirements)

    async def test_model_listing_and_availability(self):
        async def handler(request):
            self.assertEqual(request.extensions["timeout"]["connect"], 5.0)
            self.assertEqual(request.extensions["timeout"]["read"], 5.0)
            return httpx.Response(200, json={"models": [{"name": "qwen2.5:7b"}, {"name": "llama3.2:latest"}]})
        client = OllamaClient(timeout=180, transport=httpx.MockTransport(handler))
        self.assertEqual(await client.list_models(), ["qwen2.5:7b", "llama3.2:latest"])
        self.assertTrue(await client.is_model_available())

    async def test_model_details_uses_ollama_reported_metadata_only(self):
        async def handler(request):
            self.assertEqual(request.url.path, "/api/show")
            self.assertEqual(json.loads(request.content), {"name": "local-coder"})
            return httpx.Response(200, json={
                "details": {"family": "test-family", "parameter_size": "unknown"},
                "capabilities": ["completion", "tools"],
            })
        client = OllamaClient(transport=httpx.MockTransport(handler))
        details = await client.model_details("local-coder")
        self.assertEqual(details["capabilities"], ["completion", "tools"])
        self.assertIsNone(details["context_window"])
        self.assertIn("not inferred", details["limitations"])

    async def test_chat_and_structured_analysis(self):
        response_text = json.dumps(VALID_ANALYSIS)
        async def handler(request):
            body = json.loads(request.content)
            self.assertEqual(request.url.path, "/api/chat")
            self.assertFalse(body["stream"])
            self.assertEqual(body["keep_alive"], "5m")
            self.assertIn("properties", body["format"])
            self.assertEqual(body["options"]["num_predict"], 384)
            self.assertEqual(body["options"]["num_ctx"], 2048)
            return httpx.Response(200, json={"message": {"role": "assistant", "content": response_text}})
        client = OllamaClient(transport=httpx.MockTransport(handler))
        result = await analyze_project_description("Users must sign in", client=client)
        self.assertIsInstance(result, ProjectSemanticAnalysis)
        self.assertEqual(result.requirements[0].evidence, "explicit")
        self.assertEqual(result.recommendations[0].evidence, "recommendation")

    async def test_invalid_structured_output_gets_one_json_correction_retry(self):
        calls = 0

        async def handler(request):
            nonlocal calls
            body = json.loads(request.content)
            calls += 1
            if calls == 1:
                self.assertIsInstance(body["format"], dict)
                return httpx.Response(200, json={"message": {"role": "assistant", "content": "{"}})
            self.assertEqual(calls, 2)
            self.assertEqual(body["format"], "json")
            return httpx.Response(200, json={
                "message": {"role": "assistant", "content": json.dumps(VALID_ANALYSIS)},
            })

        result = await analyze_project_description(
            "Users must sign in", client=OllamaClient(transport=httpx.MockTransport(handler)),
        )
        self.assertEqual(calls, 2)
        self.assertEqual(result.requirements[0].evidence, "explicit")

    def test_compact_response_normalizes_common_local_model_shape_errors(self):
        compact = {
            "project_type": "web application",
            "requirements": None,
            "inferred_requirements": {"title": "Suggested item", "description": "A suggestion"},
            "recommendations": [{"title": "AI", "description": "Consider AI features"}],
            "objectives": ["Manage bookings", {"unexpected": "object"}],
            "clarification_questions": [{"question": "Which provider?"}],
            "user_roles": [], "modules": [],
        }
        result = _normalize_transport_response(compact, "Users manage bookings.")
        self.assertEqual(result.requirements, [])
        self.assertEqual(len(result.inferred_requirements), 1)
        self.assertEqual(result.objectives, ["Manage bookings"])
        self.assertEqual(result.clarification_questions, [])
        self.assertEqual(result.recommendations, [])
        self.assertEqual(result.inferred_requirements[0].suggestion_id, "INF-001")

    def test_model_recommendations_receive_public_review_ids(self):
        result = _normalize_transport_response({
            "recommendations": [
                {"title": "Add reminders", "description": "Send booking reminders"},
                {"title": "Add reports", "description": "Show usage reports"},
            ],
        }, "Users book sessions.")
        self.assertEqual([item.suggestion_id for item in result.recommendations], ["REC-001", "REC-002"])

    async def test_generate(self):
        async def handler(request):
            self.assertEqual(request.url.path, "/api/generate")
            self.assertEqual(request.extensions["timeout"]["connect"], 5.0)
            self.assertEqual(request.extensions["timeout"]["read"], 180)
            return httpx.Response(200, json={"response": "generated text"})
        client = OllamaClient(timeout=180, transport=httpx.MockTransport(handler))
        self.assertEqual(await client.generate("hello", system="system"), "generated text")

    async def test_missing_model(self):
        async def handler(request):
            return httpx.Response(404, json={"error": "model not found"})
        with self.assertRaises(OllamaModelNotFound):
            await OllamaClient(transport=httpx.MockTransport(handler)).chat([])

    async def test_structured_chat_rejects_length_stop_even_with_parseable_json(self):
        async def handler(request):
            return httpx.Response(200, json={"done_reason": "length", "message": {"content": "{}"}})

        client = OllamaClient(transport=httpx.MockTransport(handler))
        with self.assertRaises(OllamaOutputTruncated):
            await client.chat([], response_format={"type": "object"})

    async def test_timeout_and_connection_failure(self):
        async def timeout_handler(request):
            raise httpx.ReadTimeout("private timeout details", request=request)
        with self.assertRaises(OllamaRequestTimeout):
            await OllamaClient(transport=httpx.MockTransport(timeout_handler)).list_models()

        async def connection_handler(request):
            raise httpx.ConnectError("private connection details", request=request)
        with self.assertRaisesRegex(OllamaUnavailable, "service is running and reachable"):
            await OllamaClient(transport=httpx.MockTransport(connection_handler)).list_models()

    async def test_model_resource_failure_is_actionable_and_does_not_expose_runtime_body(self):
        raw_error = "model requires more system memory (2.8 GiB) than is available (1.6 GiB)"

        async def handler(request):
            return httpx.Response(500, json={"error": raw_error})

        with self.assertRaises(OllamaResourceError) as raised:
            await OllamaClient(transport=httpx.MockTransport(handler)).chat([])
        self.assertIn("Free system or GPU memory", str(raised.exception))
        self.assertNotIn(raw_error, str(raised.exception))

    async def test_analysis_resource_failure_is_not_retried(self):
        calls = 0

        async def handler(request):
            nonlocal calls
            calls += 1
            return httpx.Response(500, json={
                "error": "model request too large for system; not enough available memory",
            })

        client = OllamaClient(transport=httpx.MockTransport(handler))
        with patch("app.services.observability.save_execution"):
            with self.assertRaises(OllamaResourceError):
                await analyze_project_description("A project brief that needs analysis", client=client)
        self.assertEqual(calls, 1)

    async def test_analysis_timeout_is_not_retried(self):
        calls = 0

        async def handler(request):
            nonlocal calls
            calls += 1
            raise httpx.ReadTimeout("private timeout details", request=request)

        client = OllamaClient(transport=httpx.MockTransport(handler))
        with patch("app.services.observability.save_execution"):
            with self.assertRaises(OllamaRequestTimeout):
                await analyze_project_description("A project brief that needs analysis", client=client)
        self.assertEqual(calls, 1)

    async def test_invalid_http_and_model_responses(self):
        async def malformed_handler(request):
            return httpx.Response(200, content=b"not-json")
        with self.assertRaises(OllamaInvalidResponse):
            await OllamaClient(transport=httpx.MockTransport(malformed_handler)).list_models()

        async def missing_content_handler(request):
            return httpx.Response(200, json={"message": {"role": "assistant"}})
        with self.assertRaises(OllamaInvalidResponse):
            await OllamaClient(transport=httpx.MockTransport(missing_content_handler)).chat([])


class LLMValidationAndPipelineTests(unittest.IsolatedAsyncioTestCase):
    def test_requirement_extractor_requires_clear_intent_and_handles_lines(self):
        self.assertEqual(extract_requirements("A thoughtful booking platform for local clinics."), [])
        self.assertEqual(
            extract_requirements("- Users must book appointments\n- I want to export reports"),
            ["Users must book appointments", "I want to export reports"],
        )
        self.assertEqual(extract_requirements("The app is needless."), [])

    def test_prompt_adapts_to_audience_and_carries_context(self):
        from app.llm.prompts import project_analysis_prompt
        beginner = project_analysis_prompt("Build a booking tool", "Timezone answer: UTC", "beginner")
        professional = project_analysis_prompt("Build a booking tool", audience="professional")
        self.assertIn("beginner-friendly", beginner)
        self.assertIn("Timezone answer: UTC", beginner)
        self.assertIn("professional software", professional)
        self.assertIn("acceptance criteria", professional)
        self.assertIn("do not invent features", professional)

    def test_invalid_json_and_pydantic_validation(self):
        with self.assertRaises(ValueError):
            validate_llm_response("{not-json")
        with self.assertRaises(ValueError):
            validate_llm_response({"requirements": [{
                "title": "Valid title", "description": "A requirement", "category": "made_up",
                "evidence": "explicit", "evidence_assessment": "supported",
                "requirement_kind": "FR", "acceptance_criteria": [],
            }]})

    def test_short_model_generated_recommendations_are_discarded(self):
        result = validate_llm_response({
            "project_type": "web application",
            "requirements": [{
                "title": "AI", "description": "Consider AI features",
                "category": "technical", "evidence": "recommendation",
            }],
            "inferred_requirements": [],
            "recommendations": [],
        })
        self.assertEqual(result.recommendations, [])

    def test_issue_and_readiness_schema_validation(self):
        from app.schemas.llm import ProjectReadiness, SpecificationIssue
        self.assertEqual(ProjectReadiness(score=70, status="needs_clarification").score, 70)
        with self.assertRaises(ValidationError):
            ProjectReadiness(score=101, status="ready_for_review")
        with self.assertRaises(ValidationError):
            SpecificationIssue(description="Conflicting dates", severity="impossible")

    def test_historical_provenance_is_recovered_only_from_matching_analysis(self):
        from app.intelligence.requirement_provenance import recover_legacy_origin
        prior = [{
            "requirements": [{
                "title": "Login", "description": "Users must sign in.", "origin": "llm_explicit",
            }]
        }]
        self.assertEqual(recover_legacy_origin("Login", "Users must sign in.", prior), "llm_explicit")
        self.assertEqual(recover_legacy_origin("Different", "Users must sign in.", prior), "unknown")
        conflict = prior + [{
            "requirements": [{
                "title": "Login", "description": "Users must sign in.", "origin": "user_text",
            }]
        }]
        self.assertEqual(recover_legacy_origin("Login", "Users must sign in.", conflict), "unknown")
        self.assertEqual(recover_legacy_origin("Legacy", "No matching history", []), "unknown")

    def test_inferred_items_are_not_confirmed_requirements(self):
        result = validate_llm_response({
            "project_type": None,
            "objectives": [],
            "problem_statement": None, "proposed_solution": None,
            "intended_users": [], "expected_outcomes": [],
            "user_roles": [], "workflows": [], "business_rules": [],
            "technical_specification": {}, "data_entities": [],
            "requirements": [{
                "title": "Suggested MFA", "description": "Consider MFA", "category": "security",
                "evidence": "inferred_recommendation",
            }],
            "inferred_requirements": [],
            "recommendations": [], "dependencies": [], "external_integrations": [],
            "security_requirements": [], "infrastructure_requirements": [], "missing_information": [],
            "clarification_questions": [], "potential_risks": [],
            "ambiguities": [], "contradictions": [], "critical_missing_information": [],
            "objective_clarity": "unclear",
        })
        self.assertEqual(result.requirements, [])
        self.assertEqual(len(result.recommendations), 1)
        self.assertEqual(result.recommendations[0].evidence, "recommendation")

    def test_inferred_requirement_is_separate_from_recommendation(self):
        result = validate_llm_response({
            **VALID_ANALYSIS,
            "requirements": [{
                "title": "Export report", "description": "Maybe reports need CSV export",
                "category": "functional", "evidence": "inferred",
            }],
            "recommendations": [{
                "title": "Add charts", "description": "Consider charts for analytics",
                "category": "functional", "evidence": "recommendation",
            }],
        })
        self.assertEqual(result.requirements, [])
        self.assertEqual(result.inferred_requirements[0].evidence, "inferred")
        self.assertEqual(result.recommendations[0].evidence, "recommendation")

    async def test_rule_based_pipeline_is_retained_and_merged(self):
        semantic = ProjectSemanticAnalysis.model_validate(VALID_ANALYSIS)
        analyzer = RequirementAnalyzer()
        with patch("app.intelligence.requirement_analyzer.analyze_project_description", new=AsyncMock(return_value=semantic)):
            result = await analyzer.analyze_with_llm(17, "Users must sign in. The app must export reports.")
        self.assertEqual(result.project_id, 17)
        self.assertGreaterEqual(result.total_requirements, 2)
        self.assertTrue(any(item.origin == "user_text" for item in result.requirements))
        self.assertTrue(any(item.origin == "llm_explicit" for item in result.requirements))
        self.assertEqual(len(result.recommendations), 1)

    async def test_builds_structured_spec_and_filters_untraceable_criteria(self):
        from app.schemas.llm import AcceptanceCriterion, DataEntity, UserRole, UserWorkflow

        semantic = ProjectSemanticAnalysis.model_validate(VALID_ANALYSIS)
        explicit = semantic.requirements[0].model_copy(update={
            "acceptance_criteria": [
                *semantic.requirements[0].acceptance_criteria,
                AcceptanceCriterion(description="Every login sends an email", basis="Every login sends an email"),
            ]
        })
        semantic = semantic.model_copy(update={
            "requirements": [explicit],
            "user_roles": [UserRole(name="Customer", description="Books appointments")],
            "workflows": [UserWorkflow(name="Book appointment", actor="Customer", steps=["Choose a time"])],
            "data_entities": [DataEntity(name="Appointment", attributes=["time"])],
        })
        with patch("app.intelligence.requirement_analyzer.analyze_project_description", new=AsyncMock(return_value=semantic)):
            result = await RequirementAnalyzer().analyze_with_llm(
                17, "Users must sign in.", project_name="Booking project"
            )

        self.assertEqual(result.specification.project_overview.project_name, "Booking project")
        self.assertEqual(result.specification.project_overview.problem_statement, semantic.problem_statement)
        self.assertTrue(result.specification.user_roles[0].role_id.startswith("ROLE-"))
        self.assertTrue(result.specification.workflows[0].workflow_id.startswith("WF-"))
        self.assertTrue(result.specification.data_entities[0].entity_id.startswith("DATA-"))
        model_requirement = next(item for item in result.requirements if item.origin == "llm_explicit")
        self.assertEqual(len(model_requirement.acceptance_criteria), 1)
        self.assertEqual(model_requirement.acceptance_criteria[0].basis, "Users must sign in")

    async def test_specification_sections_keep_scope_technology_and_risk_provenance(self):
        semantic = ProjectSemanticAnalysis.model_validate({
            **VALID_ANALYSIS,
            "modules": ["Appointment booking"],
            "scope": {
                "in_scope": [{
                    "description": "Book appointments", "origin": "llm_explicit",
                    "source_text": "Users must book appointments.",
                }],
                "out_of_scope": [{
                    "description": "Billing", "origin": "llm_explicit",
                    "source_text": "Billing is out of scope.",
                }],
            },
            "technical_specification": {
                "programming_language": [{
                    "description": "Python", "origin": "llm_explicit",
                    "source_text": "Use Python.",
                }],
            },
            "technology_justifications": [{
                "category": "backend", "technology": "FastAPI",
                "rationale": "It suits the proposed API service.",
                "origin": "recommendation",
            }],
            "risk_mitigations": [{
                "risk": "Appointments may be double-booked.",
                "mitigation": "Check availability before confirming a booking.",
                "origin": "inferred",
            }],
            "open_decisions": ["Should billing be added later?"],
            "sections_requiring_information": ["Security and privacy"],
        })
        brief = "Users must book appointments. Billing is out of scope. Use Python."
        with patch("app.intelligence.requirement_analyzer.analyze_project_description", new=AsyncMock(return_value=semantic)):
            result = await RequirementAnalyzer().analyze_with_llm(
                17, brief, evidence_text=brief, project_name="Appointment service",
            )
        spec = result.specification
        self.assertEqual(spec.modules, ["Appointment booking"])
        self.assertEqual(spec.scope.in_scope[0].origin, "llm_explicit")
        self.assertEqual(spec.scope.out_of_scope[0].origin, "llm_explicit")
        self.assertEqual(spec.technology_preferences.programming_language[0].description, "Python")
        self.assertEqual(spec.technology_justifications[0].origin, "recommendation")
        self.assertEqual(spec.risk_mitigations[0].origin, "inferred")
        self.assertEqual(spec.open_decisions, ["Should billing be added later?"])
        self.assertEqual(spec.sections_requiring_information, ["Security and privacy"])

    async def test_suggestion_ids_remain_stable_between_runs(self):
        semantic = ProjectSemanticAnalysis.model_validate({
            **VALID_ANALYSIS,
            "inferred_requirements": [{
                "title": "Calendar sync", "description": "The calendar may sync with staff calendars.",
                "category": "functional", "evidence": "inferred",
            }],
        })
        with patch("app.intelligence.requirement_analyzer.analyze_project_description", new=AsyncMock(return_value=semantic)):
            first = await RequirementAnalyzer().analyze_with_llm(17, "Users must sign in.")
        with patch("app.intelligence.requirement_analyzer.analyze_project_description", new=AsyncMock(return_value=semantic)):
            second = await RequirementAnalyzer().analyze_with_llm(17, "Users must sign in.")
        self.assertEqual(first.inferred_requirements[0].suggestion_id, second.inferred_requirements[0].suggestion_id)
        self.assertTrue(first.inferred_requirements[0].suggestion_id.startswith("INF-"))

    async def test_untraceable_model_requirement_is_not_confirmed(self):
        semantic = ProjectSemanticAnalysis.model_validate(VALID_ANALYSIS)
        semantic = semantic.model_copy(update={
            "requirements": [semantic.requirements[0].model_copy(update={"source_text": "The user approved biometric access"})]
        })
        with patch("app.intelligence.requirement_analyzer.analyze_project_description", new=AsyncMock(return_value=semantic)):
            result = await RequirementAnalyzer().analyze_with_llm(
                17, "Users must sign in.",
                context="Prior assistant recommendation: The user approved biometric access.",
                evidence_text="Users must sign in.",
            )
        self.assertFalse(any(item.origin == "llm_explicit" for item in result.requirements))
        self.assertTrue(any(item.title == "User login" for item in result.inferred_requirements))

    async def test_existing_but_unrelated_quote_is_not_enough_without_model_support(self):
        semantic = ProjectSemanticAnalysis.model_validate(VALID_ANALYSIS)
        candidate = semantic.requirements[0].model_copy(update={
            "description": "Customers must pay online.",
            "source_text": "Customers can browse products.",
            "evidence_assessment": "uncertain",
        })
        semantic = semantic.model_copy(update={"requirements": [candidate]})
        with patch("app.intelligence.requirement_analyzer.analyze_project_description", new=AsyncMock(return_value=semantic)):
            result = await RequirementAnalyzer().analyze_with_llm(
                17, "Customers can browse products. Online payments are not required."
            )
        self.assertFalse(any(item.description == candidate.description for item in result.requirements))
        self.assertTrue(any(item.description == candidate.description for item in result.inferred_requirements))

    async def test_negation_mismatch_is_flagged_even_if_model_says_supported(self):
        semantic = ProjectSemanticAnalysis.model_validate(VALID_ANALYSIS)
        candidate = semantic.requirements[0].model_copy(update={
            "title": "Online payment", "description": "Customers must pay online.",
            "source_text": "Online payments are not required.",
            "evidence_assessment": "supported",
        })
        semantic = semantic.model_copy(update={"requirements": [candidate]})
        with patch("app.intelligence.requirement_analyzer.analyze_project_description", new=AsyncMock(return_value=semantic)):
            result = await RequirementAnalyzer().analyze_with_llm(
                17, "Online payments are not required."
            )
        self.assertFalse(any(item.title == "Online payment" for item in result.requirements))
        self.assertTrue(any(item.severity == "high" for item in result.contradictions))

    async def test_model_assessed_contradiction_is_not_confirmed(self):
        semantic = ProjectSemanticAnalysis.model_validate(VALID_ANALYSIS)
        candidate = semantic.requirements[0].model_copy(update={
            "evidence_assessment": "contradicted",
        })
        semantic = semantic.model_copy(update={"requirements": [candidate]})
        with patch("app.intelligence.requirement_analyzer.analyze_project_description", new=AsyncMock(return_value=semantic)):
            result = await RequirementAnalyzer().analyze_with_llm(17, "Users must sign in.")
        self.assertFalse(any(item.origin == "llm_explicit" for item in result.requirements))
        self.assertTrue(any("User login" in issue.description for issue in result.contradictions))

    async def test_tentative_source_does_not_become_confirmed(self):
        semantic = ProjectSemanticAnalysis.model_validate(VALID_ANALYSIS)
        candidate = semantic.requirements[0].model_copy(update={
            "title": "Automated tax", "description": "The system must calculate tax automatically.",
            "source_text": "We might add automatic tax calculation.",
            "evidence_assessment": "supported",
        })
        semantic = semantic.model_copy(update={"requirements": [candidate]})
        with patch("app.intelligence.requirement_analyzer.analyze_project_description", new=AsyncMock(return_value=semantic)):
            result = await RequirementAnalyzer().analyze_with_llm(
                17, "We might add automatic tax calculation."
            )
        self.assertFalse(any(item.title == "Automated tax" for item in result.requirements))
        self.assertTrue(any(item.title == "Automated tax" for item in result.inferred_requirements))

    def test_readiness_blocks_incomplete_and_conflicting_specs(self):
        assess = RequirementAnalyzer.assess_readiness
        self.assertEqual(RequirementAnalyzer().analyze(17, "")["requirements"], [])
        empty_project = assess([], [], "unclear", [], [], [], [], [])
        self.assertEqual(empty_project.status, "needs_clarification")

        objective_only = assess([], ["Help local stores"], "clear", [], [], [], [], [])
        self.assertEqual(objective_only.status, "needs_clarification")

        requirements_only = assess([object()], [], "unclear", [], [], [], [], [])
        self.assertEqual(requirements_only.status, "needs_clarification")

        missing_critical = assess([object()], ["Book appointments"], "clear", [], ["Payment policy"], [], [], [])
        self.assertEqual(missing_critical.status, "needs_clarification")
        self.assertTrue(any("Payment policy" in item for item in missing_critical.rationale))

        contradiction = assess([object()], ["Book appointments"], "clear", [], [], [], [], [object()])
        self.assertEqual(contradiction.status, "needs_clarification")

    def test_readiness_considers_deterministic_missing_and_complete_spec(self):
        assess = RequirementAnalyzer.assess_readiness
        missing_area = assess([object()], ["Book appointments"], "clear", ["backup"], [], [], [], [])
        self.assertLess(missing_area.score, 100)
        self.assertTrue(any("information area" in item for item in missing_area.rationale))

        complete = assess([object()], ["Book appointments"], "clear", [], [], [], [], [])
        self.assertEqual(complete.status, "ready_for_review")
        self.assertTrue(0 <= complete.score <= 100)

    def test_readiness_uses_project_specific_blockers_instead_of_score_threshold(self):
        from app.schemas.llm import SpecificationIssue
        # Several low-severity ambiguities lower the explanatory score below
        # the former threshold but do not block review when essentials are clear.
        ambiguities = [SpecificationIssue(
            description=f"A minor wording choice {index} is open.", severity="low"
        ) for index in range(7)]
        readiness = RequirementAnalyzer.assess_readiness(
            [object()], ["Help local shops manage stock"], "clear",
            [f"A nonessential detail {index}" for index in range(8)], [], [],
            ambiguities, [],
        )
        self.assertLess(readiness.score, 75)
        self.assertEqual(readiness.status, "ready_for_review")

    def test_classifier_handles_different_project_categories_without_stack_invention(self):
        from app.intelligence.project_classifier import project_classifier
        healthcare = project_classifier.classify("Build a mobile application for hospital patients")
        ai_retail = project_classifier.classify("Build an AI e-commerce application for online shopping")
        self.assertIn("mobile application", healthcare["project_types"])
        self.assertIn("Healthcare", healthcare["business_domains"])
        self.assertIn("AI application", ai_retail["project_types"])
        self.assertIn("E-commerce", ai_retail["business_domains"])
        self.assertEqual(healthcare["technology_preferences"], [])

    def test_readiness_blocks_major_functional_requirement_without_criteria(self):
        from app.schemas.llm import AnalyzedRequirement

        requirement = AnalyzedRequirement(
            title="Register", description="Farmers register", category="functional",
            priority="high", requirement_kind="FR", origin="user_text",
        )
        readiness = RequirementAnalyzer.assess_readiness(
            [requirement], ["Help farmers sell crops"], "clear", [], [], [], [], []
        )
        self.assertEqual(readiness.status, "needs_clarification")
        self.assertTrue(any("acceptance criteria" in item for item in readiness.rationale))

    def test_readiness_requires_core_project_overview_fields(self):
        readiness = RequirementAnalyzer.assess_readiness(
            [object()], ["Help local farmers"], "clear", [], [], [], [], [],
            validate_overview=True,
        )
        self.assertEqual(readiness.status, "needs_clarification")
        self.assertTrue(any("intended users" in item for item in readiness.rationale))


if __name__ == "__main__":
    unittest.main(verbosity=2)
