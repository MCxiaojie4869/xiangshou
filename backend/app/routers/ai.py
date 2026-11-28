from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.user import User
from app.schemas.ai import (
    AiAgentExecuteRequest,
    AiAgentExecuteResponse,
    AiAgentTurnRequest,
    AiAgentTurnResponse,
    AiCabinetReportResponse,
    AiChatRequest,
    AiChatResponse,
    AiReadLeafletRequest,
    AiReadLeafletResponse,
    AiSafetyCheckRequest,
    AiSafetyCheckResponse,
)
from app.security import get_current_user
from app.services.ai_agent import execute_agent_action, run_agent_turn
from app.services.ai_assistant import (
    chat_with_cabinet,
    check_medication_safety,
    generate_cabinet_report,
    read_medicine_leaflet,
)

router = APIRouter(prefix="/api/ai", tags=["AI Assistant"])


@router.post("/chat", response_model=AiChatResponse)
async def ai_chat_endpoint(
    payload: AiChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AiChatResponse:
    """Grounded AI assistant over family non-expired inventory and member health profiles."""
    result = await chat_with_cabinet(
        db=db,
        family_id=current_user.family_id,
        question=payload.question,
        patient_profile_id=payload.patient_profile_id,
        history=[msg.model_dump() for msg in payload.history],
    )
    return AiChatResponse(**result)


@router.post("/safety-check", response_model=AiSafetyCheckResponse)
async def ai_safety_check_endpoint(
    payload: AiSafetyCheckRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AiSafetyCheckResponse:
    """Check selected family medicines for ingredient overlap and profile allergies."""
    result = await check_medication_safety(
        db=db,
        family_id=current_user.family_id,
        medicine_ids=payload.medicine_ids,
        patient_profile_id=payload.patient_profile_id,
    )
    return AiSafetyCheckResponse(**result)


@router.post("/read-leaflet", response_model=AiReadLeafletResponse)
async def ai_read_leaflet_endpoint(
    payload: AiReadLeafletRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AiReadLeafletResponse:
    """Distill a medicine leaflet into 4 plain-Chinese cards and optionally save to Medicine."""
    result = await read_medicine_leaflet(
        db=db,
        family_id=current_user.family_id,
        image_base64=payload.image_base64,
        medicine_id=payload.medicine_id,
        medicine_name=payload.medicine_name,
        save_to_medicine=payload.save_to_medicine,
        mock_sample=payload.mock_sample,
    )
    return AiReadLeafletResponse(**result)


@router.post("/cabinet-report", response_model=AiCabinetReportResponse)
async def ai_cabinet_report_endpoint(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AiCabinetReportResponse:
    """Generate a live AI + metrics health summary for the current family cabinet."""
    result = await generate_cabinet_report(
        db=db,
        family_id=current_user.family_id,
    )
    return AiCabinetReportResponse(**result)


@router.post("/agent/turn", response_model=AiAgentTurnResponse)
async def ai_agent_turn_endpoint(
    payload: AiAgentTurnRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AiAgentTurnResponse:
    """Run one DeepSeek tool-calling turn with optional box photo recognition."""
    result = await run_agent_turn(
        db=db,
        family_id=current_user.family_id,
        message=payload.message,
        image_base64=payload.image_base64,
        images_base64=payload.resolved_images,
        patient_profile_id=payload.patient_profile_id,
        history=[msg.model_dump() for msg in payload.history],
    )
    return AiAgentTurnResponse(**result)


@router.post("/agent/execute", response_model=AiAgentExecuteResponse)
def ai_agent_execute_endpoint(
    payload: AiAgentExecuteRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AiAgentExecuteResponse:
    """Execute a user-confirmed AI agent action card safely inside family scope."""
    result = execute_agent_action(
        db=db,
        current_user=current_user,
        action_type=payload.action_type,
        payload=payload.payload,
    )
    return AiAgentExecuteResponse(**result)
