from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.orm import Session
from .config import settings
from .db import get_db
from .models import User, ProjectMember, Project, ReportingLine, InventoryItem, OrganizationInventoryItem

password_hash = PasswordHash.recommended()
bearer = HTTPBearer()

def create_token(user: User):
    return jwt.encode({'sub': str(user.id), 'exp': datetime.now(timezone.utc) + timedelta(hours=8)}, settings.jwt_secret, algorithm='HS256')

def current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer), db: Session = Depends(get_db)):
    try:
        payload = jwt.decode(credentials.credentials, settings.jwt_secret, algorithms=['HS256'])
        user = db.get(User, int(payload['sub']))
    except (jwt.PyJWTError, KeyError, ValueError):
        user = None
    if not user:
        raise HTTPException(401, 'Invalid or expired token')
    return user

def organization_id(db: Session, user: User):
    if user.role == 'org_admin':
        return user.id
    line = db.get(ReportingLine, user.id)
    return line.organization_id if line else None


def project_scope(db: Session, user: User):
    org_id = organization_id(db, user)
    if org_id is None:
        scoped_creators = select(ReportingLine.user_id).where(ReportingLine.organization_id.is_not(None))
        return db.query(Project).filter(
            Project.created_by.not_in(scoped_creators),
            Project.created_by.not_in(select(User.id).where(User.role == 'org_admin')),
        )
    scoped_creators = select(ReportingLine.user_id).where(ReportingLine.organization_id == org_id)
    return db.query(Project).filter((Project.created_by == org_id) | Project.created_by.in_(scoped_creators))


def staff_user(user: User = Depends(current_user)):
    if user.role == 'field_hand':
        raise HTTPException(403, 'This feature requires staff access')
    return user


def accessible_projects(db: Session, user: User):
    query = project_scope(db, user)
    if user.role in ('admin', 'org_admin'):
        return query
    return query.join(ProjectMember).filter(ProjectMember.user_id == user.id)


def inventory_scope(db: Session, user: User):
    org_id = organization_id(db, user)
    if org_id is None:
        return db.query(InventoryItem)
    return db.query(OrganizationInventoryItem).filter_by(organization_id=org_id)


def project_role(db: Session, project_id: int, user: User, edit=False, manage=False):
    staff_user(user)
    project = accessible_projects(db, user).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(404, 'Project not found')
    if user.role in ('admin', 'org_admin'):
        return project
    member = db.query(ProjectMember).filter_by(project_id=project_id, user_id=user.id).one()
    if manage and (member.role != 'pm' or user.role != 'pm'):
        raise HTTPException(403, 'PM permission required')
    if edit and member.role not in ('pm', 'estimator'):
        raise HTTPException(403, 'Edit permission required')
    return project
