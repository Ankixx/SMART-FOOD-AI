"""Real stored counts, no inferred downloads or synthetic application metrics."""
from sqlalchemy import case, func, select
from app.db.models import ApkRelease, WebsiteContent


def publishing_metrics(db):
    def grouped(column, *where):
        return {str(k): v for k, v in db.execute(select(column, func.count()).where(*where).group_by(column))}
    status = {s: 0 for s in ("draft", "validated", "published", "archived")}
    status.update(grouped(ApkRelease.status))
    files = dict(db.execute(select(ApkRelease.version_name, ApkRelease.file_size_bytes).where(ApkRelease.file_size_bytes.is_not(None))).all())
    publication = case((WebsiteContent.published_version.is_not(None), "published"), else_="draft")
    return dict(total=sum(status.values()), status=status, file_sizes=files,
                history=grouped(func.date(ApkRelease.created_at)),
                validation=grouped(ApkRelease.signature_status),
                content=grouped(publication, WebsiteContent.kind != "faq"),
                faq=grouped(publication, WebsiteContent.kind == "faq"),
                downloads=None, downloads_status="unavailable")
