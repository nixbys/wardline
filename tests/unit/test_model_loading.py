"""Models load from the local cache first, so a running deployment does not
contact Hugging Face on every start; only an uncached model is downloaded."""

from wardline.retrieval.embeddings import load_local_first


class _Model:
    calls: list

    def __init__(self, name, local_files_only=False):
        type(self).calls.append(local_files_only)
        if local_files_only and not type(self).cached:
            raise OSError("not in the local cache")


def test_cached_model_loads_without_network():
    _Model.calls, _Model.cached = [], True
    load_local_first(_Model, "m")
    assert _Model.calls == [True]


def test_uncached_model_is_downloaded_once():
    _Model.calls, _Model.cached = [], False
    load_local_first(_Model, "m")
    assert _Model.calls == [True, False]
