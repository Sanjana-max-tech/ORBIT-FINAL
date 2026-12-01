"""Opt-in local architecture advisory pipeline and deterministic saved-design views.

Existing generation and approval remain authoritative. No cloud permission is
inferred from a global provider setting for the new advisory calls.
"""
import asyncio
import json
import logging
import os
from types import SimpleNamespace

from app.services.architecture_context_budget import (
    ModelCapacity, BudgetConfiguration, normalize_provider_policy,
    evaluate_context_budget, require_accepted_budget, summarize_context_budget,
)
from app.intelligence.architecture_assurance import assess_architecture
from app.intelligence.canonical_architecture_builder import (
    build_canonical_architecture, summarize_canonical_architecture,
)
from app.intelligence.architecture_visualization import generate_architecture_visualization
from app.intelligence.architecture_layout import generate_architecture_layout, build_positioned_frontend_graph
from app.intelligence.architecture_visualization_validator import (
    validate_architecture_visualization, summarize_visualization_validation,
)

logger = logging.getLogger(__name__)


def enabled(name):
    return os.getenv(name, '0') == '1'


class LocalAdvisoryProvider:
    """Bound each new AI call and never send advisory content to Gemini."""
    def __init__(self, provider):
        if provider.policy.mode != 'local' or provider.policy.cloud_enabled or provider.policy.allow_cloud_fallback:
            raise ValueError('V2 advisory execution requires strict LOCAL policy')
        self.policy = provider.policy
        self.provider = provider.provider
        self.model = provider.model
        self.local = provider.local
        self.capacity = int(os.environ['ORBIT_ARCH_V2_CONTEXT_TOKENS'])
        self.output = int(os.getenv('ORBIT_ARCH_V2_OUTPUT_TOKENS', '2048'))
        self.timeout = min(180, max(1, int(os.getenv('ORBIT_ARCH_V2_TIMEOUT_SECONDS', '90'))))
        if not 1024 <= self.capacity <= 131072 or not 128 <= self.output < self.capacity:
            raise ValueError('Invalid V2 model capacity configuration')
        self.budgets = []

    def budget(self, *, prompt, system, response_schema, operation, project_id, tokens):
        return evaluate_context_budget(
            project_id=project_id, operation=operation,
            capacity=ModelCapacity(provider='ollama', model=self.model,
                context_window_tokens=self.capacity, maximum_output_tokens=self.output,
                capacity_source='operator configuration; not independently verified', capacity_verified=False),
            configuration=BudgetConfiguration(requested_output_tokens=tokens,
                require_verified_capacity=False, allow_estimated_tokens=True),
            policy=normalize_provider_policy(self), system_prompt=system,
            user_prompt=prompt, response_schema=response_schema,
        )

    async def generate_structured(self, *, prompt, schema, operation, project_id, system='', max_tokens=None,
                                  response_schema=None, **kwargs):
        response_schema = response_schema or schema.model_json_schema()
        tokens = min(max_tokens or self.output, self.output)
        budget = self.budget(prompt=prompt, system=system, response_schema=response_schema,
                             operation=operation, project_id=project_id, tokens=tokens)
        self.budgets.append(summarize_context_budget(budget))
        require_accepted_budget(budget)
        raw, metrics = await asyncio.wait_for(self.local.chat_with_metrics(
            [{'role': 'system', 'content': system}, {'role': 'user', 'content': prompt}],
            response_format=response_schema,
            options={'temperature': 0, 'num_ctx': self.capacity, 'num_predict': tokens},
        ), timeout=self.timeout)
        return SimpleNamespace(value=schema.model_validate_json(raw), provider='ollama',
                               model=self.model, metrics=metrics, raw_text=raw, metadata={"processing_status": "completed", "human_review_required": True}, suggestions=[])


