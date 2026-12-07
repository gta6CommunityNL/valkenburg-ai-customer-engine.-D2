from uuid import uuid4
from app.personas import PERSONAS
from app.models import Persona
from app.config import settings

def seed_personas(db):
    existing = {p.slug for p in db.query(Persona).filter_by(workspace_id=settings.vv_workspace_id).all()}
    for item in PERSONAS:
        if item["slug"] not in existing:
            db.add(Persona(id=str(uuid4()), workspace_id=settings.vv_workspace_id, active=True, **item))
    db.commit()
