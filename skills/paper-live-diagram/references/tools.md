# 道具の一覧（scripts・assets・references）

どのファイルが何をするか。今要る節だけを `python S/scripts/guide.py tools <見出しの語>` で読む。
検査の道具は、何を見るか・直し方を自分の出力（とファイル冒頭の説明）に書いてある。✘・⚠・！が出たら、その文を読んで直す。

## 流れを決める道具

| ファイル | いつ使うか |
|---|---|
| `scripts/next_step.py` | 今どこまで済み、次に何をするか（作業フォルダのファイルから決める）。始めるとき・迷ったとき・止まったあと・引き継いだときに最初に。最初に `--start --request <依頼の言語>` で道具の読み替えと最初の【質問】（読む人の詳しさ）を出し、答えで `--level` を足すと設定を書いて「この設定で進めます」の一覧を出す |
| `scripts/guide.py` | 手順書（SKILL.md・references）の、今要る節だけを出す |
| `scripts/eta.py` | 終わりの目安（「〇〇の終わり HH:MM ごろ・渡せる HH:MM ごろ」）。`next_step.py` が作る段のあいだ「次：」の行の終わりに付ける。段ごとの時間の比は、同じ親フォルダの下の渡し終えた作業フォルダの直近10個から毎回出し直し（取り出し・訳は1ページあたり）、この回で終わった段の時間で合わせる。記録は `W/eta_log.jsonl`（`extract.py`・`next_step.py --start`・`build_html.py`・`check_done.py` が書く）。`eta.py W` で使った記録と比を見る |
| `scripts/check_done.py` | 渡す前の確認（設定・HTML が新しいか・訳の検査・事前のコメント・答えの図・まだ答えていないコメント・ライブ・訳さない OCR の論文の通し読みの跡）。✘ が1つでもあれば直してから渡す |

## 作る道具

| ファイル | 役目 |
|---|---|
| `scripts/find_pdf.py` | 論文の PDF の場所が分からないときに、候補を決まった順（今開いているフォルダの直下 → 無ければダウンロードフォルダ）で探し、次の手を出す |
| `scripts/extract.py` | PDF → 頁の画像・ブロック・図の切り抜き。`edits.json` を当てる。`outline.md` に直す所の印（⚠式・⚠字形・⚠OCR・？切れ目）。`--ocr` でスキャンを OCR で読む |
| `scripts/ocr.py` | スキャンの OCR の部品（`extract.py`・`check.py` が使う）：どの OCR で読むか・見開きを左右に分ける・行を座標で並べる・日本語の字の間の空白を落とす・`W/ocr.json`・式と記号の疑いの印・帯の画像 `W/pages_hi/` |
| `scripts/winocr.ps1` | Windows に入っている OCR（Windows.Media.Ocr）で頁の画像を読む（`ocr.py` が Windows PowerShell 5.1 から呼ぶ） |
| `scripts/show.py` | ブロックの原文（と訳）を ID で出す（スキャンは帯の画像の名前も） |
| `scripts/check.py` | 訳の抜け・数字・タグ・長さを原文と突き合わせる。分けて訳した部品（`ja_1.json` …）をまとめる。並べるだけの一覧（止めない）：直す前後の差（`W/edits_diff.md`）と、スキャンを書き起こしたときの OCR の文との突き合わせ |
| `scripts/build_html.py` | HTML を作る（`assets/template.html` に流しこむ。英語の表示は `assets/ui_en.json` で置きかえる。事前のコメントを入れておく） |
| `scripts/lang.py` | 言語の方針の定義：論文の言語・依頼の言語・訳すか・訳のファイル名・HTML の名前・表示の言語・読む人の詳しさ（`guide.py language`） |
| `scripts/precomments.py` | 事前のコメント：穴（`holes.json`）と根（`roots.json`）を確かめ（問いの数が本文の長さで決まる上限の中か（`--cap` で上限を出す）・根の問いがある・場所が本文に当たる）、書き出しと同じ形で `comments/<short>_ai_precomments.json` に入れる |
| `assets/ui_en.json` | ページの表示の英語の対訳（テンプレートと `build_html.py` の日本語の文 → 英語） |
| `scripts/glyphs.py` | 数式の字形の化けを直す・残りを見つける（`extract.py`・`check.py` が使う） |

## 答える道具

| ファイル | 役目 |
|---|---|
| `scripts/comments_read.py` | 届いたコメント（正本の `comments/live.json`・窓口・書き出し）のうち、まだ答えていない分を原文・訳と並べて出す（読む人のコメントが先、事前のコメントは1件ずつ）。`--figs` でこれまでの答えの図の一覧 |
| `scripts/answers_add.py` | 今回の答え（`answers_add.json`）を確かめて `answers.json` に取りこむ。`--fig キー 名前` で、あとから図を足す |
| `scripts/figstyle.py` | 答えに付ける模式図の色・線・文字の決まりと、図を描いて一覧にする `run`（matplotlib） |
| `scripts/jsfig_check.py` | 動かせる図（`ans/名前.js`）を画面なしの Edge・Chrome で描いて確かめ、止まった図と確認用の一覧を作る |
| `assets/jsfig.js` | 動かせる図の描画部品（`build_html.py` が、動かせる図のある HTML にだけ入れる） |
| `assets/ans_figs_start.py` | 答えの図を描くスクリプトのひな形（無ければ `next_step.py` が作業フォルダに `ans_figs.py` の名前で写す） |