async def prepare_advisory(provider, project_id, intelligence):
    """Advisory only; bounded failures never fabricate recommendations."""
    report = {'mode': 'advisory_only', 'status': 'disabled', 'stages': {}, 'human_review_required': True}
    if not enabled('ORBIT_ARCH_V2_ADVISORY'):
        return None, report, {}
    try:
        local = LocalAdvisoryProvider(provider)
    except (ValueError, KeyError, AttributeError) as exc:
        report.update(status='unavailable', reason=type(exc).__name__)
        return None, report, {}
    from app.services.architecture_quality_refinement import refine_quality_scenarios, build_refined_quality_context
    from app.services.architecture_strategy_evaluation import evaluate_architecture_strategy, build_evaluated_strategy_context
    context = {}
    report['status'] = 'attempted'
    try:
        quality = await asyncio.wait_for(refine_quality_scenarios(local, project_id, intelligence,
            max_output_tokens=local.output, max_payload_bytes=100000, max_scenarios=3), timeout=180)
        context['quality'] = build_refined_quality_context(quality)
        report['stages']['quality'] = {'status': 'completed', 'fingerprint': quality.refinement_fingerprint}
    except Exception as exc:
        report['stages']['quality'] = {'status': 'unavailable', 'reason': type(exc).__name__}
    try:
        strategy = await asyncio.wait_for(evaluate_architecture_strategy(local, project_id, intelligence,
            max_output_tokens=local.output, max_payload_bytes=100000), timeout=180)
        context['strategy'] = build_evaluated_strategy_context(strategy)['recommendation']
        report['stages']['strategy'] = {'status': 'completed', 'fingerprint': strategy.evaluation_fingerprint}
    except Exception as exc:
        report['stages']['strategy'] = {'status': 'unavailable', 'reason': type(exc).__name__}
    report['budgets'] = local.budgets
    return local, report, context


async def review_candidate(local, project, source, intelligence, document, requirement_ids):
    """Generate a critic and optional repair proposal; never auto-apply it."""
    from app.intelligence.architecture_critic import (prepare_critic_request, ArchitectureCriticOutput,
        build_critic_report, summarize_architecture_critic)
    from app.intelligence.architecture_repair import (prepare_repair_request, ArchitectureRepairProposal,
        execute_architecture_repair, summarize_architecture_repair)
    report = {'status': 'attempted', 'human_review_required': True}
    try:
        assurance = assess_architecture(document, project_id=project.id, specification_id=source.id,
            specification_version=source.analysis_version, approved_requirement_ids=requirement_ids)
        request = prepare_critic_request(document, intelligence, assurance, project_id=project.id)
        result = await local.generate_structured(prompt=request['user_prompt'], system=request['system_prompt'],
            schema=ArchitectureCriticOutput, response_schema=request['response_schema'],
            operation=request['operation'], project_id=project.id)
        critic = build_critic_report(result.value, document, intelligence, assurance,
            project_id=project.id, provider=result.provider, model=result.model)
        report['critic'] = summarize_architecture_critic(critic)
        report['status'] = 'completed'
        if enabled('ORBIT_ARCH_V2_REPAIR') and critic.evaluation.findings:
            request = prepare_repair_request(document, assurance, approved_requirement_ids=requirement_ids, critic=critic)
            result = await local.generate_structured(prompt=request['user_prompt'], system=request['system_prompt'],
                schema=ArchitectureRepairProposal, response_schema=request['response_schema'],
                operation=request['operation'], project_id=project.id)
            repair = execute_architecture_repair(document, assurance, result.value,
                approved_requirement_ids=requirement_ids, critic=critic)
            report['repair'] = summarize_architecture_repair(repair)
            report['repair_applied'] = False
    except Exception as exc:
        report.update(status='incomplete', reason=type(exc).__name__)
        logger.warning('Architecture advisory review incomplete: %s', type(exc).__name__)
    return report


def build_saved_visualizations(document, *, project_id, project_name, specification_id,
                               specification_version, requirement_ids, architecture_id=None,
                               architecture_version=None, view_id=None):
    model = build_canonical_architecture(document, project_id=project_id, project_name=project_name,
        specification_id=specification_id, specification_version=specification_version,
        approved_requirement_ids=set(requirement_ids), architecture_id=architecture_id,
        architecture_version=architecture_version)
    output = {'model': summarize_canonical_architecture(model), 'views': [], 'human_review_required': True}
    for view in model.views:
        if view_id is not None and view.view_id != view_id:
            continue
        try:
            artifact = generate_architecture_visualization(model, view.view_id)
            layout = generate_architecture_layout(artifact.graph)
            validation = validate_architecture_visualization(model, artifact, layout)
            output['views'].append({'view_id': view.view_id, 'title': view.name,
                'validation': summarize_visualization_validation(validation),
                'graph': build_positioned_frontend_graph(artifact, layout) if validation.eligible_for_frontend_preview else None})
        except Exception as exc:
            logger.warning('Architecture view %s failed: %s', view.view_id, type(exc).__name__)
            output['views'].append({'view_id': view.view_id, 'title': view.name,
                'validation': {'status': 'blocked', 'reason': type(exc).__name__}, 'graph': None})
    return output


def check_core_advisory_budget(local, project_id, system, candidate, schema, tokens):
    prompt = json.dumps(candidate, ensure_ascii=False, separators=(',', ':'))
    budget = local.budget(prompt=prompt, system=system, response_schema=schema.model_json_schema(),
                          operation='architecture_generation', project_id=project_id,
                          tokens=min(tokens, local.output))
    return budget.status.value == 'accepted'
