# -*- coding: utf-8 -*-
"""答えの図：ans_figs_start.py のスキルの探し方（上のフォルダ・環境変数・ホーム）と、
動かせる図の確かめ（jsfig_check.py。Edge も Chrome もなければ飛ばす）"""
import re
import shutil
import sys

import pytest

from conftest import ASSETS, SCRIPTS, SKILL, run


def fake_skill(base, name, kind=".claude"):
    """<base>/<kind>/skills/<name>/scripts に figstyle.py だけを置いた、試しのスキル"""
    d = base / kind / "skills" / name / "scripts"
    d.mkdir(parents=True)
    shutil.copy(SCRIPTS / "figstyle.py", d / "figstyle.py")
    return d


def run_ans_figs(work, home, env_home=""):
    """作業フォルダに ans_figs.py を写して走らせ、読みこんだ figstyle.py の場所を返す"""
    work.mkdir(parents=True, exist_ok=True)
    src = (ASSETS / "ans_figs_start.py").read_text(encoding="utf-8")
    src += '\nprint("FIGSTYLE=" + sys.modules["figstyle"].__file__)\n'
    (work / "ans_figs.py").write_text(src, encoding="utf-8")
    env = {"HOME": str(home), "USERPROFILE": str(home), "PAPER_LIVE_DIAGRAM_HOME": env_home}
    r = run(work / "ans_figs.py", env=env, cwd=work, check=False, timeout=240)
    m = re.search(r"FIGSTYLE=(.+)", r.out)
    return r, (m.group(1).strip() if m else None)


@pytest.fixture
def home(tmp_path):
    h = tmp_path / "home"
    h.mkdir()
    return h


def same(a, b):
    from pathlib import Path
    return Path(a).resolve() == Path(b).resolve()


def test_finds_skill_above_work(tmp_path, home):
    proj = tmp_path / "proj"
    d = fake_skill(proj, "paper-live-diagram")
    r, used = run_ans_figs(proj / "papers" / "x" / "_paper_work", home)
    assert r.returncode == 0, r.out + r.err
    assert same(used, d / "figstyle.py")
    assert (proj / "papers" / "x" / "_paper_work" / "ans" / "example.png").exists()


def test_finds_agents_skills_in_home(tmp_path, home):
    d = fake_skill(home, "paper-live-diagram", kind=".agents")
    r, used = run_ans_figs(tmp_path / "elsewhere" / "w", home)
    assert r.returncode == 0, r.out + r.err
    assert same(used, d / "figstyle.py")


def test_finds_github_and_gemini_skills(tmp_path, home):
    d = fake_skill(tmp_path / "proj", "paper-live-diagram", kind=".github")
    r, used = run_ans_figs(tmp_path / "proj" / "w", home)
    assert r.returncode == 0, r.out + r.err
    assert same(used, d / "figstyle.py")
    d2 = fake_skill(home, "paper-live-diagram", kind=".gemini")
    r, used = run_ans_figs(tmp_path / "elsewhere" / "w", home)
    assert r.returncode == 0, r.out + r.err
    assert same(used, d2 / "figstyle.py")


def test_finds_skill_folder_itself(tmp_path, home):
    """作業フォルダがスキルのフォルダの中にある（リポジトリの見本 examples/）"""
    skill = tmp_path / "paper-live-diagram"
    (skill / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPTS / "figstyle.py", skill / "scripts" / "figstyle.py")
    (skill / "SKILL.md").write_text("---\nname: paper-live-diagram\n---\n", encoding="utf-8")
    r, used = run_ans_figs(skill / "examples" / "x" / "_paper_work", home)
    assert r.returncode == 0, r.out + r.err
    assert same(used, skill / "scripts" / "figstyle.py")


def test_finds_skill_in_repo_layout(tmp_path, home):
    """リポジトリの形（<リポジトリ>/skills/<名前>/ と、見本 <リポジトリ>/examples/x/_paper_work）でも見つける"""
    repo = tmp_path / "repo"
    skill = repo / "skills" / "paper-live-diagram"
    (skill / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPTS / "figstyle.py", skill / "scripts" / "figstyle.py")
    (skill / "SKILL.md").write_text("---\nname: paper-live-diagram\n---\n", encoding="utf-8")
    r, used = run_ans_figs(repo / "examples" / "x" / "_paper_work", home)
    assert r.returncode == 0, r.out + r.err
    assert same(used, skill / "scripts" / "figstyle.py")


def test_env_var_wins(tmp_path, home):
    fake_skill(tmp_path / "proj", "paper-live-diagram")
    other = tmp_path / "anywhere" / "my-skill"
    (other / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPTS / "figstyle.py", other / "scripts" / "figstyle.py")
    r, used = run_ans_figs(tmp_path / "proj" / "w", home, env_home=str(other))
    assert r.returncode == 0, r.out + r.err
    assert same(used, other / "scripts" / "figstyle.py")


