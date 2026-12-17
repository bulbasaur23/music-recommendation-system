"""The song map's layout maths (Task 10): 652 numbers per song -> a point on a page.

t-SNE places songs so that each song's nearest neighbours in the recommender's own
space stay near it on the page (it keeps neighbourhoods, not global distances: the gap
between two clusters means little). Each run starts from a fresh layout, so it is then
rotated / reflected / scaled / shifted (Procrustes) onto the previous one, and songs
stay roughly where visitors saw them last time. See the note "Dimensionality
Reduction (t-SNE, PCA, Procrustes)".
"""

import numpy as np
from scipy.linalg import orthogonal_procrustes
from sklearn.manifold import TSNE

MIN_LAYOUT_SONGS = 10  # fewer songs than this: no map (t-SNE needs a neighbourhood)


def tsne_layout(x: np.ndarray, *, random_state: int = 7) -> np.ndarray:
    """(n, d) rows -> (n, 2) raw t-SNE coordinates. Cosine distance: the rows are the
    recommender's unit vectors, where cosine is exactly the all-switches score."""
    n = len(x)
    if n < MIN_LAYOUT_SONGS:
        raise ValueError(f"need at least {MIN_LAYOUT_SONGS} songs for a layout, got {n}")
    tsne = TSNE(
        n_components=2,
        metric="cosine",
        init="pca",
        perplexity=min(30.0, (n - 1) / 3),
        random_state=random_state,
    )
    return tsne.fit_transform(np.asarray(x, dtype=np.float64))


def align_to(new: np.ndarray, old: np.ndarray, rows: np.ndarray | None = None) -> np.ndarray:
    """Move `new` (all of it) by the rotation/reflection + uniform scale + shift that best
    lays new[rows] onto old (least squares). rows defaults to every row of `new`."""
    paired = new if rows is None else new[rows]
    mu_new, mu_old = paired.mean(axis=0), old.mean(axis=0)
    a, b = paired - mu_new, old - mu_old
    rot, singular_sum = orthogonal_procrustes(a, b)  # min ‖a·rot − b‖ over orthogonal R
    norm = float((a**2).sum())
    scale = singular_sum / norm if norm > 0 else 1.0
    return (new - mu_new) @ rot * scale + mu_old


def fit_unit_box(p: np.ndarray) -> np.ndarray:
    """Scale uniformly (aspect kept) into [0, 1]², centred on the shorter side."""
    lo = p.min(axis=0)
    span = np.ptp(p, axis=0)
    longest = float(span.max())
    scale = 1.0 / longest if longest > 0 else 0.0
    return (p - lo) * scale + (1.0 - span * scale) / 2
