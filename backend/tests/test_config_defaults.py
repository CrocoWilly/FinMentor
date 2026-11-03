"""The shipped defaults a deployment inherits when it sets no environment variable."""

from app.config import Settings


def test_the_shipped_similarity_threshold_excludes_a_near_miss():
    # Measured on the real corpus: covered questions score 0.627-0.770, while questions the
    # material does not cover peak at 0.540 ("什麼是永續期貨合約?") and still returned a
    # citation at 0.5. The class default is the one a deployment inherits, so assert it
    # here rather than on an instance, which .env can override.
    default = Settings.model_fields["retrieval_similarity_threshold"].default
    assert default == 0.6
