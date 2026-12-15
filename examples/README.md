# 見本

## gw150914：重力波の初観測

B. P. Abbott et al., "Observation of Gravitational Waves from a Binary Black Hole Merger", *Phys. Rev. Lett.* **116**, 061102 (2016)（CC BY 3.0）を、このスキルで HTML にしたものです。出典と、元の論文から変えたことは [gw150914/ATTRIBUTION.md](gw150914/ATTRIBUTION.md)。

| 原文 | 日本語訳 |
|---|---|
| ![原文の表示](../docs/screenshot-original.png) | ![日本語訳の表示](../docs/screenshot-translation.png) |
| **コメントと答えの図** | **動かせる図の答え** |
| ![図4の一部へのコメントと、略図つきの答え](../docs/screenshot-answer-figure.png) | ![つまみで動かせる図と、組んだ式の答え](../docs/screenshot-interactive.png) |

### 何が見えるか

- 原文と日本語訳（63 ブロック）を、左上のボタン（か T キー）で切り替える。段落の右の ⇄ で、その段落だけ並べて見られる
- 図1〜4・表I・チャープ質量の式は、PDF から切り抜いて埋め込んである（ネットにつながっていなくても開ける）
- 本文の `[41]`・`[39,46]` を押すと、参考文献（118 件）が小窓に出る
- コメント5件と追加のコメント1件に、答えが付いている（6件とも「今回の回答」）。答えには、略図（matplotlib）3枚と、つまみで動かせる図3つ
  - #1 チャープ質量とは（動かせる図：m1・m2 を変えると周波数の曲線が変わる）
  - #2 2台の到達時刻の差がなぜ大事か（略図：斜めに来る波面）
  - #3 5.1σ の意味（動かせる図：σ と、雑音だけで出る確率）
  - #4 合体に近づくと周波数が上がる理由（動かせる図：▶ で時間が進む）
  - #5 図4右の読み方（図の範囲へのコメント。略図：背景の階段と GW150914）と、#5-1 背景の線が 1 より小さい所まで下がる理由（略図：時刻をずらして背景を作る）

### 開き方

`gw150914/Abbott2016_GW150914_原文と日本語訳.html` を、ダウンロードしてブラウザで開きます（1ファイルで完結。1.4 MB）。
コメントは HTML に入れてあり、はじめて開いたときに一覧に出ます。開いたあとで足したり消したりしたコメントは、そのブラウザに保存され、以後はそちらが出ます。

### 作り直し方

リポジトリのいちばん上のフォルダで：

```bash
# 取り出し済みの物（_paper_work/）から HTML だけを作る（PDF は要らない）
python scripts/check.py examples/gw150914/_paper_work
python scripts/build_html.py examples/gw150914/_paper_work examples/gw150914/Abbott2016_GW150914_原文と日本語訳.html --comments examples/gw150914/_paper_work/comments/Abbott2016_GW150914_コメント.json
```

PDF から取り出し直すときは、DOI の頁から PDF を入手して `examples/gw150914/Abbott2016_PRL116_061102.pdf` に置き、先に次を走らせます（`edits.json` の直しが当たり、`paper.json`・`figs/`・`outline.md` ができ直す。頁の画像 `pages/` もできるが、リポジトリには入れない）。

```bash
python scripts/extract.py examples/gw150914/Abbott2016_PRL116_061102.pdf examples/gw150914/_paper_work
```

答えの図を描き直すとき：

```bash
python examples/gw150914/_paper_work/ans_figs.py            # 略図（ans/*.png）。スキルは、このリポジトリの SKILL.md から見つける
python scripts/jsfig_check.py examples/gw150914/_paper_work # 動かせる図（ans/*.js）を画面なしの Edge・Chrome で確かめ、止まった図を作り直す
```

README の画像（`docs/screenshot-*.png`、1600×1000）は、撮るスクリプトがありません。テンプレートや見本を直して HTML を作り直したら、ブラウザで開き、原文・日本語訳・#5 の答え（図4を囲んだコメント）・#1 の答え（動かせる図）を出した画面を撮って、同じ名前・同じ大きさで置きかえます。

`_paper_work/` の中身：

| ファイル | 中身 |
|---|---|
| `edits.json` | 取り出した結果への直し（書誌・消すブロック・段落のつなぎ・式の画像・表の範囲・根号などの直し） |
| `paper.json`・`outline.md` | 取り出して直した本文と図の一覧（`extract.py` が作る） |
| `figs/` | 図と式の切り抜き（`extract.py` が作る。PDF がなくても HTML を作れるよう、リポジトリに置いてある） |
| `glossary.md`・`ja.json` | 用語集と日本語訳 |
| `comments/` | 見本のコメント（HTML の「書き出し」と同じ形） |
| `answers.json`・`answers_log.json` | 答えと、答えを足した時刻の記録（「今回の回答」の絞り込みに使う） |
| `ans/`・`ans_figs.py` | 答えの図（略図の PNG、動かせる図の JS と止まった図）と、略図を描くスクリプト |
