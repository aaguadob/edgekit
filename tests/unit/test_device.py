import fixtures as fx

from edgekit.device import UNKNOWN, detect


def test_orin_nano_jp62_is_parsed_and_supported() -> None:
    s = detect(fx.jp62_orin_nano())
    assert s.device == "Jetson Orin Nano"
    assert s.device_family == "orin"
    assert s.supported is True
    assert (s.l4t, s.jetpack) == ("36.4.3", "6.2")
    assert (s.cuda, s.tensorrt, s.python) == ("12.6", "10.3", "3.10")


def test_xavier_is_detected_but_unsupported() -> None:
    s = detect(fx.unsupported_device())
    assert s.device == "Jetson AGX Xavier"
    assert s.device_family == "xavier"
    assert s.supported is False


def test_orin_on_older_l4t_is_unsupported() -> None:
    p = fx.with_files(fx.healthy(), tegra=fx.TEGRA_JP5)
    assert detect(p).supported is False


def test_missing_model_file_means_not_a_jetson() -> None:
    s = detect(fx.with_files(fx.healthy(), model=None, tegra=None))
    assert s.device == UNKNOWN and s.device_family == UNKNOWN
    assert s.supported is False
    assert s.l4t == UNKNOWN and s.jetpack == UNKNOWN


def test_unmapped_l4t_revision_is_unknown_jetpack_but_still_supported() -> None:
    s = detect(fx.with_files(fx.healthy(), tegra=fx.TEGRA_UNMAPPED))
    assert s.l4t == "36.9.9"
    assert s.jetpack == UNKNOWN
    assert s.supported is True


def test_unreadable_versions_become_unknown_strings() -> None:
    p = fx.with_files(fx.healthy(), cuda=None)
    p = fx.with_commands(p, dpkg=fx.CmdResult(1))
    s = detect(p)
    assert s.cuda == UNKNOWN and s.tensorrt == UNKNOWN
