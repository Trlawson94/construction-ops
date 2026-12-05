from datetime import datetime, timezone
from io import BytesIO
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from PIL import Image, ImageOps, UnidentifiedImageError
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import models as m
from .auth import accessible_projects, current_user, organization_id, password_hash
from .db import get_db

router = APIRouter()
Database = Annotated[Session, Depends(get_db)]
Actor = Annotated[m.User, Depends(current_user)]
MAX_IMAGES = 5
MAX_IMAGE_BYTES = 8 * 1024 * 1024


class AccountIn(BaseModel):
    display_name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
    email: Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True, max_length=255, pattern=r'^[^@\s]+@[^@\s]+\.[^@\s]+$')]
    password: str = Field(min_length=12, max_length=128)


class ReviewIn(BaseModel):
    status: Literal['approved', 'rejected']


def user_profile(user: m.User):
    return {'id': user.id, 'name': user.display_name, 'role': user.role}


def require_role(user: m.User, *roles: str):
    if user.role not in roles:
        raise HTTPException(403, 'This feature is unavailable for your role')


@router.get('/auth/me')
def profile(user: Actor):
    return user_profile(user)


@router.get('/organization/chart')
def chart(db: Database, user: Actor):
    require_role(user, 'org_admin', 'pm', 'field_hand')
    line = db.get(m.ReportingLine, user.id)
    if user.role == 'field_hand':
        # The field view contains only the signed-in user's reporting path.
        if not line:
            return []
        manager = db.get(m.User, line.parent_id)
        people = [(user, manager.id), (manager, line.organization_id)]
        if line.organization_id:
            people.append((db.get(m.User, line.organization_id), None))
    else:
        reports = db.query(m.User, m.ReportingLine.parent_id).join(
            m.ReportingLine, m.ReportingLine.user_id == m.User.id,
        )
        if user.role == 'org_admin':
            reports = reports.filter(m.ReportingLine.organization_id == user.id)
        else:
            reports = reports.filter(m.ReportingLine.parent_id == user.id)
        people = [(user, line.parent_id if line else None), *reports.order_by(m.User.display_name, m.User.id)]
        if line and line.organization_id:
            people.append((db.get(m.User, line.organization_id), None))
    return [
        {**user_profile(person), 'parent_id': parent_id, **(
            {'email': person.email} if user.role != 'field_hand' else {}
        )}
        for person, parent_id in people
    ]


@router.post('/organization/accounts', status_code=201)
def create_account(body: AccountIn, db: Database, user: Actor):
    require_role(user, 'org_admin', 'pm')
    role = 'pm' if user.role == 'org_admin' else 'field_hand'
    account = m.User(
        display_name=body.display_name, email=body.email,
        password_hash=password_hash.hash(body.password), role=role,
    )
    try:
        db.add(account)
        db.flush()
        db.add(m.ReportingLine(
            user_id=account.id, parent_id=user.id, organization_id=organization_id(db, user),
        ))
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, 'An account already uses that email')
    return user_profile(account)


@router.get('/organization/reporting')
def reporting(db: Database, user: Actor):
    require_role(user, 'org_admin')
    projects = accessible_projects(db, user)
    project_ids = projects.with_entities(m.Project.id).subquery()
    members = db.query(m.User.role, func.count(m.User.id)).join(
        m.ReportingLine, m.ReportingLine.user_id == m.User.id,
    ).filter(m.ReportingLine.organization_id == user.id).group_by(m.User.role)
    reviews = db.query(m.FieldSubmission.status, func.count(m.FieldSubmission.id)).join(
        project_ids, project_ids.c.id == m.FieldSubmission.project_id,
    ).group_by(m.FieldSubmission.status)
    quote_count = db.query(m.Quote).join(project_ids, project_ids.c.id == m.Quote.project_id).count()
    return {
        'project_count': projects.count(), 'quote_count': quote_count,
        'members': dict(members), 'submissions': dict(reviews),
    }


@router.get('/organization/projects')
def managed_projects(db: Database, user: Actor):
    require_role(user, 'org_admin')
    projects = accessible_projects(db, user)
    project_ids = projects.with_entities(m.Project.id).subquery()
    assignments = db.query(m.ProjectMember).join(
        project_ids, project_ids.c.id == m.ProjectMember.project_id,
    ).join(m.ReportingLine, m.ReportingLine.user_id == m.ProjectMember.user_id).filter(
        m.ReportingLine.organization_id == user.id, m.ProjectMember.role == 'pm',
    ).order_by(m.ProjectMember.user_id)
    managers = {}
    for assignment in assignments:
        managers.setdefault(assignment.project_id, []).append(assignment.user_id)
    return [
        {'id': project.id, 'name': project.name, 'manager_ids': managers.get(project.id, [])}
        for project in projects.order_by(m.Project.name)
    ]


@router.put('/organization/projects/{project_id}/managers/{manager_id}')
def assign_manager(project_id: int, manager_id: int, db: Database, user: Actor):
    require_role(user, 'org_admin')
    if not accessible_projects(db, user).filter(m.Project.id == project_id).first():
        raise HTTPException(404, 'Project not found')
    manager = db.get(m.User, manager_id)
    if not manager or manager.role != 'pm' or organization_id(db, manager) != user.id:
        raise HTTPException(404, 'Project manager not found')
    existing = db.query(m.ProjectMember).filter_by(project_id=project_id, user_id=manager_id).first()
    if existing is None:
        db.add(m.ProjectMember(project_id=project_id, user_id=manager_id, role='pm'))
    else:
        existing.role = 'pm'
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.query(m.ProjectMember).filter_by(project_id=project_id, user_id=manager_id, role='pm').first()
        if not existing:
            raise HTTPException(409, 'Project assignment changed. Please retry.')
    return {'manager_id': manager_id}


