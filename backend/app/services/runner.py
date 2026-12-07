from uuid import uuid4
from datetime import datetime, timezone
from app.models import Run,Persona,SimulationSession,Finding
from app.services.crawler import crawl_read_only
from app.services.ai import analyze_persona,summarize
from app.config import settings

async def execute_run(db,run_id):
    run=db.get(Run,run_id)
    if not run:return
    try:
        run.status="running"; run.started_at=datetime.now(timezone.utc); db.commit()
        settings.assert_staging_target(run.target_url)
        pages=await crawl_read_only(run.target_url)
        personas=db.query(Persona).filter_by(workspace_id=settings.vv_workspace_id,active=True).limit(settings.max_personas_per_run).all()
        all_findings=[]
        for persona in personas:
            findings=analyze_persona(persona.profile,pages)
            session=SimulationSession(id=str(uuid4()),workspace_id=settings.vv_workspace_id,run_id=run.id,
                persona_id=persona.id,session_status="completed",journey=[{"visited_pages":len(pages),"language":persona.language}],
                friction_points=findings,conversion_intent="hypothesis_only",finished_at=datetime.now(timezone.utc))
            db.add(session); db.flush()
            for item in findings:
                f=Finding(id=str(uuid4()),workspace_id=settings.vv_workspace_id,run_id=run.id,session_id=session.id,
                    category=item.get("category","ux"),severity=item.get("severity","medium"),title=item.get("title","Finding"),
                    page_url=item.get("url",run.target_url),evidence=item.get("evidence",""),recommendation=item.get("recommendation",""),
                    confidence=item.get("confidence",0.5),evidence_type=item.get("source","synthetic"))
                db.add(f); all_findings.append(item)
        run.summary=summarize(all_findings); run.status="completed"; run.finished_at=datetime.now(timezone.utc); db.commit()
    except Exception as exc:
        db.rollback()
        run=db.get(Run,run_id)
        run.status="failed"; run.error_message=str(exc)[:500]; run.finished_at=datetime.now(timezone.utc); db.commit()
