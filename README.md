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
