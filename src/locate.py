"""Find where named parts are inside a generated illustration using Gemini vision (free tier)."""
from .llm import ask_json_image
from .common import log


def locate(image_path, labels):
    """labels -> {label: (x, y)} with x,y in 0..1. Missing labels are simply absent."""
    labels = list(dict.fromkeys(labels))
    if not labels:
        return {}
    prompt = ("This is a cutaway illustration. For each part name below, give ONE point on the part where it is clearly visible, "
              "using a 0-1000 grid (y from top, x from left). Skip any part that is not visible.\n"
              f"Parts: {labels}\n"
              'Return ONLY JSON: {"points":[{"label":"<exact part name>","y":int,"x":int}]}')
    try:
        res = ask_json_image(prompt, image_path)
        out = {}
        for p in res.get("points", []):
            lab = next((l for l in labels if l.lower() == str(p.get("label", "")).lower()), None)
            if lab and 0 <= p["x"] <= 1000 and 0 <= p["y"] <= 1000:
                out[lab] = (p["x"] / 1000.0, p["y"] / 1000.0)
        return out
    except Exception as e:  # noqa
        log.warning("locate failed: %s", str(e)[:150])
        return {}
