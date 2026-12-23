from v10 import correlation, find, references


class Model:
    """Replies in turn. No network."""

    def __init__(self, *replies):
        self.replies, self.bodies = list(replies), []

    def ask(self, body):
        self.bodies.append(body)
        return {"content": self.replies.pop(0)}


QUESTION = "Ngân hàng có phải đánh giá khả năng trả nợ trước khi ký không?"
TERMS = {"terms": ["assess creditworthiness", "conclusion of the credit agreement"]}
GOOD = {
    "picks": [
        {"unit": "Art8(1)", "role": "main", "quote": "the creditor assesses the consumer's creditworthiness"}
    ]
}


def test_ranking_puts_the_duty_to_assess_first():
    assert find.rank("obligation to assess the creditworthiness of the consumer")[0] == "Art8(1)"
    assert find.rank("zebra") == [] and find.rank("Ngân hàng") == []


def test_every_unit_with_text_is_searched():
    assert len(find.scores("credit")) == sum(bool(t.strip()) for t in references.texts().values()) == 92


def test_a_question_in_vietnamese_goes_through_words_of_the_law():
    client = Model(TERMS, GOOD)
    assert find.choose(client, QUESTION) == GOOD["picks"]
    assert "Art8(1)" in client.bodies[1]["messages"][1]["content"]


def test_an_invented_quote_is_sent_back_and_never_used():
    bad = {"picks": [{**GOOD["picks"][0], "quote": "the bank must call the customer"}]}
    assert find.choose(Model(TERMS, bad, GOOD), QUESTION) == GOOD["picks"]
    assert find.choose(Model(TERMS, bad, bad, bad), QUESTION) is None


def test_no_provision_is_an_answer_of_its_own():
    assert find.choose(Model(TERMS, {"picks": []}), QUESTION) == []


def test_a_pack_carries_the_exceptions_nobody_cites():
    pack = find.pack(["Art5(1)"])["Art5(1)"]
    assert "Art2(3)" in {x["source"] for x in pack["limits"]} and "Art5(3)" in pack["unread"]


def test_the_key_has_questions_with_and_without_an_answer():
    questions = correlation.load()
    assert questions["18"]["answer"] == ["Art8(1)", "Art8(2)"]
    assert questions["17"]["answer"] == [] and "22" not in questions  # new; and added to the old text later
    assert all(references.texts()[u].strip() for q in questions.values() for u in q["answer"])


def test_measures_on_a_small_key():
    key = {"1": {"answer": ["Art1"]}, "2": {"answer": []}}
    out = correlation.ranking(key, lambda q: {"Art1": 2.0 if q["answer"] else 1.0, "Art3": 0.5})
    assert out["hit"][1] == 1 and out["recall"][3] == 1 and out["tells apart"] == 1
    said = correlation.chosen(key, {"1": ["Art1", "Art3"], "2": []})
    assert (said["precision"], said["recall"], said["said nothing"]) == (0.5, 1.0, [1, 1])
    assert correlation.chosen(key, {"1": None, "2": None})["said nothing"] == [0, 1]
