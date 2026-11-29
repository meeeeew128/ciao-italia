# ciao-italia
Japanese–Italian daily news magazine

イタリアのニュースを写真から探せる、日伊バイリンガルのWebメディアです。

## 開発

Python 3.11以上とNode.js 24を使用します。サイトの表示には追加パッケージ不要です。

```sh
npm test
npm run dev
```

ブラウザで `http://localhost:3000` を開きます。お気に入り、閲覧履歴、表示言語、読み上げ速度はブラウザの端末内に保存します。音声は端末のイタリア語音声を使います。iPhoneではSafariの共有メニューからホーム画面に追加できます。

## 記事と画像

初期記事はANSAとla Repubblicaの報道をもとにした日伊の編集要約です。画像はカテゴリを示す生成イメージです。配信元の写真は使っていません。自動更新の記事は、[la Repubblicaの公開RSS](https://www.repubblica.it/static/servizi/rss/)から見出しと短い冒頭抜粋を取得し、日本語はオフラインで機械翻訳します。公開日と原文リンクを各記事で確認できます。

自動更新は直近72時間に公開された記事から、ジャンルを分散させながら最大15件を追加します。URL、正規化した見出し、媒体内の記事IDで重複を減らします。別媒体で見出しの異なる同一トピックまでは自動統合しません。十分な件数がなければ、その日に見つかった分だけを追加します。

```sh
python3 scripts/update_news.py --check
python3 -m venv .venv
.venv/bin/pip install -r scripts/requirements.txt
.venv/bin/python scripts/update_news.py
```

初回は[MITライセンスのM2M100モデル](https://huggingface.co/gn64/M2M100_418M_CTranslate2)をダウンロードします。CTranslate2でイタリア語から日本語へ直接翻訳します。APIキーは不要です。機械翻訳は固有名詞や専門用語を誤訳する場合があります。

## 公開・毎朝の更新

1. この変更をGitHubの `main` ブランチにpushします。
2. リポジトリの **Settings → Pages → Build and deployment → Source** で **GitHub Actions** を選びます。
3. **Actions → Update news and publish → Run workflow** を実行します。初回の収集も試す場合は **Collect and translate new articles before deploying** をオンにします。
4. デプロイ完了後は **Settings → Pages** に表示されるURLを開きます。

以降は `main` へのpushで公開内容を更新します。毎日午前9時7分（日本時間）を目安にニュースを取得してアーカイブを更新し、同じワークフローでPagesへ再公開します。GitHub Actionsの混雑状況によって実行は遅れることがあります。Vercelで静的サイトとして取り込む場合の公開ディレクトリは `public` です。
