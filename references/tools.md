# 道具の一覧（scripts・assets・references）

どのファイルが何をするか。今要る節だけを `python S/scripts/guide.py tools <見出しの語>` で読む。
検査の道具は、何を見るか・直し方を自分の出力（とファイル冒頭の説明）に書いてある。✘・⚠・！が出たら、その文を読んで直す。

## 流れを決める道具

| ファイル | いつ使うか |
|---|---|
| `scripts/next_step.py` | 今どこまで済み、次に何をするか（作業フォルダのファイルから決める）。始めるとき・迷ったとき・止まったあと・引き継いだときに最初に |
| `scripts/guide.py` | 手順書（SKILL.md・references）の、今要る節だけを出す |
| `scripts/check_done.py` | 渡す前の確認（HTML が新しいか・訳の検査・答えの図・まだ答えていないコメント・ライブ）。✘ が1つでもあれば直してから渡す |

## 作る道具

| ファイル | 役目 |
|---|---|
| `scripts/extract.py` | PDF → 頁の画像・ブロック・図の切り抜き。`edits.json` を当てる |
| `scripts/show.py` | ブロックの原文（と訳）を ID で出す |
| `scripts/check.py` | 訳の抜け・数字・タグ・長さを原文と突き合わせる。`ja_*.json` をまとめる |
| `scripts/build_html.py` | HTML を作る（`assets/template.html` に流しこむ） |
| `scripts/lang.py` | 論文の言語を決める（`meta.lang`、なければ本文の字から）。日本語なら訳なしの作りになる |
| `scripts/glyphs.py` | 数式の字形の化けを直す・残りを見つける（`extract.py`・`check.py` が使う） |

## 答える道具

| ファイル | 役目 |
|---|---|
| `scripts/comments_read.py` | 書き出したコメントのうち、まだ答えていない分を原文・訳と並べて出す。`--figs` でこれまでの答えの図の一覧 |
| `scripts/answers_add.py` | 今回の答え（`answers_add.json`）を確かめて `answers.json` に取りこむ。`--fig キー 名前` で、あとから図を足す |
| `scripts/figstyle.py` | 答えに付ける模式図の色・線・文字の決まりと、図を描いて一覧にする `run`（matplotlib） |
| `scripts/jsfig_check.py` | 動かせる図（`ans/名前.js`）を画面なしの Edge・Chrome で描いて確かめ、止まった図と確認用の一覧を作る |
| `assets/jsfig.js` | 動かせる図の描画部品（`build_html.py` が、動かせる図のある HTML にだけ入れる） |
| `assets/ans_figs_start.py` | 答えの図を描くスクリプトのひな形（作業フォルダに `ans_figs.py` の名前で写す） |

## ライブの道具

| ファイル | 役目 |
|---|---|
| `scripts/live_server.py` | ライブ用の小さなサーバー（この PC の中だけ）。HTML を出し、コメントを `comments/live.json` に保存し、答えと図の変わり目をページに知らせる。`--detach` で切り離して起動、`--stop` で止める |
| `scripts/live_wait.py` | まだ答えのないコメントが来るまで待ち、来たら中身を出して終わる（【知らせを待つ】か、`--timeout` を付けて前景でくり返す）。`--off` で「AI が付いている」印を消す |
| `scripts/livelib.py` | ライブで使う小さな部品（ポートの決め方・安全な書きこみ・未回答の数え方） |
| `assets/codex/paper-live-diagram.rules` | Codex で、サンドボックスの外で要るコマンド（ライブのサーバー・待ち受け・画面なしのブラウザ）だけを確認なしで動かす決まり |

## 手順書と雛形

| ファイル | 中身 |
|---|---|
| `references/steps.md` | 作る流れ：置き場所・取り出す・見直す・訳す（訳し方）・確かめる・HTML・渡す |
| `references/japanese.md` | 日本語の論文・教科書（訳なし） |
| `references/scan.md` | スキャンの PDF（OCR・manual.json・式と図の描き直し） |
| `references/edits.md` | `edits.json` の書き方 |
| `references/answers.md` | コメントへの答え：拾う・読む・書く・取りこむ・伝える |
| `references/answer-forms.md` | 答えの型（テンプレ）9つと、見出し・箇条・囲み・表・数式の記法。答えを書く前に読む |
| `references/figures.md` | 答えの図：いつ描くか・模式図・動かせる図の選び方・見た目の決まり |
| `references/jsfig.md` | 動かせる図（JS）の書き方：つまみ・描く道具・確かめ方 |
| `references/live.md` | ライブ：始める・コメントが来るたび・区切りと終わり方 |
| `references/page.md` | ページの振る舞い（一覧・たたみ式・未読・絞り込み）。テンプレートを直すときに保つ形 |
| `references/agents.md` | 中立の言葉とエージェントごとの道具の対応表・置き場所・サンドボックスでの注意 |
| `assets/briefs/訳の担当.md` | 長い論文を分けて訳すときの、別のエージェントへの依頼文の雛形 |

## 必要なもの

Python 3.10 以上と、PyMuPDF・Pillow・matplotlib・numpy（`pip install -r requirements.txt`）。動かせる図を確かめるには Edge か Chrome。スキャンの PDF を OCR で読むときだけ Tesseract。