def test_finds_skill_written_in_work_folder(tmp_path, home):
    """作業フォルダがスキルの外（一時フォルダなど）にあっても、作業フォルダの skill_path.txt（next_step.py が書く）から見つける。
    上のフォルダにあるスキルより先に使う（いま使っているスキルの場所なので）"""
    fake_skill(tmp_path / "proj", "paper-live-diagram")
    skill = tmp_path / "somewhere" / "paper-live-diagram"
    (skill / "scripts").mkdir(parents=True)
    shutil.copy(SCRIPTS / "figstyle.py", skill / "scripts" / "figstyle.py")
    work = tmp_path / "proj" / "w"
    work.mkdir(parents=True)
    (work / "skill_path.txt").write_text(str(skill) + "\n", encoding="utf-8")
    r, used = run_ans_figs(work, home)
    assert r.returncode == 0, r.out + r.err
    assert same(used, skill / "scripts" / "figstyle.py")
    # 書いてある場所に無ければ（別の PC に同期した など）、ほかの探し方に戻る
    (work / "skill_path.txt").write_text(str(tmp_path / "gone") + "\n", encoding="utf-8")
    r, used = run_ans_figs(work, home)
    assert r.returncode == 0 and same(used, tmp_path / "proj" / ".claude" / "skills" / "paper-live-diagram" / "scripts" / "figstyle.py")


def test_next_step_writes_skill_path(tmp_path):
    """next_step.py が、作業フォルダにこのスキルの場所を書く（名前は ans_figs_start.py と同じ）。無い作業フォルダは作らない"""
    work = tmp_path / "w"
    work.mkdir()
    r = run("next_step.py", work, "--no-live")
    assert (work / "skill_path.txt").read_text(encoding="utf-8").strip() == str(SKILL.resolve())
    assert "skill_path.txt に書きました" in r.out
    assert "skill_path.txt に書きました" not in run("next_step.py", work, "--no-live").out      # 同じなら書かない
    run("next_step.py", tmp_path / "none", "--no-live", check=False)
    assert not (tmp_path / "none").exists()
    sys.path.insert(0, str(SCRIPTS))
    import livelib
    assert 'SKILL_FILE = "%s"' % livelib.SKILL_FILE in (ASSETS / "ans_figs_start.py").read_text(encoding="utf-8")


def test_not_found_message(tmp_path, home):
    # 上のフォルダに本物のスキルが置かれている PC でも試せるよう、見つからないときだけを確かめる
    r, used = run_ans_figs(tmp_path / "lonely" / "w", home)
    if used:
        pytest.skip("この PC では、一時フォルダの上にスキルが置かれている: %s" % used)
    assert r.returncode != 0 and "PAPER_LIVE_DIAGRAM_HOME" in r.err


# ---------------------------------------------------------------- 動かせる図

def browsers():
    sys.path.insert(0, str(SCRIPTS))
    import jsfig_check
    return jsfig_check.find_browsers()


@pytest.mark.skipif(not browsers(), reason="Edge も Chrome も見つからない")
def test_jsfig_example_from_reference(tmp_path):
    """references/jsfig.md の例の図が、そのまま描けて、⚠ が出ない"""
    md = (SKILL / "references" / "jsfig.md").read_text(encoding="utf-8")
    js = re.search(r"```js\n(.*?)```", md, re.S).group(1)
    name = re.search(r"PF\.reg\('([^']+)'", js).group(1)
    ans = tmp_path / "w" / "ans"
    ans.mkdir(parents=True)
    (ans / (name + ".js")).write_text(js, encoding="utf-8")
    r = run("jsfig_check.py", tmp_path / "w", name, check=False, timeout=240)
    assert r.returncode == 0, r.out + r.err
    assert "⚠" not in r.out, r.out
    assert (ans / (name + ".png")).exists() and (ans / ("_js_%s.jpg" % name)).exists()


@pytest.mark.skipif(not browsers(), reason="Edge も Chrome も見つからない")
def test_jsfig_reports_errors(tmp_path):
    ans = tmp_path / "w" / "ans"
    ans.mkdir(parents=True)
    (ans / "broken.js").write_text("PF.reg('broken',{w:4,h:3,params:[],draw(g,p){ g.plot([0,1],[0,NaN]); undefinedCall(); }});",
                                   encoding="utf-8")
    r = run("jsfig_check.py", tmp_path / "w", "broken", check=False, timeout=240)
    assert r.returncode == 1 and "✘" in r.out


def test_figure_style_same_in_python_and_js():
    """色と線の太さは、模式図（figstyle.py）と動かせる図（assets/jsfig.js）に1組ずつある。そろっていることを見張る"""
    sys.path.insert(0, str(SCRIPTS))
    import figstyle
    js = (ASSETS / "jsfig.js").read_text(encoding="utf-8")

    def obj(name):
        body = re.search(r"var %s=\{(.*?)\}" % name, js, re.S).group(1)
        return dict(re.findall(r"(\w+):'?([^,'\s]+)'?", body))

    def py(cls):
        return {k: v for k, v in vars(cls).items() if not k.startswith("_")}
    assert obj("COL") == py(figstyle.COL)
    assert {k: float(v) for k, v in obj("LW").items()} == py(figstyle.LW)