def field_projects(db: Session, user: m.User):
    line = db.get(m.ReportingLine, user.id)
    manager = db.get(m.User, line.parent_id) if line else None
    if not manager or manager.role != 'pm':
        raise HTTPException(403, 'No project manager is assigned')
    return accessible_projects(db, manager).filter(m.ProjectMember.role == 'pm')


@router.get('/field/projects')
def submission_projects(db: Database, user: Actor):
    require_role(user, 'field_hand')
    return [
        {'id': project.id, 'name': project.name}
        for project in field_projects(db, user).order_by(m.Project.name)
    ]


def visible_submissions(db: Session, user: m.User):
    require_role(user, 'pm', 'field_hand')
    query = db.query(m.FieldSubmission)
    if user.role == 'field_hand':
        return query.filter_by(author_id=user.id)
    project_ids = accessible_projects(db, user).filter(
        m.ProjectMember.role == 'pm',
    ).with_entities(m.Project.id)
    return query.filter(m.FieldSubmission.project_id.in_(project_ids.statement))


def utc_timestamp(value: datetime | None):
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


@router.get('/field/submissions')
def submissions(db: Database, user: Actor):
    rows = visible_submissions(db, user).join(
        m.Project, m.Project.id == m.FieldSubmission.project_id,
    ).join(m.User, m.User.id == m.FieldSubmission.author_id).with_entities(
        m.FieldSubmission, m.Project.name, m.User.display_name,
    ).order_by(m.FieldSubmission.id.desc()).all()
    if not rows:
        return []
    visible_ids = visible_submissions(db, user).with_entities(m.FieldSubmission.id)
    image_rows = db.query(m.SubmissionImage.submission_id, m.SubmissionImage.id).filter(
        m.SubmissionImage.submission_id.in_(visible_ids.statement),
    ).order_by(m.SubmissionImage.id)
    images = {}
    for submission_id, image_id in image_rows:
        images.setdefault(submission_id, []).append(image_id)
    return [
        {'id': submission.id, 'project': project, 'author': author, 'summary': submission.summary,
         'status': submission.status, 'created_at': utc_timestamp(submission.created_at),
         'reviewed_at': utc_timestamp(submission.reviewed_at), 'image_ids': images.get(submission.id, [])}
        for submission, project, author in rows
    ]


def prepare_image(upload: UploadFile):
    data = upload.file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, 'Each image must be 8 MB or smaller')
    try:
        with Image.open(BytesIO(data), formats=['JPEG', 'PNG', 'WEBP']) as source:
            if source.width * source.height > 30_000_000:
                raise HTTPException(422, 'Images must be 30 megapixels or smaller')
            image = ImageOps.exif_transpose(source)
            image.thumbnail((2400, 2400))
            output = BytesIO()
            image.convert('RGB').save(output, 'JPEG', quality=90)
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise HTTPException(422, 'Upload valid JPEG, PNG, or WebP images')
    return m.SubmissionImage(media_type='image/jpeg', data=output.getvalue())


@router.post('/field/submissions', status_code=201)
def create_submission(
    db: Database, user: Actor, project_id: Annotated[int, Form()],
    summary: Annotated[str, Form(max_length=5000)], images: Annotated[list[UploadFile], File()],
):
    require_role(user, 'field_hand')
    if not field_projects(db, user).filter(m.Project.id == project_id).first():
        raise HTTPException(404, 'Project not found')
    if not summary.strip() or not 1 <= len(images) <= MAX_IMAGES:
        raise HTTPException(422, 'Add a summary and one to five images')
    attachments = [prepare_image(upload) for upload in images]
    submission = m.FieldSubmission(project_id=project_id, author_id=user.id, summary=summary.strip())
    db.add(submission)
    db.flush()
    for image in attachments:
        image.submission_id = submission.id
    db.add_all(attachments)
    db.commit()
    return {'id': submission.id, 'status': submission.status}


@router.get('/field/submissions/{submission_id}/images/{image_id}')
def submission_image(submission_id: int, image_id: int, db: Database, user: Actor):
    if not visible_submissions(db, user).filter(m.FieldSubmission.id == submission_id).first():
        raise HTTPException(404, 'Submission not found')
    image = db.query(m.SubmissionImage).filter_by(id=image_id, submission_id=submission_id).first()
    if not image:
        raise HTTPException(404, 'Image not found')
    return Response(image.data, media_type=image.media_type, headers={
        'Cache-Control': 'private, no-store', 'X-Content-Type-Options': 'nosniff',
    })


@router.patch('/field/submissions/{submission_id}')
def review_submission(submission_id: int, body: ReviewIn, db: Database, user: Actor):
    require_role(user, 'pm')
    visible = visible_submissions(db, user).filter(m.FieldSubmission.id == submission_id)
    if not visible.first():
        raise HTTPException(404, 'Submission not found')
    result = db.execute(update(m.FieldSubmission).where(
        m.FieldSubmission.id.in_(visible.with_entities(m.FieldSubmission.id).statement),
        m.FieldSubmission.status == 'pending',
    ).values(status=body.status, reviewer_id=user.id, reviewed_at=m.now()))
    if not result.rowcount:
        db.rollback()
        raise HTTPException(409, 'This submission has already been reviewed')
    db.commit()
    return {'id': submission_id, 'status': body.status}
