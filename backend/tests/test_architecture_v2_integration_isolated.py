"""Offline tests; no DB, network, provider or browser is required."""
import asyncio
from types import SimpleNamespace
import pytest
from pydantic import BaseModel
from app.schemas.architecture import APIArchitecture, ArchitectureDocument, ArchitectureComponent, SystemArchitecture
from app.services.architecture_v2_integration import build_saved_visualizations, LocalAdvisoryProvider, prepare_advisory


def test_saved_projection():
    doc = ArchitectureDocument(system=SystemArchitecture(components=[ArchitectureComponent(
        component_id='CMP-1', name='Auth', description='Authentication', related_requirement_ids=['FR-001'])]))
    args = dict(project_id=1, project_name='Demo', specification_id=1, specification_version=1, requirement_ids={'FR-001'})
    result = build_saved_visualizations(doc, **args)
    assert len(result['views']) >= 2
    assert all(view['graph'] for view in result['views'])
    assert result['model']['canonical_fingerprint'] == build_saved_visualizations(doc, **args)['model']['canonical_fingerprint']
    assert result['human_review_required']


def test_saved_projection_with_legacy_api_without_owner():
    doc = ArchitectureDocument(apis=[APIArchitecture(method='GET', endpoint='/items', purpose='List items')])
    args = dict(project_id=1, project_name='Demo', specification_id=1, specification_version=1,
                requirement_ids={'FR-001'})
    result = build_saved_visualizations(doc, **args)
    integration = next(view for view in result['views'] if view['view_id'] == 'view:integration')
    assert integration['graph'] is not None
    assert any(node['data']['label'] == 'GET /items' for node in integration['graph']['nodes'])
    assert not any(edge['label'] == 'Exposes API operation' for edge in integration['graph']['edges'])
    assert result['model']['canonical_fingerprint'] == build_saved_visualizations(doc, **args)['model']['canonical_fingerprint']


def test_cloud_denied():
    with pytest.raises(ValueError):
        LocalAdvisoryProvider(SimpleNamespace(policy=SimpleNamespace(mode='hybrid', cloud_enabled=True, allow_cloud_fallback=True)))


def test_disabled(monkeypatch):
    monkeypatch.delenv('ORBIT_ARCH_V2_ADVISORY', raising=False)
    local, report, context = asyncio.run(prepare_advisory(None, 1, None))
    assert local is None and report['status'] == 'disabled' and not context


def test_oversized_no_provider_call(monkeypatch):
    monkeypatch.setenv('ORBIT_ARCH_V2_CONTEXT_TOKENS', '4096')
    monkeypatch.setenv('ORBIT_ARCH_V2_OUTPUT_TOKENS', '512')
    class Local:
        async def chat_with_metrics(self, *args, **kwargs):
            pytest.fail('Oversized request reached provider')
    class Output(BaseModel):
        answer: str
    provider = SimpleNamespace(policy=SimpleNamespace(mode='local', cloud_enabled=False, allow_cloud_fallback=False), provider='ollama', model='test', local=Local())
    local = LocalAdvisoryProvider(provider)
    from app.services.architecture_context_budget import ArchitectureBudgetError
    with pytest.raises(ArchitectureBudgetError):
        asyncio.run(local.generate_structured(prompt='x'*20000, schema=Output, operation='test', project_id=1))
