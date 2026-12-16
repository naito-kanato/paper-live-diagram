# 見本

## gw150914：重力波の初観測

B. P. Abbott et al., "Observation of Gravitational Waves from a Binary Black Hole Merger", *Phys. Rev. Lett.* **116**, 061102 (2016)（CC BY 3.0）を、このスキルで HTML にしたものです。出典と、元の論文から変えたことは [gw150914/ATTRIBUTION.md](gw150914/ATTRIBUTION.md)。

| 原文 | 日本語訳 |
|---|---|
| ![原文の表示](../docs/screenshot-original.png) | ![日本語訳の表示](../docs/screenshot-translation.png) |
| **土台の問いと略図の答え** | **動かせる図の答え** |
| ![土台の問い #3 と、略図つきの答え](../docs/screenshot-answer-figure.png) | ![土台の問い #2 と、▶ と時間のつまみで動く図の答え](../docs/screenshot-interactive.png) |

### 何が見えるか

- 原文と日本語訳（63 ブロック）を、左上のボタン（か T キー）で切り替える。段落の右の ⇄ で、その段落だけ並べて見られる
- 図1〜4・表I・チャープ質量の式は、PDF から切り抜いて埋め込んである（ネットにつながっていなくても開ける）
- 本文の `[41]`・`[39,46]` を押すと、参考文献（118 件）が小さなウィンドウに出る
- 読む人（物理の学部生くらい。設定の「詳しさ」は多少）がつまずきそうな所に、AI が先に入れた問い（AI の問い）18 件と、その答え（18 件とも「最新の答え」）。このスキルの流れどおりに、1人の AI が読む人のつまずく所（手順書の言葉で「穴」）15 を探し、別の AI が、多くのつまずきが通る土台の問い（手順書の言葉で「根」）3 つにまとめ、ライブで1件ずつ答えた。答えには、略図（matplotlib）9枚と、つまみで動かせる図8つ。論文の外の事実を使った答えには出典が付き、答えの下の閉じた折りたたみに出る
  - 土台の問い：#1 検出器は波の何を測るか（動かせる図：腕の伸び縮みと符号つきのひずみ、距離のつまみ）・#2 周波数が上がる波形に何が写っているか（動かせる図：▶ で公転が縮み、周波数が上がる）・#3 「本物だ」と言える確かさは何と比べるか（略図：時刻をずらして背景を作る）
  - そのほかの問い：#4〜#18（距離と赤方偏移の出し方・直接と間接の検出・H1 を反転する理由・150 Hz と 250 Hz・チャープ質量・全質量の下限・公転の2倍の周波数・合体の周波数・減衰振動・雑音の単位 Hz^-1/2・感度の3乗・22 500 年と 4.6σ・背景の4つの事象・無次元スピン・赤方偏移と質量）。土台の問いの答えを番号で引いて、同じ言葉で答えている
- つまずく所（穴）と土台の問い（根）の記録は `_paper_work/holes.json`・`roots.json`、設定は `_paper_work/settings.json`

### 開き方

`gw150914/Abbott2016_GW150914_原文と日本語訳.html` を、ダウンロードしてブラウザで開きます（1ファイルで完結。2.5 MB）。
AI の問いと答えは HTML に入れてあり、開くと一覧に出ます。ファイルで開いたページは読むだけです。コメントを書いてみるときは、リポジトリのいちばん上のフォルダで `python tools/try_sample.py` を走らせます（見本を一時のフォルダに写してライブで開くので、ここの見本は書き換えません。止めるときは Ctrl+C）。

### 作り直し方

リポジトリのいちばん上のフォルダで：

```bash
# 取り出し済みの物（_paper_work/）から HTML だけを作る（PDF は要らない。AI の問いは comments/ から自動で入る）
python skills/paper-live-diagram/scripts/check.py examples/gw150914/_paper_work
python skills/paper-live-diagram/scripts/build_html.py examples/gw150914/_paper_work examples/gw150914/Abbott2016_GW150914_原文と日本語訳.html
```

PDF から取り出し直すときは、DOI の頁から PDF を入手して `examples/gw150914/Abbott2016_PRL116_061102.pdf` に置き、先に次を走らせます（`edits.json` の直しが当たり、`paper.json`・`figs/`・`outline.md` ができ直す。頁の画像 `pages/` もできるが、リポジトリには入れない）。

```bash
python skills/paper-live-diagram/scripts/extract.py examples/gw150914/Abbott2016_PRL116_061102.pdf examples/gw150914/_paper_work
```

答えの図を描き直すとき：

```bash
python examples/gw150914/_paper_work/ans_figs.py            # 略図（ans/*.png）。スキルは、このリポジトリの skills/paper-live-diagram/ から見つける
python skills/paper-live-diagram/scripts/jsfig_check.py examples/gw150914/_paper_work # 動かせる図（ans/*.js）を画面なしの Edge・Chrome で確かめ、止まった図を作り直す
```

README の画像（`docs/screenshot-*.png`、1600×1000、256 色の PNG）は、撮るスクリプトがありません。テンプレートや見本を直して HTML を作り直したら、ブラウザで開き、原文・日本語訳（どちらも II. 観測の頭、一覧は閉じる）・#3 の答え（略図）・#2 の答え（動かせる図）を出した画面を撮って、同じ名前・同じ大きさで置きかえます。

`_paper_work/` の中身：

| ファイル | 中身 |
|---|---|
| `edits.json` | 取り出した結果への直し（書誌・消すブロック・段落のつなぎ・式の画像・表の範囲・根号などの直し） |
| `paper.json`・`outline.md` | 取り出して直した本文と図の一覧（`extract.py` が作る） |
| `figs/` | 図と式の切り抜き（`extract.py` が作る。PDF がなくても HTML を作れるよう、リポジトリに置いてある） |
| `glossary.md`・`ja.json` | 用語集と日本語訳 |
| `settings.json` | 設定（依頼の言語・読む人の詳しさ・渡し方。`next_step.py --start` が書く） |
| `holes.json`・`roots.json` | 穴探しの担当が書いた穴と、根の担当がまとめた根（`precomments.py` が AI の問いにする） |
| `comments/` | AI の問い（`<short>_ai_precomments.json`。`precomments.py` が書き、`build_html.py` が HTML に入れる） |
| `answers.json`・`answers_log.json` | 答えと、答えを足した時刻の記録（「最新の答え」の絞り込みに使う） |
| `ans/`・`ans_figs.py` | 答えの図（略図の PNG、動かせる図の JS と止まった図）と、略図を描くスクリプト |
