"""ACQ-04 : régulateur PID avec zone morte, sortie bornée, anti-emballement."""

import pytest

from acquisition.errors import ConfigError
from acquisition.pid import Pid, PidConfig


def _pid(**kw) -> Pid:
    base = dict(kp=1.0, ki=0.0, kd=0.0, dead_zone=0.0, output_limit=1.0, integral_limit=1.0)
    base.update(kw)
    return Pid(PidConfig(**base))


def test_proportionnel_pur():
    assert _pid(kp=0.5).update(0.4, dt=0.1) == pytest.approx(0.2)


def test_erreur_negative_donne_sortie_negative():
    assert _pid(kp=0.5).update(-0.4, dt=0.1) == pytest.approx(-0.2)


def test_zone_morte_donne_sortie_nulle():
    assert _pid(dead_zone=0.1).update(0.05, dt=0.1) == 0.0


def test_zone_morte_remet_l_integrale_a_zero():
    pid = _pid(kp=0.0, ki=1.0, dead_zone=0.1)
    pid.update(0.5, dt=0.1)
    pid.update(0.0, dt=0.1)
    assert pid.update(0.2, dt=0.1) == pytest.approx(0.02)


def test_sortie_bornee():
    assert _pid(kp=10.0, output_limit=0.7).update(1.0, dt=0.1) == pytest.approx(0.7)
    assert _pid(kp=10.0, output_limit=0.7).update(-1.0, dt=0.1) == pytest.approx(-0.7)


def test_integrale_bornee_anti_emballement():
    pid = _pid(kp=0.0, ki=1.0, integral_limit=0.3, output_limit=10.0)
    for _ in range(100):
        sortie = pid.update(1.0, dt=0.1)
    assert sortie == pytest.approx(0.3)


def test_derivee_freine_le_changement_d_erreur():
    pid = _pid(kp=0.0, kd=0.1, output_limit=10.0)
    pid.update(0.1, dt=0.1)
    assert pid.update(0.6, dt=0.1) == pytest.approx(0.5)


def test_reset_efface_la_memoire():
    pid = _pid(kp=0.0, ki=1.0)
    pid.update(1.0, dt=0.1)
    pid.reset()
    assert pid.update(1.0, dt=0.1) == pytest.approx(0.1)


@pytest.mark.parametrize("dt", [0, -0.1, float("nan")])
def test_dt_invalide_refuse(dt):
    with pytest.raises(ValueError):
        _pid().update(0.1, dt=dt)


def test_configuration_invalide_refusee():
    with pytest.raises(ConfigError):
        PidConfig(kp=1, ki=0, kd=0, dead_zone=-1, output_limit=1, integral_limit=1)
    with pytest.raises(ConfigError):
        PidConfig(kp=1, ki=0, kd=0, dead_zone=0, output_limit=0, integral_limit=1)
