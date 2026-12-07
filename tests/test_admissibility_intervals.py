import math

from ddi.evalh import admissibility_intervals as A


def test_wald_and_wilson_known_values():
    assert A.naive_lower(.8, 100) == 0.8 - 1.96 * math.sqrt(.8 * .2 / 100)
    assert abs(A.wilson_lower(.8, 100) - 0.7112) < 1e-3      # standard Wilson 95% lower bound for 80/100
    assert A.wilson_lower(1.0, 10) < 1.0 and A.naive_lower(1.0, 10) == 1.0   # Wald degenerates at p = 1


def test_pass_rule_uses_every_condition():
    assert A.passes(20, .8, .7, .1, True)
    assert not A.passes(14, .8, .7, .1, True)      # too few emitted
    assert not A.passes(20, .74, .7, .1, True)     # precision floor
    assert not A.passes(20, .8, .64, .1, True)     # interval bound
    assert not A.passes(20, .8, .7, 0.0, True)     # AP gain
    assert not A.passes(20, .8, .7, .1, False)     # no threshold
