import json

import pytest

from commbench.ptu.jobs import CommandJob, Step
from commbench.ptu.params import BY_KEY, PARAMS, WRITABLE, parse_reply
from commbench.ptu.profile import Profile


def test_send_order_is_safe():
    keys = [p.key for p in WRITABLE]
    assert keys.index("PU") < keys.index("PS") and keys.index("TU") < keys.index("TS")
    for k in ("PNU", "PXU", "TNU", "TXU"):
        assert keys.index(k) < keys.index("L")          # valores antes de ligar LU


@pytest.mark.parametrize("key,reply,expected", [
    ("PS", "* Target Pan speed is 1667", 1667),
    ("PS", "* 1667", 1667),
    ("PNU", "* Minimum Pan position is -14000", -14000),
    ("L", "* Limit mode is user", "U"),
    ("L", "* Limit mode is disabled", "D"),      # "disabled" contém "abled": não pode virar E
    ("E", "* Echo is disabled", "D"),
    ("E", "* Echo is enabled", "E"),
    ("F", "* Feedback mode is terse", "T"),
    ("C", "* Control mode is velocity", "V"),
    ("PH", "* Pan hold power is low", "L"),
    ("PM", "* Tilt move power is regular", "R"),
    ("PR", "* Pan resolution per position is 43.2", 43.2),
])
def test_parse_reply(key, reply, expected):
    assert parse_reply(BY_KEY[key], reply) == expected


def test_unknown_mode_text_is_not_guessed():
    assert parse_reply(BY_KEY["L"], "* algo inesperado") is None


def test_profile_roundtrip_and_commands(tmp_path):
    p = Profile(name="Bancada 2", description="teste")
    p.values = {"PS": 1000, "PU": 2000, "L": "U", "PNU": -5000, "PH": "L"}
    p.resolution = {"pan": 43.2, "tilt": 43.2}
    f = tmp_path / "bancada.ptcfg"
    p.save(f)
    q = Profile.load(f)
    assert (q.name, q.values, q.resolution) == ("Bancada 2", p.values, p.resolution)
    assert q.commands() == ["PU2000", "PS1000", "PNU-5000", "LU", "PHL"]
    data = json.loads(f.read_text(encoding="utf-8"))
    assert data["format"] == "pan-tilt-config" and "send_sequences" in data


def test_profile_edit_and_save_again(tmp_path):
    f = tmp_path / "a.ptcfg"
    Profile(values={"PS": 100}).save(f)
    q = Profile.load(f)
    q.values["PS"] = 250
    q.values["TS"] = 300
    q.save(f)
    assert Profile.load(f).values == {"PS": 250, "TS": 300}


def test_profile_rejects_other_files(tmp_path):
    f = tmp_path / "x.ptcfg"
    f.write_text('{"format": "outra-coisa"}', encoding="utf-8")
    with pytest.raises(ValueError):
        Profile.load(f)


def test_readonly_params_never_saved_or_sent():
    p = Profile(values={"PN": 1, "PS": 5})
    assert p.commands() == ["PS5"]
    assert "PN" not in json.loads(p.to_json())["parameters"]


def test_job_sends_one_at_a_time_and_times_out():
    sent, got = [], []
    job = CommandJob([Step("PS", got.append), Step("TS", got.append)], send=sent.append, timeout_s=0.5)
    job.poll(0.0)
    assert sent == ["PS"]
    job.poll(0.1)
    assert sent == ["PS"]                          # não manda o próximo antes da resposta
    assert job.reply("PS", "* 100")
    job.poll(0.2)
    assert sent == ["PS", "TS"]
    job.poll(1.0)                                  # TS sem resposta
    assert job.done and job.timeouts == 1 and got == ["* 100", None]


def test_job_records_errors():
    job = CommandJob([Step("PS99999999")], send=lambda c: None)
    job.poll(0.0)
    job.reply("PS99999999", "! Maximum allowable Pan speed is 5000")
    assert job.done and job.errors


def test_all_params_have_unique_keys():
    assert len({p.key for p in PARAMS}) == len(PARAMS)
