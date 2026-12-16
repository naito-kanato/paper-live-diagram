# 道具の対応表（どのエージェントでも使えるように）

手順書（SKILL.md と references/）は、特定のエージェントに頼らない**中立の言葉**（【】で囲んだ言葉）で書いてある。
使っているエージェントの列を見て、実際の道具に読み替えてから進める。手順そのもの（取り出す → 見直す → 訳す → 確かめる → HTML → コメントに答える・ライブ）は、どのエージェントでも変えない。

ユーザーが道具の使い方を言ったとき（「別のエージェントは使わない」など）は、そちらをこの表より優先する。

## 道具

| 中立の言葉 | 何をするか | Codex | Claude Code | Antigravity | GitHub Copilot | Gemini CLI |
|---|---|---|---|---|---|---|
| 【質問】 | 選択肢をボタンで示して、ユーザーに1回だけ聞く（最初の、読む人の詳しさ。1問・3択。「その他」の自由記入は道具が付ける） | request_user_input（Plan モードだけ。ふつうのモードは request_user_input_async：答えは次のメッセージで届く） | AskUserQuestion | ask_question | ask_user | 確かめていない |
| 【画像を見る】 | 頁の画像・図の切り抜き・確認用の一覧（jpg）を開いて、目で確かめる | view_image | Read | read_file | view | read_file |
| 【ファイルを書く】【ファイルを直す】 | 新しいファイルを書く／ファイルの中を正確に置き換える | apply_patch | Write／Edit | write_file／edit_file | apply_patch など | write_file／replace |
| 【並行して頼む】 | 別のエージェントに頼む：長い論文の訳を分けて・穴探し・根・コメントへの答え（空の会話から。渡すのはファイルの場所と頼むことだけ） | spawn_agent（`fork_turns: "none"`。終わりは wait_agent） | Agent ツール | invoke_subagent | task | 確かめていない |
| 【知らせを待つ】 | コマンドをバックグラウンドで走らせ、終わったら知らせを受ける（ライブの A） | 無いものとして B | Bash の `run_in_background`（終わると知らせが来る） | 無いものとして B | 無いものとして B | 無いものとして B |
| 【ブラウザで見る】 | 作った HTML を開いて、表示とコンソールのエラーを見る | 道具があれば | ブラウザの拡張・MCP があれば | 組みこみのブラウザ | 道具があれば | 道具があれば |
| （シェル） | コマンドを実行する | exec_command | Bash／PowerShell | run_command | シェルの道具 | run_shell_command |

道具の名前は版で変わることがある。名前が違っても、同じ働きの道具を使う。「無いものとして B」は、知らせが来ることを確かめていないという意味（知らせが来ると分かっている道具なら A でよい）。

**表にない道具、または道具が無いとき：**
- 【質問】：チャットに問いと選択肢を番号つきで並べて（「1〜3 の番号で答えてください」）、答えを待つ
- 【画像を見る】：画像を読めないなら、ユーザーにその画像を見てもらい、気になる所を言ってもらう。見ていない図は「確かめていない」と伝える
- 【ファイルを書く】【ファイルを直す】：ファイルを書く道具を使う。シェルのヒアドキュメントで Python や JSON を流しこまない（引用符・改行・日本語が壊れやすい）
- 【並行して頼む】：分けた範囲を、自分で順に訳す（`ja_1.json`・`ja_2.json` … の分け方はそのまま。`check.py` がまとめる）。穴探し・根も自分でする（根の前に、本文ではなく穴の行だけを読み直す。`guide.py steps 5b`）。コメントへの答えも、回答の担当の依頼文のとおりに自分でする
- 【ブラウザで見る】：ユーザーに開いてもらい、見えたことを言ってもらう
- 【知らせを待つ】：ライブは B（下）

## ライブの2通り

上の表の【知らせを待つ】がある道具は A、無い道具は B。回し方（サーバー・待ち受け・終わり方）は `guide.py live 始める`。

## サンドボックスでの注意

道具によっては、コマンドがサンドボックスの中で動き、次のことが止められることがある。

