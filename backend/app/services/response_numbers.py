"""Survey-local display numbers; response primary keys remain unchanged."""
from sqlalchemy import func
from app.models.response import Response


def ranked_responses(db, survey_ids):
    return (db.query(
        Response.id.label("id"),
        func.row_number().over(partition_by=Response.survey_id, order_by=Response.id).label("number"),
    ).filter(Response.survey_id.in_(survey_ids)).subquery())


def response_numbers(db, responses):
    if not responses:
        return {}
    ranked = ranked_responses(db, {r.survey_id for r in responses})
    return dict(db.query(ranked.c.id, ranked.c.number).filter(ranked.c.id.in_([r.id for r in responses])).all())