## ライブの道具

| ファイル | 役目 |
|---|---|
| `scripts/live_server.py` | ライブ用の小さなサーバー（この PC の中だけ）。HTML を出し、コメントを `comments/live.json` に保存し、答えと図の変わり目をページに知らせる。`--detach` で切り離して起動、`--stop` で止める、`--no-live` で HTML をファイルで書ける形にする（ライブにできないとき。`guide.py live ライブにできないとき`） |
| `scripts/live_wait.py` | まだ答えのないコメントが来るまで待ち、来たら中身を出して終わる（【知らせを待つ】か、`--timeout` を付けて前景でくり返す）。`--off` で「AI が付いている」印を消す |
| `scripts/livelib.py` | ライブで使う小さな部品（ポートの決め方・安全な書きこみ・未回答の数え方） |
| `assets/codex/paper-live-diagram.rules` | Codex で、サンドボックスの外で要るコマンド（ライブのサーバー・待ち受け・画面なしのブラウザ）だけを確認なしで動かす決まり |

## 手順書と雛形

| ファイル | 中身 |
|---|---|
| `references/steps.md` | 作る流れ：置き場所・取り出す・見直す・訳す（訳し方）・確かめる・HTML・渡す |
| `references/language.md` | 言語の方針：訳すか・何語に・ファイルの名前・ページの表示の言語・分かれの表 |
| `references/japanese.md` | 日本語の論文・教科書だけの事情（見分け方・図の呼び方） |
| `references/scan.md` | スキャンの PDF（OCR で読む・印の所の直し方・OCR が使えないときの manual.json・式と図の描き直し） |
| `references/edits.md` | `edits.json` の書き方 |
| `references/answers.md` | コメントへの答え：拾う・読む・書く・取りこむ・伝える |
| `references/answer-forms.md` | 答えの型（テンプレ）9つと、見出し・箇条・囲み・表・数式の記法。答えを書く前に読む |
| `references/figures.md` | 答えの図：いつ描くか・模式図・動かせる図の選び方・見た目の決まり |
| `references/jsfig.md` | 動かせる図（JS）の書き方：つまみ・描く道具・確かめ方 |
| `references/live.md` | ライブ：始める・コメントが来るたび・区切りと終わり方 |
| `references/page.md` | ページの振る舞い（一覧・たたみ式・未読・絞り込み）。テンプレートを直すときに保つ形 |
| `references/agents.md` | 中立の言葉とエージェントごとの道具の対応表・置き場所・サンドボックスでの注意 |
| `assets/briefs/訳の担当.md` | 長い論文を分けて訳すときの、別のエージェントへの依頼文の雛形 |
| `assets/briefs/通し読みの担当.md` | 訳さない長い論文で、本文を一度通して読み、印の付かない読み違いを探す担当への依頼文の雛形 |
| `assets/briefs/穴探しの担当.md` | 事前のコメントの穴（読む人が補わないといけない前提）を探す担当への依頼文の雛形 |
| `assets/briefs/根の担当.md` | 穴の一覧だけを読んで根（多くの穴が通る1つの像）をまとめる担当への依頼文の雛形 |
| `assets/briefs/回答の担当.md` | 渡したあと、コメント（読む人のコメントと事前のコメント）に答えてページに入れる担当への依頼文の雛形 |

## コマンドの書き方

- 作業ディレクトリ（エージェントを開いたフォルダ）に `.venv` があれば、いつもその Python をパスで書く（仮想環境が有効かどうかは確かめない）：Windows は `.venv/Scripts/python S/scripts/<名前>.py …`、Mac・Linux は `.venv/bin/python …`。答えの図のスクリプト（`W/ans_figs.py`）も同じ。`.venv` が無ければ `python` のまま
- `No module named 'fitz'` などと出たら、`.venv` の Python でなく `python` のまま動かした可能性が高い。`.venv` が無く部品が足りなければ、ユーザーに聞いてから、作業ディレクトリに `.venv` を作って入れる（`python -m venv .venv` → `.venv/Scripts/python -m pip install -r S/requirements.txt`。Mac・Linux は `python3 -m venv .venv` と `.venv/bin/python`）

## 必要なもの

Python 3.10 以上と、PyMuPDF・Pillow・matplotlib・numpy（`pip install -r requirements.txt`）。動かせる図を確かめるには Edge か Chrome。スキャンの PDF を OCR で読むときだけ、Tesseract か Windows に入っている OCR（Windows PowerShell 5.1 と、読む言語の OCR の言語パック）。