- **localhost のポートを開く・つなぐ**（`live_server.py`・`live_wait.py`・`python -m http.server`）：「ポート … が使えません」「サーバーが動いていません」が続く
- **画面なしの Edge・Chrome を起動する**（`jsfig_check.py`）：ブラウザが起動しない・すぐ終わる
- **ほかの所へ書く**：ダウンロードフォルダの書き出しを拾う（`comments_read.py`）・窓口のフォルダ（`<ダウンロード>/paper-live-diagram-comments/`）を作って読み書きする（`live_server.py --no-live`・`live_wait.py`・`comments_read.py`・`answers_add.py`）。書き出しが止められたら、ユーザーに作業フォルダの `comments/` に置いてもらう
- **Windows の OCR を呼ぶ**（`extract.py --ocr`。中で Windows PowerShell 5.1 を起動する）：「Windows の OCR も使えません」と出る。サンドボックスの外で `extract.py` を1回走らせれば、結果は `W/ocr.json` に残り、以後はサンドボックスの中でも読み直さずに使える。外で走らせられなければ、`guide.py scan` の「OCR が使えないときだけ」の道へ

止められたら、その道具の決まりで、そのコマンドだけをサンドボックスの外で走らせる（ユーザーの許可を得て）。自作の別の仕組み（別のサーバー・別の描き方）で代えない。

- **Codex**：exec_command に `sandbox_permissions: "require_escalated"` を付けて、ユーザーの許可を得て外で動かす。毎回の許可を省くには、同梱の `assets/codex/paper-live-diagram.rules` を、論文を読むフォルダの `.codex/rules/` に置いてもらう（Codex がそのフォルダを信頼しているときに読む。全部のフォルダで使うなら `~/.codex/rules/`）。スキルを `.agents/skills/paper-live-diagram/` 以外に置いたときは、rules の中のパスを書き換える。`python -m http.server` は rules に入れていない（後ろに `--directory` を足すと、どのフォルダでも出せてしまう）ので、その都度許可を得る
- **ほかの道具**：コマンドの許可リストやサンドボックスの設定で、上のスクリプトだけを許す。`python` だけ、のような広い登録はしない

## 置き場所

スキルは「フォルダの中に SKILL.md」という形（Agent Skills）なので、ツールごとの場所にこのフォルダを `paper-live-diagram` という名前で置く。フォルダ名と SKILL.md の `name` が違うと読み込まれないツールがある。

| ツール | プロジェクトの場所 | 個人の場所 |
|---|---|---|
| Codex | `.agents/skills/paper-live-diagram/` | `~/.agents/skills/paper-live-diagram/` |
| Claude Code | `.claude/skills/paper-live-diagram/` | `~/.claude/skills/paper-live-diagram/` |
| Antigravity | `.agents/skills/paper-live-diagram/` | — |
| GitHub Copilot | `.github/skills/paper-live-diagram/`（VS Code なら `.agents/skills/`・`.claude/skills/` も可） | `~/.copilot/skills/paper-live-diagram/` |
| Gemini CLI | `.gemini/skills/paper-live-diagram/` か `.agents/skills/paper-live-diagram/` | `~/.gemini/skills/`・`~/.agents/skills/` の下 |

答えの図のスクリプト（`W/ans_figs.py`）は、まず作業フォルダの `skill_path.txt`（`next_step.py` が走るたびに、いま使っているスキルの場所を書く）からこのスキルを見つける。作業フォルダがスキルの外（一時フォルダ・別のドライブ）にあっても、手順どおり `next_step.py` を走らせていれば見つかる。無ければ、上のフォルダとホームの `.claude/skills/`・`.agents/skills/`・`.codex/skills/`・`.github/skills/`・`.gemini/skills/`・`.copilot/skills/` の下を探す。
「スキルが見つかりません」と出たら、`python S/scripts/next_step.py W` を走らせてからもう一度。環境変数 `PAPER_LIVE_DIAGRAM_HOME`（スキルのフォルダ）を入れると、それがいちばん先に使われる。
