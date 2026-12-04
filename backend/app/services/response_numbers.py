"""Access persisted survey-local numbers without changing primary keys."""
def response_numbers(db, responses):
    return {r.id: r.response_number for r in responses}
