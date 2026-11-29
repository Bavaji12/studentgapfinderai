"""Authentication and student profile routes."""

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from backend.auth import create_access_token, hash_password, verify_password
from backend.dependencies import get_current_user, get_db
from backend.models import ActivityLog, User
from backend.schemas import (
    AuthTokenResponse,
    UserLoginRequest,
    UserOut,
    UserProfileUpdate,
    UserRegisterRequest,
)


router = APIRouter(prefix="/api/auth", tags=["Authentication"])


@router.post("/register", response_model=AuthTokenResponse, status_code=status.HTTP_201_CREATED)
def register_student(payload: UserRegisterRequest, db: Session = Depends(get_db)):
    """Register a new student account and return a JWT token."""
    normalized_email = payload.email.strip().lower()
    existing = db.query(User).filter(User.email == normalized_email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email address already exists.",
        )

    user = User(
        name=payload.name.strip(),
        email=normalized_email,
        hashed_password=hash_password(payload.password),
    )
    db.add(user)
    db.flush()
    db.add(
        ActivityLog(
            user_id=user.id,
            action_type="account_created",
            description="Created GapFinder AI student account.",
        )
    )
    db.commit()
    db.refresh(user)

    token = create_access_token(user_id=user.id, email=user.email)
    return AuthTokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.post("/login", response_model=AuthTokenResponse)
def login_student(payload: UserLoginRequest, db: Session = Depends(get_db)):
    """Authenticate an existing student and issue a JWT token."""
    normalized_email = payload.email.strip().lower()
    user = db.query(User).filter(User.email == normalized_email).first()
    if user is None or not verify_password(payload.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    token = create_access_token(user_id=user.id, email=user.email)
    return AuthTokenResponse(access_token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    """Return the currently authenticated student's profile."""
    return current_user


@router.put("/me", response_model=UserOut)
def update_me(
    payload: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update student profile and examination preferences."""
    if payload.name is not None:
        current_user.name = payload.name.strip()
    if payload.exam_name is not None:
        current_user.exam_name = payload.exam_name.strip() or None
    if payload.exam_date is not None:
        current_user.exam_date = payload.exam_date.strip() or None
    if payload.preferred_daily_hours is not None:
        current_user.preferred_daily_hours = payload.preferred_daily_hours
    if payload.preferred_session_minutes is not None:
        current_user.preferred_session_minutes = payload.preferred_session_minutes

    db.commit()
    db.refresh(current_user)
    return current_user
