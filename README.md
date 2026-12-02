# aozora-sokudoku.github.io

iPhone アプリ「青空速読」のサポートページとプライバシーポリシー（GitHub Pages で公開）。

- サポート: https://aozora-sokudoku.github.io/
- プライバシーポリシー: https://aozora-sokudoku.github.io/privacy.html
- 作品ページ: https://aozora-sokudoku.github.io/w/

`.well-known/apple-app-site-association` は、作品ページ（`/w/<作品 ID>/`）を Universal Links でアプリに開かせる。GitHub Pages の Jekyll はドット始まりのフォルダを公開しないので、`.nojekyll` で Jekyll を止めている。404.html は、作品ページの無い作品 ID の URL でも「アプリで開く」を出す。

1.0.3 以前のアプリは、サポートとプライバシーポリシーに https://otsdarva1.github.io/aozora-rsvp-support/ を開く。1.0.4 の TestFlight のビルドは、作品ページ、サポート、プライバシーポリシーに https://otsdarva1.github.io/ を開く。そのため、Otsdarva1/aozora-rsvp-support と Otsdarva1/otsdarva1.github.io は消さずに残す。

サポートの問い合わせは、このリポジトリの Issues で受ける。

## 作品ページ

`w/<作品 ID>/index.html` と一覧の `w/index.html`、共通の `assets/work.css` と `assets/work.js` は、アプリのリポジトリ（`yyyamazaki/aozora-rsvp`）の `scripts/work_pages/build.sh` が書き出す。手で直さず、スクリプトを直して書き出し直す。

```bash
# アプリのリポジトリで
scripts/work_pages/build.sh ~/work/aozora-sokudoku.github.io
```

## 学習者向けの読書リスト

`learners/index.html`（英語）と、その数値の元データ `tools/learner_reading_list.json` は、`tools/learner_reading_list.py` が書き出す。手で直さず、スクリプトを直して書き出し直す。作品の選び方と難しさの段の規則は、ページの「How the levels work」に書いている。本文と常用漢字の一覧（KANJIDIC2）は `--cache` のフォルダに保存し、2 回目からはダウンロードしない。

```bash
# アプリのリポジトリの release/1.0.6 から Discovery.json と WorkLengths.json を取り出してから
python3 -I tools/learner_reading_list.py \
  --catalog ~/work/aozora-rsvp/build/media-seed/list_person_all_extended_utf8.csv \
  --discovery /tmp/discovery.json --lengths /tmp/worklengths.json \
  --cache /tmp/aozora-cache --site .
```
