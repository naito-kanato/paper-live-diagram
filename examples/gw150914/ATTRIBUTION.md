# この見本の出典

`Abbott2016_GW150914_原文と日本語訳.html` は、次の論文の PDF から本文・図・表を取り出して並べ直し、日本語訳と、見本のコメントへの答え（略図つき）を加えたものです。

- B. P. Abbott et al. (LIGO Scientific Collaboration and Virgo Collaboration),
  "Observation of Gravitational Waves from a Binary Black Hole Merger",
  *Physical Review Letters* **116**, 061102 (2016). DOI: [10.1103/PhysRevLett.116.061102](https://doi.org/10.1103/PhysRevLett.116.061102)
- ライセンス：[Creative Commons Attribution 3.0（CC BY 3.0）](https://creativecommons.org/licenses/by/3.0/)。
  論文には「著者・題名・雑誌・DOI を示せば、論文とその一部を許可なく再利用できる」と書かれています。
- PDF はこのリポジトリに入れていません。上の DOI の頁（出版社のサイト。オープンアクセス）から入手できます。
  作り直すときは、`Abbott2016_PRL116_061102.pdf` の名前でこのフォルダに置きます（`.gitignore` に入っています）。

## 元の論文から変えたこと

- 本文・図の説明・参考文献の文字は、PDF の文字の層から取り出したもの。数式の記号の字形の化け（`=` `+` `(` `)` `/` など）は取り出しのスクリプトが直し、根号・ρ̂・ḟ と、行末で切れた語・詰まった空白は `_paper_work/edits.json` で直した
- 図1〜4 と表I は、PDF の頁から切り抜いた画像（`_paper_work/figs/`）。チャープ質量の式も、頁から切り抜いた画像
- 日本語訳は、このリポジトリで加えたもの（著者・出版社の確認は受けていない）
- 論文の末尾の著者一覧と所属は、訳さず原文のまま、1つのブロックにまとめた
- 1頁目の雑誌の見出し・受付日・頁の下の欄と、表Iの中の数字の切れ端は外した

## コメントと答え

一覧の5件のコメント（と追加のコメント1件）は、見本のために書いた問いです。答えに付いた図（`_paper_work/ans/`）は、説明のためにこのリポジトリで描いた略図で、論文の図の写しではありません。
