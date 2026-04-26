from cube import scramble


def test_scramble_deterministic_with_seed():
    s1, seq1 = scramble(seed=123, length=20)
    s2, seq2 = scramble(seed=123, length=20)
    assert seq1 == seq2
    assert s1.facelet == s2.facelet
