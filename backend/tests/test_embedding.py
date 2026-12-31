import base64
import random

from app.embedding import MAX_TOKENS, _dense_model, embed_dense


def test_dense_text_cannot_exceed_the_token_limit():
    blob = base64.b64encode(random.Random(1).randbytes(6000)).decode()  # noqa: S311
    assert len(_dense_model().model.tokenizer.encode(blob).ids) == MAX_TOKENS


def test_vectors_come_back_in_the_order_of_the_texts():
    texts = ["def parse_invoice(raw): ...", "class HttpClient: ...", "SELECT name FROM users"]
    together, alone = embed_dense(texts), [embed_dense([t])[0] for t in texts]
    for a, b in zip(together, alone, strict=True):
        assert max(abs(x - y) for x, y in zip(a, b, strict=True)) < 1e-5
