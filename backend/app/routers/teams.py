from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import get_current_user, require_admin, require_approved_surveyor, require_permission
from app.models.notification import NotificationType
from app.models.permission import PermissionCode, SurveyCollaborator, UserPermission
from app.models.survey import Survey
from app.models.team import Team, TeamMember, TeamRole
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.phase3 import (
    CollaboratorRead,
    CollaboratorUpsertRequest,
    PermissionGrantRequest,
    TeamCreate,
    TeamMemberAdd,
    TeamMemberRead,
    TeamRead,
    TeamUpdate,
    UserPermissionRead,
)
from app.services.activity_service import log_activity
from app.services.notification_service import create_notification

router = APIRouter(tags=["Teams & Permissions"])


def _serialize_team(team: Team, db: Session) -> TeamRead:
    members_out: List[TeamMemberRead] = []
    for m in team.members:
        u = db.query(User).filter(User.id == m.user_id).first()
        if u:
            members_out.append(
                TeamMemberRead(
                    id=m.id,
                    team_id=m.team_id,
                    user_id=m.user_id,
                    user_name=u.full_name,
                    user_email=u.email,
                    user_role=u.role.value,
                    team_role=m.team_role.value,
                    joined_at=m.joined_at,
                )
            )
    return TeamRead(
        id=team.id,
        name=team.name,
        description=team.description,
        region=team.region,
        is_active=team.is_active,
        created_by=team.created_by,
        created_at=team.created_at,
        members=members_out,
    )


# ─── Teams (Admin / teams:manage) ────────────────────────────────────────────

@router.get("/admin/teams", response_model=List[TeamRead])
def list_teams(
    user: User = Depends(require_permission(PermissionCode.TEAMS_MANAGE.value)),
    db: Session = Depends(get_db),
):
    teams = db.query(Team).order_by(Team.created_at.desc()).all()
    return [_serialize_team(t, db) for t in teams]


@router.post("/admin/teams", response_model=TeamRead, status_code=status.HTTP_201_CREATED)
def create_team(
    payload: TeamCreate,
    admin: User = Depends(require_permission(PermissionCode.TEAMS_MANAGE.value)),
    db: Session = Depends(get_db),
):
    existing = db.query(Team).filter(Team.name == payload.name.strip()).first()
    if existing:
        raise HTTPException(status_code=409, detail="Team with this name already exists.")
    team = Team(
        name=payload.name.strip(),
        description=payload.description,
        region=payload.region,
        created_by=admin.id,
    )
    db.add(team)
    db.commit()
    db.refresh(team)
    log_activity(
        db,
        actor_id=admin.id,
        action="team_created",
        entity_type="team",
        entity_id=team.id,
        description=f"Created team '{team.name}'.",
    )
    return _serialize_team(team, db)


