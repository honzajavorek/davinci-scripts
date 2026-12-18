import os

from davinci_scripts.install import install


def make_repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / "resolve" / "Utility").mkdir(parents=True)
    return repo


def test_install_creates_link(tmp_path):
    repo = make_repo(tmp_path)
    scripts = tmp_path / "Scripts"

    link = install(repo, scripts)

    assert link == scripts / "Utility" / "davinci-scripts"
    assert link.is_symlink()
    assert os.readlink(link) == str(repo / "resolve" / "Utility")


def test_install_is_idempotent(tmp_path):
    repo = make_repo(tmp_path)
    scripts = tmp_path / "Scripts"

    first = install(repo, scripts)
    second = install(repo, scripts)

    assert second == first
    assert os.readlink(second) == str(repo / "resolve" / "Utility")
    assert sorted(p.name for p in (scripts / "Utility").iterdir()) == [
        "davinci-scripts"
    ]


def test_install_refuses_foreign_file(tmp_path):
    repo = make_repo(tmp_path)
    scripts = tmp_path / "Scripts"
    (scripts / "Utility").mkdir(parents=True)
    foreign = scripts / "Utility" / "davinci-scripts"
    foreign.write_text("mine")

    try:
        install(repo, scripts)
    except FileExistsError:
        pass
    else:
        raise AssertionError("expected FileExistsError")

    assert not foreign.is_symlink()
    assert foreign.read_text() == "mine"


def test_install_refuses_link_to_another_folder(tmp_path):
    repo = make_repo(tmp_path)
    scripts = tmp_path / "Scripts"
    (scripts / "Utility").mkdir(parents=True)
    other = tmp_path / "other-checkout"
    other.mkdir()
    link = scripts / "Utility" / "davinci-scripts"
    link.symlink_to(other)

    try:
        install(repo, scripts)
    except FileExistsError:
        pass
    else:
        raise AssertionError("expected FileExistsError")

    assert os.readlink(link) == str(other)
