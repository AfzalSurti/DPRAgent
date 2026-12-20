from fastapi import HTTPException


def get_or_404(db, model, id_, what="item"):
    obj = db.get(model, id_)
    if obj is None:
        raise HTTPException(404, f"No such {what}")
    return obj