@router.patch("/admin/teams/{team_id}", response_model=TeamRead)
def update_team(
    team_id: int,
    payload: TeamUpdate,
    admin: User = Depends(require_permission(PermissionCode.TEAMS_MANAGE.value)),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found.")
    if payload.name is not None:
        team.name = payload.name.strip()
    if payload.description is not None:
        team.description = payload.description
    if payload.region is not None:
        team.region = payload.region
    if payload.is_active is not None:
        team.is_active = payload.is_active
    db.commit()
    db.refresh(team)
    log_activity(
        db,
        actor_id=admin.id,
        action="team_updated",
        entity_type="team",
        entity_id=team.id,
        description=f"Updated team '{team.name}'.",
    )
    return _serialize_team(team, db)


@router.delete("/admin/teams/{team_id}", response_model=MessageResponse)
def delete_team(
    team_id: int,
    admin: User = Depends(require_permission(PermissionCode.TEAMS_MANAGE.value)),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found.")
    name = team.name
    db.delete(team)
    db.commit()
    log_activity(
        db,
        actor_id=admin.id,
        action="team_deleted",
        entity_type="team",
        entity_id=team_id,
        description=f"Deleted team '{name}'.",
    )
    return MessageResponse(message=f"Team '{name}' deleted.")


@router.post("/admin/teams/{team_id}/members", response_model=TeamRead)
def add_team_member(
    team_id: int,
    payload: TeamMemberAdd,
    admin: User = Depends(require_permission(PermissionCode.TEAMS_MANAGE.value)),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found.")
    target_user = db.query(User).filter(User.id == payload.user_id).first()
    if not target_user:
        raise HTTPException(status_code=404, detail="User not found.")
    try:
        role_enum = TeamRole(payload.team_role)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid team_role. Use lead, member, or reviewer.")

    existing = (
        db.query(TeamMember)
        .filter(TeamMember.team_id == team_id, TeamMember.user_id == payload.user_id)
        .first()
    )
    if existing:
        existing.team_role = role_enum
    else:
        db.add(TeamMember(team_id=team_id, user_id=payload.user_id, team_role=role_enum))
    db.commit()
    db.refresh(team)

    create_notification(
        db,
        user_id=target_user.id,
        title="Team Assignment",
        message=f"You have been added to team '{team.name}' as {role_enum.value}.",
        notification_type=NotificationType.TEAM_UPDATED,
        entity_type="team",
        entity_id=team.id,
    )
    log_activity(
        db,
        actor_id=admin.id,
        action="team_member_added",
        entity_type="team",
        entity_id=team.id,
        description=f"Added {target_user.full_name} to team '{team.name}' as {role_enum.value}.",
    )
    return _serialize_team(team, db)


@router.delete("/admin/teams/{team_id}/members/{user_id}", response_model=TeamRead)
def remove_team_member(
    team_id: int,
    user_id: int,
    admin: User = Depends(require_permission(PermissionCode.TEAMS_MANAGE.value)),
    db: Session = Depends(get_db),
):
    team = db.query(Team).filter(Team.id == team_id).first()
    if not team:
        raise HTTPException(status_code=404, detail="Team not found.")
    member = (
        db.query(TeamMember)
        .filter(TeamMember.team_id == team_id, TeamMember.user_id == user_id)
        .first()
    )
    if not member:
        raise HTTPException(status_code=404, detail="Team member not found.")
    db.delete(member)
    db.commit()
    db.refresh(team)
    log_activity(
        db,
        actor_id=admin.id,
        action="team_member_removed",
        entity_type="team",
        entity_id=team.id,
        description=f"Removed user #{user_id} from team '{team.name}'.",
    )
    return _serialize_team(team, db)


@router.get("/surveyor/my-teams", response_model=List[TeamRead])
def get_my_teams(
    current_user: User = Depends(require_approved_surveyor),
    db: Session = Depends(get_db),
):
    memberships = db.query(TeamMember).filter(TeamMember.user_id == current_user.id).all()
    team_ids = [m.team_id for m in memberships]
    if not team_ids:
        return []
    teams = db.query(Team).filter(Team.id.in_(team_ids), Team.is_active == True).all()
    return [_serialize_team(t, db) for t in teams]


# ─── Granular Permissions (Admin only) ───────────────────────────────────────

@router.get("/admin/permissions/catalog")
def get_permissions_catalog(admin: User = Depends(require_admin)):
    return [{"code": p.value, "name": p.name} for p in PermissionCode]


@router.get("/admin/users/{user_id}/permissions", response_model=List[UserPermissionRead])
def list_user_permissions(
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    return (
        db.query(UserPermission)
        .filter(UserPermission.user_id == user_id)
        .order_by(UserPermission.permission_code.asc())
        .all()
    )


@router.post("/admin/users/{user_id}/permissions", response_model=UserPermissionRead, status_code=201)
def grant_user_permission(
    user_id: int,
    payload: PermissionGrantRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")
    valid_codes = {p.value for p in PermissionCode}
    if payload.permission_code not in valid_codes:
        raise HTTPException(status_code=400, detail=f"Invalid permission_code. Valid: {sorted(valid_codes)}")

    existing = (
        db.query(UserPermission)
        .filter(
            UserPermission.user_id == user_id,
            UserPermission.permission_code == payload.permission_code,
        )
        .first()
    )
    if existing:
        return existing

    perm = UserPermission(
        user_id=user_id,
        permission_code=payload.permission_code,
        granted_by=admin.id,
    )
    db.add(perm)
    db.commit()
    db.refresh(perm)

    create_notification(
        db,
        user_id=user_id,
        title="Permission Granted",
        message=f"You were granted permission '{payload.permission_code}'.",
        notification_type=NotificationType.PERMISSION_UPDATED,
        entity_type="user_permission",
        entity_id=perm.id,
    )
    log_activity(
        db,
        actor_id=admin.id,
        action="permission_granted",
        entity_type="user",
        entity_id=user_id,
        description=f"Granted '{payload.permission_code}' to {target.full_name}.",
    )
    return perm


@router.delete("/admin/users/{user_id}/permissions/{permission_code:path}", response_model=MessageResponse)
def revoke_user_permission(
    user_id: int,
    permission_code: str,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    perm = (
        db.query(UserPermission)
        .filter(
            UserPermission.user_id == user_id,
            UserPermission.permission_code == permission_code,
        )
        .first()
    )
    if not perm:
        raise HTTPException(status_code=404, detail="Permission not found for user.")
    db.delete(perm)
    db.commit()
    log_activity(
        db,
        actor_id=admin.id,
        action="permission_revoked",
        entity_type="user",
        entity_id=user_id,
        description=f"Revoked '{permission_code}' from user #{user_id}.",
    )
    return MessageResponse(message=f"Permission '{permission_code}' revoked.")


# ─── Survey Collaborators ────────────────────────────────────────────────────

@router.get("/admin/surveys/{survey_id}/collaborators", response_model=List[CollaboratorRead])
def list_survey_collaborators(
    survey_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    rows = db.query(SurveyCollaborator).filter(SurveyCollaborator.survey_id == survey_id).all()
    out: List[CollaboratorRead] = []
    for c in rows:
        u = db.query(User).filter(User.id == c.user_id).first()
        if u:
            out.append(
                CollaboratorRead(
                    id=c.id,
                    survey_id=c.survey_id,
                    user_id=c.user_id,
                    user_name=u.full_name,
                    user_email=u.email,
                    can_edit=c.can_edit,
                    can_view_responses=c.can_view_responses,
                    can_verify_responses=c.can_verify_responses,
                    created_at=c.created_at,
                )
            )
    return out


@router.post("/admin/surveys/{survey_id}/collaborators", response_model=CollaboratorRead, status_code=201)
def upsert_survey_collaborator(
    survey_id: int,
    payload: CollaboratorUpsertRequest,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found.")
    user = db.query(User).filter(User.id == payload.user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    collab = (
        db.query(SurveyCollaborator)
        .filter(
            SurveyCollaborator.survey_id == survey_id,
            SurveyCollaborator.user_id == payload.user_id,
        )
        .first()
    )
    if collab:
        collab.can_edit = payload.can_edit
        collab.can_view_responses = payload.can_view_responses
        collab.can_verify_responses = payload.can_verify_responses
    else:
        collab = SurveyCollaborator(
            survey_id=survey_id,
            user_id=payload.user_id,
            can_edit=payload.can_edit,
            can_view_responses=payload.can_view_responses,
            can_verify_responses=payload.can_verify_responses,
            added_by=admin.id,
        )
        db.add(collab)
    db.commit()
    db.refresh(collab)

    create_notification(
        db,
        user_id=user.id,
        title="Survey Collaborator Access",
        message=f"You were added as a collaborator on survey '{survey.title}'.",
        notification_type=NotificationType.TEAM_UPDATED,
        entity_type="survey",
        entity_id=survey.id,
    )
    return CollaboratorRead(
        id=collab.id,
        survey_id=collab.survey_id,
        user_id=collab.user_id,
        user_name=user.full_name,
        user_email=user.email,
        can_edit=collab.can_edit,
        can_view_responses=collab.can_view_responses,
        can_verify_responses=collab.can_verify_responses,
        created_at=collab.created_at,
    )


@router.delete("/admin/surveys/{survey_id}/collaborators/{user_id}", response_model=MessageResponse)
def remove_survey_collaborator(
    survey_id: int,
    user_id: int,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    collab = (
        db.query(SurveyCollaborator)
        .filter(
            SurveyCollaborator.survey_id == survey_id,
            SurveyCollaborator.user_id == user_id,
        )
        .first()
    )
    if not collab:
        raise HTTPException(status_code=404, detail="Collaborator not found.")
    db.delete(collab)
    db.commit()
    return MessageResponse(message="Collaborator removed.")
