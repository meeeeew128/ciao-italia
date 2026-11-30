# ciao-italia
Japanese–Italian daily news magazine

イタリアのニュースを読める、日伊バイリンガルのWebメディアです。

## 開発

Python 3.11以上とNode.js 24を使用します。サイトの表示には追加パッケージ不要です。

```sh
npm test
npm run dev
```

ブラウザで `http://localhost:3000` を開きます。お気に入り、閲覧履歴、表示言語、読み上げ速度はブラウザの端末内に保存します。音声は端末のイタリア語音声を使います。iPhoneではSafariの共有メニューからホーム画面に追加できます。

## 記事と画像

初期記事はANSAとla Repubblicaの報道をもとにした日伊の編集要約です。自動更新では、la Repubblica、RaiNews、Artribune、Istat、AgID、StartupItalia、Domus、Vogue Italia、Gambero Rosso、Cinecittà News、La Biennale di Veneziaを参照します。新規ソースからは見出し・公開日・原文リンクを掲載し、見出しの日本語はオフラインで機械翻訳します。la RepubblicaのRSS抜粋は引き続き表示します。[ANSAのRSS](https://www.ansa.it/sito/static/ansa_rss.html)は掲載条件に従い、RSSリーダーで確認するための参照先です。

自動更新は直近24時間の候補を優先し、件数が足りない場合は直近72時間まで広げます。ジャンルと配信元を分散させながら最大30件追加します。URL、正規化した見出し、媒体内の記事IDで重複を減らします。別媒体で見出しの異なる同一トピックまでは自動統合しません。十分な件数がなければ、その日に見つかった分だけを追加します。

```sh
python3 scripts/update_news.py --check
python3 -m venv .venv
.venv/bin/pip install -r scripts/requirements.txt
.venv/bin/python scripts/update_news.py
```

初回は[MITライセンスのM2M100モデル](https://huggingface.co/gn64/M2M100_418M_CTranslate2)をダウンロードします。CTranslate2でイタリア語から日本語へ直接翻訳します。APIキーは不要です。反復や原文の数字の欠落を検出した場合は別の翻訳候補を試し、見出しなど必須項目を検証できない記事は掲載を見送ります。機械翻訳は固有名詞や専門用語を誤訳する場合があります。

## 公開・毎朝の更新

1. この変更をGitHubの `main` ブランチにpushします。
2. リポジトリの **Settings → Pages → Build and deployment → Source** で **GitHub Actions** を選びます。
3. **Actions → Update news and publish → Run workflow** を実行します。手動実行は再公開のみです。
4. デプロイ完了後は **Settings → Pages** に表示されるURLを開きます。

以降は `main` へのpushで公開内容を更新します。毎日午前9時7分（日本時間）を目安にニュースを取得してアーカイブを更新し、同じワークフローでPagesへ再公開します。GitHub Actionsの混雑状況によって実行は遅れることがあります。Vercelで静的サイトとして取り込む場合の公開ディレクトリは `public` です。
