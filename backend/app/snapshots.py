"""The exact issue-term scope displayed before sharing and acknowledgement."""


def snapshot_for(batch):
    fields = [
        "id",
        "worker_id",
        "contractor_id",
        "item",
        "quantity",
        "rate_paise",
        "material_notes",
        "terms_version",
        "version",
        "visibility",
    ]
    return {key: getattr(batch, key) for key in fields} | {
        "due_date": str(batch.due_date)
    } | ({"issued_date": str(batch.issued_date)} if batch.issued_date else {})
