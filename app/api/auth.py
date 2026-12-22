"""Authentication routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.schemas import CurrentUserResponse, LoginRequest, TokenResponse
from app.auth.dependencies import get_current_user
from app.auth.identity import CurrentUser
from app.auth.service import authenticate_user, issue_token_for_user
from app.sql.deps import get_auth_db

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, session: Session = Depends(get_auth_db)) -> TokenResponse:
    """Exchange seeded-user credentials for a JWT."""
    user = authenticate_user(session, str(payload.email), payload.password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    return TokenResponse(access_token=issue_token_for_user(user))


@router.get("/me", response_model=CurrentUserResponse)
def read_current_user(current_user: CurrentUser = Depends(get_current_user)) -> CurrentUserResponse:
    """Return identity from the verified token. Query and body fields cannot override it."""
    return CurrentUserResponse(
        user_id=current_user.user_id,
        role=current_user.role,
        department_id=current_user.department_id,
        email=current_user.email,
        student_roll=current_user.student_roll,
    )
