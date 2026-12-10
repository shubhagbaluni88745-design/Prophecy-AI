from datetime import datetime, timezone
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from backend.app.db.models import City, DataSource, IngestionRun, NewsArticle
from data_engine.connectors.indian_sources import ALL_CONNECTORS, NewsRSSConnector


def run_connector_sync(db: Session) -> List[Dict[str, Any]]:
    """
    Executes all external connectors, records IngestionRun provenance,
    updates DataSource health honestly, and stores sanitized RSS articles when reachable.
    """
    results: List[Dict[str, Any]] = []
    cities = {c.name: c.id for c in db.query(City).all()}
    now = datetime.now(timezone.utc)

    for conn in ALL_CONNECTORS:
        ds = db.query(DataSource).filter(DataSource.slug == conn.slug).first()
        if not ds:
            continue

        run = IngestionRun(source_id=ds.id, status="running", started_at=now)
        db.add(run)
        db.flush()

        res = conn.fetch()
        ds.last_checked_at = res.retrieved_at
        ds.connection_status = res.connection_status
        ds.last_error = res.error_message
        ds.is_configured = res.connection_status in {"connected", "configured_ready"}

        accepted = 0
        deduped = 0

        if isinstance(conn, NewsRSSConnector) and res.records:
            for item in res.records:
                exists = db.query(NewsArticle).filter(NewsArticle.content_hash == item["content_hash"]).first()
                if exists:
                    deduped += 1
                    continue
                db.add(
                    NewsArticle(
                        source_id=ds.id,
                        headline=item["headline"],
                        summary=item["summary"],
                        original_source=item["original_source"],
                        published_at=item["published_at"],
                        retrieved_at=item["retrieved_at"],
                        location=item["location"],
                        city_id=cities.get(item["location"]),
                        category=item["category"],
                        source_url=item["source_url"],
                        verification_status=item["verification_status"],
                        is_synthetic=False,
                        data_origin=item["data_origin"],
                        content_hash=item["content_hash"],
                    )
                )
                accepted += 1
            ds.last_success_at = res.retrieved_at
            run.status = "completed"
        elif res.connection_status == "connected":
            ds.last_success_at = res.retrieved_at
            accepted = len(res.records)
            run.status = "completed"
        else:
            run.status = res.connection_status
            run.error_message = res.error_message

        run.completed_at = datetime.now(timezone.utc)
        run.records_fetched = len(res.records)
        run.records_accepted = accepted
        run.records_deduplicated = deduped
        run.metadata_json = res.metadata

        results.append(
            {
                "source": conn.slug,
                "status": res.connection_status,
                "fetched": len(res.records),
                "accepted": accepted,
                "deduplicated": deduped,
                "error": res.error_message,
            }
        )

    db.commit()
    return results
