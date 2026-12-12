"""Tiny epsilon-greedy bandit over every experiment dimension (voice, hook, hour, ...)."""
import random
from .common import load_videos


def arm_stats(kind, dim):
    out = {}
    for v in load_videos():
        if v["kind"] != kind or v.get("score") is None:
            continue
        a = str(v["attrs"].get(dim))
        s = out.setdefault(a, [0, 0.0])
        s[0] += 1
        s[1] += v["score"]
    return out


def shrunk(stats, arm, prior_n=2, prior=0.5):
    n, t = stats.get(str(arm), [0, 0.0])
    return (t + prior * prior_n) / (n + prior_n)


def pick(kind, dim, arms, eps):
    st = arm_stats(kind, dim)
    if random.random() < eps:  # explore: least-tried arm
        m = min(st.get(str(a), [0])[0] for a in arms)
        return random.choice([a for a in arms if st.get(str(a), [0])[0] == m])
    best = max(shrunk(st, a) for a in arms)  # exploit
    return random.choice([a for a in arms if abs(shrunk(st, a) - best) < 1e-9])
