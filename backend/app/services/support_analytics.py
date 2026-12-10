"""Aggregate internal support activity without exporting free-text or identifiers."""
from sqlalchemy import case, func, select
from app.db.models import Complaint, ComplaintStatus, SavedReport, AuditLog, Notification


def support_metrics(db, start, stop):
    def day(column):
        if db.get_bind().dialect.name == "postgresql":
            return func.date(func.timezone("UTC", column))
        return func.date(column)

    def buckets(column, dimension, *conditions):
        query = select(dimension, func.count()).where(*conditions)
        if start:
            query = query.where(column >= start)
        if stop:
            query = query.where(column < stop)
        return dict(db.execute(query.group_by(dimension).order_by(dimension)).all())

    c = Complaint
    submitted = c.is_draft.is_(False)
    statuses = buckets(c.created_at, c.status, submitted)
    statuses = {s.value: statuses.get(s, 0) for s in ComplaintStatus}
    categories = ("mislabeling", "undeclared_allergen", "expired_product", "quality_issue")
    category = case((c.category.in_(categories), c.category), else_="other")
    active = c.status.in_([ComplaintStatus.SUBMITTED, ComplaintStatus.UNDER_REVIEW, ComplaintStatus.ADDITIONAL_INFO_REQUIRED])
    workload = buckets(c.created_at, c.assigned_admin_id, submitted, active)
    anonymous = {f"Reviewer {i}": count for i, count in enumerate(sorted(
        (n for reviewer, n in workload.items() if reviewer), reverse=True), 1)}
    if None in workload:
        anonymous["Unassigned"] = workload[None]
    log = AuditLog
    resolved = (log.resource_type == "complaint", log.action == "complaint.review",
                log.metadata_json["status"].as_string() == ComplaintStatus.RESOLVED.value)
    duration = select(func.avg(log.metadata_json["resolution_hours"].as_float())).where(*resolved)
    if start:
        duration = duration.where(log.created_at >= start)
    if stop:
        duration = duration.where(log.created_at < stop)
    read = buckets(Notification.created_at, Notification.is_read)
    return dict(total=sum(statuses.values()), pending=sum(statuses[s.value] for s in (
        ComplaintStatus.SUBMITTED, ComplaintStatus.UNDER_REVIEW, ComplaintStatus.ADDITIONAL_INFO_REQUIRED)),
        under_review=statuses[ComplaintStatus.UNDER_REVIEW.value], resolved=statuses[ComplaintStatus.RESOLVED.value],
        average_resolution_hours=db.scalar(duration), status=statuses,
        category=buckets(c.created_at, category, submitted),
        submissions=buckets(c.created_at, day(c.created_at), submitted),
        resolutions=buckets(log.created_at, day(log.created_at), *resolved),
        reports=buckets(SavedReport.created_at, day(SavedReport.created_at)),
        notifications={"Read": read.get(True, 0), "Unread": read.get(False, 0)}, workload=anonymous)
