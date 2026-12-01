from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session, object_session
from app.database.session import get_db
from app.agents.runtime import agent_runtime
from app.models import AgentExecution, AgentTask
from app.schemas.agents import AgentCancel, AgentExecutionOut, AgentExecutionStart

router = APIRouter(prefix="/projects/{project_id}/agents", tags=["Project Agents"])

def _out(row):
    result = row.result_json
    session = object_session(row)
    if result is None and row.status == "waiting_for_approval" and session is not None:
        checkpoint = session.query(AgentTask).filter_by(
            execution_id=row.id, status="waiting_for_approval", requires_approval=True,
        ).order_by(AgentTask.sequence.desc()).first()
        result = checkpoint.tool_output if checkpoint else None
    return AgentExecutionOut(id=row.id, project_id=row.project_id, definition_id=row.definition_id, status=row.status, result=result,
        failure_code=row.failure_code, failure_message=row.failure_message,
        cancellation_reason=row.cancellation_reason, created_at=row.created_at)

def _execution(db, project_id, execution_id):
    row = db.query(AgentExecution).filter_by(id=execution_id, project_id=project_id).first()
    if row is None:
        raise HTTPException(404, "Agent execution not found")
    return row

@router.get("/executions", response_model=list[AgentExecutionOut])
def list_executions(project_id: int, db: Session = Depends(get_db)):
    return [_out(row) for row in agent_runtime.list_executions(db, project_id)]

@router.post("/project-planner/executions", response_model=AgentExecutionOut, status_code=status.HTTP_201_CREATED)
async def start_execution(project_id: int, payload: AgentExecutionStart, request: Request, db: Session = Depends(get_db)):
    principal = getattr(request.state, "orbit_principal", None)
    actor = str(principal.get("actor_id"))[:160] if principal and principal.get("actor_id") else None
    if payload.mode == "llm":
        return _out(await agent_runtime.start_llm(db, project_id, requested_by=actor, input_json=payload.input))
    return _out(agent_runtime.start(db, project_id, requested_by=actor, input_json=payload.input))

@router.get("/executions/{execution_id}", response_model=AgentExecutionOut)
def get_execution(project_id: int, execution_id: int, db: Session = Depends(get_db)):
    return _out(_execution(db, project_id, execution_id))

@router.post("/executions/{execution_id}/approve", response_model=AgentExecutionOut)
def approve_execution(project_id: int, execution_id: int, request: Request, db: Session = Depends(get_db)):
    row = _execution(db, project_id, execution_id)
    principal = getattr(request.state, "orbit_principal", None)
    actor = str(principal.get("actor_id"))[:160] if principal and principal.get("actor_id") else "system"
    from app.models import AgentDefinition
    definition = db.get(AgentDefinition, row.definition_id)
    if definition.slug == "openhands-coder":
        from app.services.coding import apply_coding
        return _out(apply_coding(db, project_id, execution_id, actor))
    return _out(agent_runtime.approve_checkpoint(db, execution_id, approved_by=actor))

@router.post("/executions/{execution_id}/cancel", response_model=AgentExecutionOut)
def cancel_execution(project_id: int, execution_id: int, payload: AgentCancel, request: Request, db: Session = Depends(get_db)):
    _execution(db, project_id, execution_id)
    principal = getattr(request.state, "orbit_principal", None)
    actor = str(principal.get("actor_id"))[:160] if principal and principal.get("actor_id") else None
    return _out(agent_runtime.cancel(db, execution_id, cancelled_by=actor, reason=payload.reason))
