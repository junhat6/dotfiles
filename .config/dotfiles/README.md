# Dotfiles

HOME の共有ファイルを yadm (Git) で直接追跡します。コピーや symlink を介さないため、エディタ・AI・atomic save で実体を変更しても `yadm diff` に現れます。既存 Git 履歴は引き継ぎます。

## 新しいMacをAIエージェントとセットアップする（推奨）

AIエージェントを導入済みなら、次の1コマンドを**対話Terminal / PTY**で実行します。Homebrew・Gitの事前導入は不要です。個人用Macは `personal`、会社用Macは `work`、vaultを取得しない場合は `none` を指定します。

```bash
setup_dir="$(mktemp -d)" && curl -fsSL https://raw.githubusercontent.com/junhat6/dotfiles/main/setup.sh -o "$setup_dir/setup.sh" && bash "$setup_dir/setup.sh" --profile personal
```

最初に管理者認証を行い、その認証を同じTerminal内で維持します。基盤ツールの後、GitHub認証とキー操作アプリの許可を先に済ませ、残りをまとめてインストールします。通常終了・失敗・中断時には `sudo -k` で認証を失効します。sudoersの変更やパスワードの保存、AIの常設の権限拡大は行いません。認証を維持できなくなった場合は後からパスワード入力待ちにせず停止します。途中のGUI操作と続行のEnterはエージェントが代行できます。

**ユーザーが最後まで画面を監視する必要を減らすことを優先します。** GitHubの2FA・Touch ID・macOSが要求する許可は完全にはなくせません。権限対象のアプリの導入にも時間がかかるため、本人操作が必ず最初の5分に収まる保証はありません。別のTerminalへ切り替えると認証の共有が崩れる場合があります。

エージェント向けの操作・再開手順と自動化できる範囲は [SETUP-AGENT.md](SETUP-AGENT.md)。公式アプリの通常の初回起動確認もそこで扱います。

```bash
bash ~/setup.sh --profile personal --dry-run  # 予定表示だけ。認証・通信・書き込みなし
# 導入後は次の入口でも再実行可能（現在の状態を再確認し、既存編集を保持）
dotfiles setup --profile personal
dotfiles setup --status
```

時刻付きの詳細ログ、30秒ごとの生存表示、段階別の終了コードと所要秒数は `${XDG_STATE_HOME:-$HOME/.local/state}/dotfiles/setup/` に保存します。GitHubの認証コードはこのログへ保存しません。初回checkoutで異なる既存ファイルは各実行ディレクトリの `backups/` に退避します。既存yadmやvaultの強制checkout・reset・pullは行いません。vaultがすでに開かれている場合、役割を変更する操作は閉じてから再実行します。

`--no-ui` はアプリの初回許可を後回しにするオプションです。残りの導入・検証後も終了コード2でGUI確認が未完了であることを示します。macOSの好み（スクロール、キーリピート等）はこのコマンドで変更しません。iPhone / Dropbox同期の認証も別です。

## 個別に初回セットアップする場合

```bash
brew install yadm
yadm config yadm.auto-private-dirs false
yadm config yadm.auto-perms false
yadm config yadm.auto-alt false
yadm clone --no-bootstrap https://github.com/junhat6/dotfiles.git
yadm bootstrap
# この端末ではリモートに自動追従する（MacBook / Mac mini 共通の推奨設定）
bash ~/.config/dotfiles/install.sh --auto-update
bash ~/.config/dotfiles/install.sh --packages
mise install
source ~/.zshrc
# macOS の常駐処理は保存先を確認してから明示的に登録
bash ~/.config/dotfiles/install.sh --launchagents
```

既存 HOME を移行するときは先に対象ファイルとローカル設定をバックアップし、yadm の checkout との差分を確認します。既存のローカルファイルを force checkout で上書きしないでください。別の Git checkout は履歴保管・開発用で、日常編集する正本は HOME です。

Bootstrap は `yadm gitconfig core.hooksPath ~/.config/dotfiles/git-hooks` を設定し、yadm の自動 private-dir 作成・権限変更・alternate 処理を無効化します。ローカル Claude mode の初期化と LaunchAgent の render を行います。再実行しても既存 local 値は保存し、local JSON が壊れていれば上書きせず失敗します。会社の managed-settings がある新規端末だけ `auto`、ない端末は従来の `bypassPermissions` を local に初期化します。既存 mode を広げません。

`--check` はシェル/Git 構文・所有権と一時 HOME による統合テストを実行し、HOME を変更しません。`--apply` は bootstrap 処理、`--packages` は共通 Brewfile、`--launchagents` は常駐処理、`--all --dry-run` は実行予定のみ表示します。

## 設定を探す・差分を見る（ターミナル / Neovim）

`dedit` は共有設定を検索し、ステージ済み・未ステージの差分を分けてプレビューします。変更がないファイルは内容を表示。認証・ローカル専用設定は候補に入りません。削除されたファイルは差分を見られますが、Enter で勝手に作り直しません。

```bash
dedit                   # 全共有設定を検索して Neovim で開く
dedit --changed         # 変更がある共有設定から選ぶ
dedit --query wezterm   # 検索語を入れた状態で開く
dlg                     # dotfiles の lazygit
```

|入口 / 操作|動作|
|---|---|
|ターミナル `Ctrl-]`|dedit を直接開く（Ctrl と `]` を同時に押す）|
|既存 `Ctrl-Q` → `[dotfiles] shared settings`|dedit を開く。通常のリポジトリ選択・移動も継続|
|選択画面 `Ctrl-S` / `Ctrl-A`|変更ファイル / 全共有ファイルに切り替え|
|選択画面 `Ctrl-/`|プレビューを表示・非表示（端末により Ctrl-_ と同じコード）|
|選択画面 `Ctrl-G`|dotfiles の lazygit を開く|
|Neovim `Space f d` / `Space f Shift-D`|差分プレビュー付きの共有設定 / 変更設定の検索|
|Neovim `Space g y`|dotfiles 専用 lazygit を開く|
|Neovim `Space g h p`|現在の変更の差分をインライン表示（LazyVim 標準）|
|Neovim `]h` / `[h`|変更箇所を次 / 前へ移動（LazyVim 標準）|

通常の `lg` / `v` と、Neovim の通常プロジェクト用 Git 操作はそのままです。ショートカットから設定を開いて戻っても、入力途中のシェルコマンド・カーソル・作業ディレクトリを保持します。新しいターミナルで読み込まれ、既存のターミナルでは `source ~/.zshrc`。Neovim は開き直します。WezTerm は `Ctrl-]` をシェルへ明示的に送り、設定の自動再読み込みで反映します。旧 `Ctrl-X` → `Ctrl-D` はシェル再読み込み時に解除します。Karabiner で物理 Control を Option に変更している場合、Control に割り当てた Caps Lock を押しながら `]` を押します。

Neovim は既存 Gitsigns の `worktrees` 設定で yadm を接続します。通常の Git リポジトリが検出できる場合はそちらが優先されます。Git の場所を Neovim 全体の環境変数に書き換えず、バッファごとに両方を扱います。設定検索と lazygit は既存 Snacks を使用し、端末と Neovim の検索は同じ `.config/dotfiles/scripts/picker.py` の共有一覧・プレビューを使います。追加の Git プラグインは導入していません。

`dotfiles files --json` / `dotfiles files --changed --json` はエディタ用の共有ファイル一覧、`dotfiles preview KEY --plain` はその候補の差分です。候補の key は不透明な識別子で、任意のパスを指定してローカル情報を読む入口にはなりません。新しい共有ファイルは引き続き ownership.json と .gitignore に個別登録します。

fzf のプレビューは幅100未満なら下、広い端末なら右に出します。全変更とファイル選択は都度更新されます。ステージ/未ステージ表示は Git の内容の違いで、編集者が人/AIかの識別ではありません。未保存のエディタ内容を外部変更で強制上書きする仕組みは追加していません。

## 日常操作と所有権

```bash
dotfiles status             # 追跡差分・新規候補・生成物 drift
dotfiles status --json      # パスと診断だけ。設定内容は表示しない
yadm diff                   # 既存共有ファイルの変更
dotfiles check              # HOME の所有権・設定・生成物検証
dotfiles add ~/.zshrc       # manifest 登録済みの個別ファイルだけ stage
yadm commit -m 'Update shell settings'
yadm pull --ff-only         # 共有変更を HOME に直接反映
dotfiles render             # この HOME の LaunchAgent を再生成
```

`.config/dotfiles/ownership.json` の `shared` は完全なファイル名の allowlist、`local` は端末専用パス、`excluded` は runtime の除外、`generated` は template と未追跡出力の組です。新規共有ファイルは内容を確認し `shared` に個別登録してから manifest と一緒に stage します。`.claude` 全体やディレクトリを一括 add しません。登録された共有 config 内の新規ファイルはチェックで検知し、未知の `.config` ディレクトリは status が所有権確認候補として表示します。既存の他ツール設定と runtime はローカル扱いです。

HOME の `.gitignore` は既定で全パスを除外し、共有ファイルだけを個別に許可します。新規共有登録時は manifest とこの個別許可も更新します。

pre-commit/pre-push は実際の Git INDEX のパス・manifest・JSON を検証するため、`yadm add -f` した local ファイルや、stage 後に作業ファイルだけを直した不正設定も拒否します。pre-push は stdin で渡された各 branch tip の committed tree も検証します。LaunchAgent の drift と新規共有候補も検知します。自動 add・commit・push は行いません。Git hooks は `--no-verify` 等で回避可能で、任意の AI に認識を強制する仕組みではありません。既存共有編集の追跡と明示的な所有権検査を機械で支えます。

共有設定は `.zshrc`, `.zprofile`, `.gitconfig`, `.tmux.conf` と `.config/`, `.claude/`, `.hammerspoon/` の manifest にある個別ファイルです。Neovim は標準 bootstrap・配色に、共有設定検索と Git 連携用の `lua/plugins/dotfiles.lua`, `lua/dotfiles/init.lua` を加えた5ファイルです。LazyVim 標準と Catppuccin Latte を使用し、`lazy-lock.json` / `lazyvim.json` はローカル生成物です。以前の `lazyvim.json` に extras が残る端末では、バックアップ後にその extras を空にして標準構成に戻します。Ghostty・Gemini CLI・opencode は共通設定から削除済みです。

Claude の `~/.claude/settings.json` は端末専用です（Orca などが hooks を書き込むため）。共有したいキーだけを `.config/dotfiles/claude-settings.json` に置くと、`dotfiles render`（自動同期のたびに実行）がそのキーだけを上書き合成します。共有キーを変えるときは `/config` ではなく共有ファイルを編集してください（`/config` の変更は次の同期で戻ります）。permissions・defaultMode・hooks は共有ファイルに入れられません（検査で拒否）。defaultMode は `dotfiles bootstrap-local` が端末ごとに `settings.json` へ一度だけ書きます。

plugin とマーケットプレイス (`enabledPlugins` / `extraKnownMarketplaces`) も端末ごとに管理し、共有ファイルには入れません (検査で拒否)。共有キーは合成で丸ごと置き換わるため、共有すると端末で試しに入れた plugin が同期のたびに無効へ戻るためです。新しい Mac では次を一度実行します。`~/.claude/rules/human-checkpoint.md` は akapen・bestofn・shiwake・tenaoshi を前提にしています。

```bash
claude plugin marketplace add openai/codex-plugin-cc && claude plugin install codex@openai-codex --scope user
for p in akapen bestofn shiwake tenaoshi; do
  claude plugin marketplace add "AI-Driven-R-D-Dept/$p" && claude plugin install "$p@$p" --scope user
done
```

MCP サーバーも端末ごとに登録します。Context7 の API キーの正本は 1Password の `op://Automation/Context7/credential` です。手元で操作する Mac は 1Password アプリの「設定 → 開発者 → 1Password CLI と連携」をオンにします (読むときに Touch ID が出ます)。人が画面の前にいない Mac (Mac mini) は、Automation 保管庫だけを読み書きできるサービスアカウントのトークンを `dotfiles op-token` でキーチェーンに置きます。以後その Mac の `dotfiles context7-key` は承認なしで動きます。`~/.zshrc.local` に `op` をトークン付きで呼ぶ関数を置けば、手で打つ `op` も承認なしになります。サービスアカウントは Private 保管庫を読めないため、キーは Automation 保管庫に置きます。準備ができたら次を一度実行します。キーは `dotfiles context7-key` がキーチェーンへ取り込み、Claude は接続時に `context7-headers.sh` 経由でキーチェーンから読みます。Claude を起動するたびに 1Password の承認を求めないための分担です。キーを変えたら、各 Mac で `dotfiles context7-key` をもう一度実行します。キーチェーンの既存の値を書き換えるときは、macOS がその Mac の画面でログインキーチェーンのパスワードを求めるので、Mac mini では画面を見られる状態で実行します (値が同じなら書き換えず、確認も出ません)。

```bash
dotfiles context7-key
claude mcp add-json --scope user context7 '{"type":"http","url":"https://mcp.context7.com/mcp","headersHelper":"sh \"$HOME/.config/dotfiles/scripts/context7-headers.sh\""}'
```

端末固有の `.gitconfig.local`, `.gitconfig.work`, `.zshrc.local`、認証データもローカルです。

## リモートへの自動追従

各 Mac で一度 `dotfiles auto-update enable` を実行すると、ログイン時と15分ごとに `origin/main` を取り込み、HOME の共有設定へ直接反映します。普段はこれを有効にして使います。端末ごとの登録なので、別の Mac でも同じコマンドだけで設定できます。`bash ~/.config/dotfiles/install.sh --auto-update` でも登録できます。既存の `--apply` / `--all` は停止した自動更新を勝手に再開しません。

```bash
dotfiles update                 # 今すぐ取得・検証・反映（自動更新が無効でも利用可）
dotfiles auto-update status     # 常駐登録・最終結果・エラーメッセージ・ログの場所
dotfiles auto-update disable    # この端末だけ停止（再ログイン後も停止）
dotfiles auto-update enable     # 開始 / 再開（繰り返し実行可）
```

自動更新は main ブランチを fast-forward できる場合だけ実行します。ステージ済みの変更、ローカル commit による分岐、main 以外の作業ブランチでは保留します。未ステージの編集は、リモートの変更ファイルと重ならない場合は保持して更新し、重なる場合は Git が上書きを拒否します。自動 stash・reset・merge commit・commit・push はしません。新規ローカルファイルとの衝突も上書きしません。リモートの所有権・設定構文を取り込み前に検証します。

保留は `dotfiles auto-update status` と `~/Library/Application Support/dotfiles/update.log` で確認できます。編集を commit/push する、ステージを外す、main に戻るなど原因を解消して `dotfiles update` を実行すると再開します。ネットワークや認証の失敗は次の15分周期で再試行します。バックグラウンドでパスワード入力は待たず、初回の GitHub 認証は対話ターミナルで設定します。端末がスリープ中は更新できません。

共有ファイルは HOME へ即時反映します。LaunchAgent の既存生成物も再生成します。実行中のシェルやアプリは必要に応じて再読み込み・再起動してください（シェルは `source ~/.zshrc`）。パッケージの追加・削除、macOS defaults、他の常駐処理の再起動は自動実行しません。`Brewfile` / mise の依存が変わった場合はそれぞれ手動でインストールします。

自動更新を止める用途は、設定を試している間、プレゼン中など環境を固定したい間、main と異なる構成を検証する間です。既存の `.gitconfig.local` / `.zshrc.local` など端末専用ファイルは引き続き共有対象外です。macOS 以外は `dotfiles update` を利用でき、定期実行はその OS の scheduler へ登録します。macOS の登録はユーザー LaunchAgent `com.junhat6.dotfiles-update` で、期限なしで継続します。

## Brewfile と mise

共通の `.config/dotfiles/Brewfile` は手動編集します。日次 LaunchAgent は `~/.claude/hooks/brewfile-sync.sh` で `~/.config/dotfiles/Brewfile.local` にこの端末のパッケージ一覧を記録し、コミット/push しません。

Capsomnia（Hammerspoon の Alt + Ctrl + S で使う蓋閉じ時のスリープ防止）は共通 Brewfile に含まれます。導入時は管理者認証が必要です。2026-10-31 の未記載パッケージと、Homebrew 管理外の主要アプリは [棚卸し記録](BREW-AUDIT.md) を参照してください。

```bash
bash ~/.claude/hooks/brewfile-sync.sh
diff -u ~/.config/dotfiles/Brewfile ~/.config/dotfiles/Brewfile.local
brew bundle --file="$HOME/.config/dotfiles/Brewfile"
brew bundle check --file="$HOME/.config/dotfiles/Brewfile"
# 共通版指定を直接編集して反映
$EDITOR ~/.config/mise/config.toml
mise install
```

GUI・ネイティブ依存・mise は Homebrew、ランタイムと開発 CLI は mise で管理します。`brew bundle cleanup` による端末独自パッケージの一括削除は使いません。gog 認証は端末ごとに `gog auth --help` を確認します。

## Git 名義と macOS 設定

共通の個人名義は `~/.gitconfig` を直接編集します。会社名義はローカル helper を使います。

```bash
bash ~/.config/dotfiles/scripts/setup-git-work.sh speee "COMMIT_NAME" "WORK_EMAIL"
git config --file "$HOME/.gitconfig.work" user.email "NEW_WORK_EMAIL"
git config --file "$HOME/.gitconfig.work" user.name "NEW_COMMIT_NAME"
git config --show-origin --get user.name
git config --show-origin --get user.email
bash ~/.config/dotfiles/scripts/macos-defaults.sh --apply
bash ~/.config/dotfiles/scripts/macos-defaults.sh --check
bash ~/.config/dotfiles/scripts/macos-defaults.sh --restore
```

会社 helper は `~/.gitconfig.work` と `~/.gitconfig.local` に条件付き名義を保存します。`~/ghq/github.com/speee/` とその worktree が対象です。別の場所なら local の gitdir 条件を変更します。repo 固有 user.name/email はそちらが優先されます。macOS defaults は初回の値をローカル保存し、明示的に apply/restore します。

## 検証

```bash
bash ~/.config/dotfiles/scripts/check.sh "$HOME"
# ネイティブ checkout でも root を明示できる
bash .config/dotfiles/scripts/check.sh "$PWD"
```

GitHub Actions も同じ検証を実行します。テストは一時 HOME の Git repository で atomic save、新規候補、強制 add の拒否、不正 INDEX、portable template、ローカル初期化と再実行を検証します。

### Claude / Codex セッションの Obsidian 記録

この端末の保存先を固定する場合は、Git 管理外の `~/.config/dotfiles/session-capture.local.json` に次の形式で設定し、`dotfiles render` を実行します。指定した vault の Git 接続先と、`claude/`・`Codex/` が Git の対象外であることを生成時に検証します。LaunchAgent に端末専用の保存先が入り、2つの vault を使う自動判定を省略できます。

```json
{
  "vault": "/absolute/path/to/vault",
  "repository": "junhat6/my-vault-work"
}
```

`.claude/hooks/watch-and-save.sh` は Claude Code と Codex のローカル JSONL を監視します。`~/ghq/github.com/junhat6/` にある2つの vault の GitHub 接続先と Obsidian Git の `disablePush: false` を確認し、この Mac の書き手 vault を自動選択します。個人 Mac では個人 vault、会社 Mac では会社 vault です。両 vault の設定が揃っていない場合や、書き手が重複する場合は、誤った vault に書かないよう起動を止めます。Claude は `<vault>/claude/<repo>/<セッション開始日>/`、Codex は `<vault>/Codex/<repo>/<セッション開始日>/` に保存します。各日付フォルダの中は `<開始時刻> <タイトル> [Claude|Codex] <ID>.md` というセッション別ノートです。同じセッションを翌日再開しても、開始日の同じノートに続けます。ブランチ、エージェント、セッション ID を記録し、Issue が解決できた場合はリンクも付けます。

タイトルは Claude の `custom-title` / `ai-title`、Codex のローカルセッション DB の `name` を優先します。タイトルがまだ無い間は初回プロンプトまたは仮題を使い、後からタイトルが付いたらファイル名と見出しを更新します。AI に別途タイトル生成を依頼しません。`OBSIDIAN_DIR`、`CODEX_OBSIDIAN_DIR`、`SESSION_DIR`、`CODEX_SESSION_DIR`、`CODEX_STATE_DB`、`SYNC_STATE_DIR` で各パスを変更できます。手動で `OBSIDIAN_DIR` を指定した場合は自動選択しません。

`claude/` と `Codex/` は両 vault で Git の管理対象外です。個人 Mac の記録は個人 vault に保存し、Remotely Save で Dropbox 経由で iPhone に同期します。会社 Mac の記録は会社 vault に保存し、Dropbox は使いません。会社用の記録を GitHub でも共有したい場合は、機密情報を含む可能性を確認してから Git の除外設定を変更してください。

会社 Mac を切り替えるときは、先に既存の `com.claude.obsidian-sync` LaunchAgent を停止し、個人 vault を `reader`、会社 vault を `writer` に設定します。その後 dotfiles を更新して `yadm pull --ff-only` を実行します。常駐処理を起動する前に `~/.claude/hooks/watch-and-save.sh --check-destination <会社vaultのディレクトリ> <GitHubのowner/repo>` を実行し、Claude と Codex の保存先が両方とも会社 vault で、Git の接続先も合っていることを確認してください。この確認コマンドはノートを書きません。成功したら LaunchAgent を再読み込みします。旧 vault に既に保存されたセッションノートは自動で一括移動しないので、内容を確認してから必要なものだけ移してください。

以前 `claude/` に生成した Codex のセッション別ノートは、同期処理の起動時に `Codex/` へ移動します。

旧方式の `日付.md` と `日付/ブランチ.md` はそのまま残ります。新方式では最初に検出した最近のセッションを先頭からセッション別ノートに記録するため、切替前の集約ノートと一時的に内容が重複します。

## macOS キーボード操作

Karabinerの現在の物理キー割り当ては [キー配列図と表](../karabiner/README.md) を参照してください。`karabiner.json` を編集したら `python3 ~/.config/dotfiles/scripts/karabiner_map.py` で図と表を再生成します。`dotfiles check` とGitHub Actionsで再生成漏れを検知します。

Alt（Option）+ H/J/K/L はそれぞれ ←/↓/↑/→。Tabを押しながら使ってもAltとして操作できます。Shift・Command・Control・Fnを併用した組み合わせは矢印へ変換しません。

### Vim以外の文字編集

Tab併用と左右OptionはOption、Caps Lock併用と左ControlはControlです。右ShiftはDelete専用です。Returnは元のキーを使い、右上のDeleteは無効です。日本語入力への切り替えは右Command、英数への切り替えは左Commandの単押しで行います。日本語入力は azooKey です。Brewfile で入れた後、ログアウトしてログインし直し、システム設定 → キーボード → 入力ソースの「＋」→ 日本語 → azooKey を足して、元の日本語入力を外します。

| 操作 | この配列で押すキー | 補足 |
| --- | --- | --- |
| 1文字左／右 | Tab + H / L | 通常の ← / → |
| 上／下 | Tab + K / J | 通常の ↑ / ↓ |
| 単語左／右 | Tab + Caps + H / L | Option + ← / → を出力 |
| 行頭／行末 | Caps + A / E、または左Control + A / E | Control + A / E。文章入力欄では行または段落の境界へ移動 |
| 単語単位で選択 | Tab + Caps + Shift + H / L | 一般的な文章入力欄向け。ターミナルではアプリに従う |
| 直前の文字を削除 | 右Shift | Delete（後方削除） |
| 次の文字を削除 | Caps + D、またはFn + 右Shift | Control + D / Fn + Delete。シェルの空行でControl + Dを押すと終了するため、文字編集時に使う |
| 直前の単語を削除 | 左Option + 右Shift、またはTab + 右Shift | Option + Delete。シェルではCaps + Wも使える |
| カーソルから行末を削除 | Caps + K | シェルではControl + K |
| 確定・改行 | 通常のReturn | 元のキーを使用 |

WezTermのLEADERは **Control + ;（Caps + ;）**。押して離した後、既存のH/J/K/Lなどでペインを操作します。Control + AはLEADERから外し、シェルの行頭移動に戻しています。Control + SpaceはmacOSの入力ソース切り替えと衝突するため使いません。tmuxは従来どおりControl + Bです。

WezTermではOption + ← / →をMeta-b/fとしてシェルへ送り、zshの単語移動に揃えています。TUIアプリはそのアプリのキーバインドで処理します。Caps + Fはこのzsh設定ではディレクトリ検索なので、1文字右移動にはTab + Lを使います。

アプリによって操作が異なります。日本語変換中はIME側のキー操作になる場合があります。[Appleの文字編集ショートカット](https://support.apple.com/en-us/102650)も参照してください。

Emacs標準の単語移動は `M-b`（単語左）と `M-f`（単語右）です。`M-` はMeta修飾キーで、一般的にはAlt/Option、またはEscを押して離してから文字キーを押します。ブラウザの文章入力欄ではEmacsの全キーが共通ではなく、Mac標準のOption + ← / →や、この配列のTab + Caps + H/Lを使います。HammerspoonのOption + B/Fはアプリ起動用なので、EmacsのMeta-b/fを使いたい場合はそちらの割り当ても確認してください。

アプリ起動と登録済みURLの番号キーはAlt、検索や一覧などの操作はAlt + Shiftに揃えます。クリップボード履歴はCommand + Shift + Vです。

| キー | 操作 |
| --- | --- |
| Alt + Shift + H | ショートカット一覧 |
| Alt + Shift + L | URLランチャー |
| Alt + Shift + P | 統合パレット |
| Alt + Shift + W | ウィンドウ検索 |
| Alt + Shift + G | GitHubリポジトリ検索 |
| Command + Shift + V | クリップボード履歴 |
| Alt + Shift + , / . | ウィンドウを記憶 / 記憶したウィンドウへ戻る |

Alt + H/J/K/L はアプリ起動に登録できません。保存済みの割り当てにこれらのキーがあれば、設定の再読み込み時に削除します。

## macOS キーリピートをターミナル上で変更するコマンド

```bash
# キーリピートを最速に（デフォルト: 6、小さいほど速い）
defaults write NSGlobalDomain KeyRepeat -int 1

# キーリピート開始までの時間を短く（デフォルト: 25、小さいほど速い）
defaults write NSGlobalDomain InitialKeyRepeat -int 15
```

### 現在のMacを変更せずにセットアップを模擬する

```bash
python3 ~/.config/dotfiles/scripts/rehearse_setup.py --output-dir /tmp/dotfiles-rehearsal
```

実際のsetup.shを一時HOME・模擬コマンドで実行し、初回・再実行・認証失効・想定外入力・インストール失敗の結果と操作順を保存します。OSの権限ダイアログとダウンロード時間は模擬なので、実機の認証回数・所要時間の保証ではありません。詳しくは [エージェント向け手順](SETUP-AGENT.md) を参照してください。

## OrcaとHomebrewの更新

Orcaは公式の `stablyai/orca/orca` caskで初回導入する。既存のOrca.appがHomebrew管理外にある場合、強制上書き・削除・再インストールせず、既存インストールを報告して移行を別途扱う。Orca内蔵アップデーターは自動確認・通知を行うが、1.4.245ではダウンロード開始に操作が必要。起動中の完全無人更新は以下の定期実行で補い、Homebrewの日次更新も併用する。更新目的でエージェントやデーモンを終了しない。内蔵更新によるアプリ再起動ではデーモンがセッションを保持するが、Mac自体の再起動は実行中プロセスを終了する。

Orcaの無人更新は `python3 ~/.config/dotfiles/scripts/install-orca-autoupdate.py` で各Macに個別導入する（通常setupとは別の明示導入）。`com.junhat6.orca-autoupdate` がログイン時と3時間ごとに、起動中のローカルOrcaへ認証付きRPCで安定版の確認・ダウンロード・標準インストールを要求する。更新時は画面が再起動する。ログアウト中・スリープ中・Orca未起動時は更新できず、後の定期実行で再試行する。接続先Macへの一括更新はしない。

エラー時は何もせず、次の定期実行で再試行する。スクリプトがするのは「再起動して更新」ボタンと同じ要求（確認・ダウンロード・インストール）だけで、アプリの終了・入れ替え・再起動はすべてOrcaに任せる。強制終了・通常Quitの追加送信・アプリ上書きはしない。そのため、更新時にOrcaが終了しないまま固まった場合（2026-11-18に1回発生。Orca側の修正 stablyai/orca#43652 待ち）は自動では直らない。症状は外部から6768番に繋がらないこと。古いOrcaのプロセスを終了すれば、ShipItが入れ替えて再起動する。ログは `~/Library/Logs/OrcaAutoUpdate/launchd.log`。停止は `launchctl disable gui/$(id -u)/com.junhat6.orca-autoupdate` のあと `launchctl bootout gui/$(id -u)/com.junhat6.orca-autoupdate`（disable しないと converge が再登録する）、再有効化は `launchctl enable` のあとインストーラーの再実行。

セットアップのservices段階で `com.junhat6.homebrew-update` を有効化する。ログイン中、毎日ローカル時刻04:00に `brew update`（Homebrew本体・定義）、`brew upgrade --formula`、`brew upgrade --cask --greedy --no-quit`（起動中のOrcaは対象から除外）、`mise upgrade --global --yes --no-prune` を実行する。スリープ中の予定は復帰後に実行される。ログアウト中は実行されない。セットアップ直後に全アプリを更新する処理ではない。

自動更新を優先し、`auto_updates` caskもHomebrewの更新対象に含める。内蔵更新も併用するが、強制終了・強制上書き・無人sudoは使わない。`--no-quit` はアプリを終了させない指定であり、ディスク上の更新後にアプリの再起動が必要な場合がある。CLIやサービスの更新は動作変更やサービス再起動を伴う可能性がある。

起動中のOrca.appはHomebrewで差し替えない。Orcaの画面は `app.asar` 内のハッシュ付きファイルを必要時に読み込むため、起動中に本体を置き換えると読み込みに失敗して画面が真っ白になる（2026-11 に毎朝発生）。起動中のOrcaは `orca-autoupdate`（内蔵アップデーター経由）で更新し、Homebrewは Orca 未起動時の予備経路とする。

miseの共通設定は原則 `latest`、Nodeは `lts` に追従し、プロジェクト内の版指定・lockfileは変更しない。旧ツール版はロールバック用に残す。

新しく `brew install` / `brew install --cask` したものは一覧への追記なしで日次更新対象になる。miseは共通設定へ `latest` / `lts` などの追従指定で追加する。特定版指定・プロジェクト内依存・直接配置したアプリは一括更新の対象に含まれない。新しいアプリを全Macにも導入したい場合は共通 `Brewfile` へ追加する。`Brewfile.local` は端末の記録であり、他Macへ自動配布しない。

通常setupでは3時間周期ジョブを自動導入しない。起動中の更新・再起動まで無人化したいMacでは、上記インストーラーで個別に有効化する。日次Homebrew更新は補完経路として維持する。

内蔵アップデーターの有効状態はアプリごとに異なり、Homebrewの `auto_updates` 属性だけでは有効と断定しない。Orcaの内蔵更新だけで完全無人になるとは扱わない。管理者認証や追加のOS許可が必要な更新は失敗・保留となるため、全更新が完全無人で完了する保証はない。

### 常駐処理の自動登録と Discord 通知

`dotfiles update`（15分ごと）の最後に、各 Mac で `dotfiles converge` が動く。全 Mac で動かすべき常駐処理（`com.junhat6.homebrew-update`、`com.claude.brewfile-sync`、`com.junhat6.disk-cleanup`、Orca が入っている Mac の `com.junhat6.orca-autoupdate`）のうち、launchd に未登録のものだけを登録する。動いている処理は止めない・再起動しない。`orca-autoupdate` は実行用コピーが古ければ取り替える（次の定期実行から新しい版で動く）。特定の Mac で止めたい処理は `launchctl disable gui/$(id -u)/<label>` で止める（bootout だけだと次の converge で再登録される）。

人の操作が必要なもの（sudo が必要な cask 更新、plist が変わった常駐処理の再読み込み、取り込みの保留、Homebrew 更新の停止・時間切れ、登録の失敗）は Discord に送る。同じ内容は1日1回まで、解消したら1回だけ「解消しました」を送る。Webhook URL の正本は 1Password の `op://Automation/dotfiles-discord-webhook/credential`。各 Mac で一度 `dotfiles discord-webhook` を実行するとキーチェーンへ取り込み、テスト通知を送る。未設定の Mac は通知せずログにだけ残す。plist の変更による再読み込みは `dotfiles services reload <label>`。状態は `~/Library/Application Support/dotfiles/converge-state.json`。

sudo が必要な cask（root 所有の旧ファイル削除、pkg、アンインストールスクリプト）を無人で更新するため、各 Mac で一度 `bash ~/.config/dotfiles/scripts/install-brew-sudoers.sh` を画面の前で実行する。`/etc/sudoers.d/homebrew-unattended` に brew が使うコマンドだけのパスワードなし sudo を入れる。`xargs`/`rm` を含むため、このユーザーで動くプロセスにとっては実質 root 相当になる（パスワード自体は保存しない、という判断で受け入れている）。一覧にないコマンドが必要な cask は引き続き失敗し Discord に通知される。

Homebrew 更新の各段階（brew update / upgrade / mise）は1時間で打ち切る。止まった処理が残ると launchd が次の 04:00 の回を起動しないため（2026-11 に Mac mini で mise が32時間止まった）。原因は、mise がインストール後に過去のプロジェクト設定（tracked-configs）を開き直す際、`~/Documents` などプライバシー保護されたフォルダの設定を開くと、バックグラウンドでは誰も応答しない macOS の許可ダイアログ（TCC）を待ち続けることだった。そのため mise の実行前に、保護フォルダを指す tracked-configs のリンクだけを消す（プロジェクトを次に使えば mise が再び記録する）。

確認: `launchctl print gui/$(id -u)/com.junhat6.homebrew-update`。結果は `~/.claude/logs/homebrew-update.log` の終了コードを確認する。手動で同じ処理を実行する場合は `bash ~/.config/dotfiles/scripts/homebrew-update.sh`。既存のbrewfile-syncは一覧保存、dotfiles-updateは設定同期であり、パッケージ更新ではない。

参考: https://docs.brew.sh/Manpage / https://www.onorca.dev/docs/install / https://www.onorca.dev/docs/model/session-restore

既存Macで設定を取り込んだ後は、`dotfiles render` を実行し、`mkdir -p ~/.claude/logs`、`launchctl enable gui/$(id -u)/com.junhat6.homebrew-update`、未登録なら `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.junhat6.homebrew-update.plist` を実行する。自動同期のあと `dotfiles converge` が未登録の共通常駐処理を登録する（対象は converge.py の SERVICES）。

## Brewfileアプリの初回確認を減らす検証工程

Gatekeeperは常に有効のまま。`setup.sh` はbootstrap後、Karabiner/Hammerspoonを起動する前に優先アプリを検証し、Brewfileの一括導入後に対象アプリ全体を検証する。`install.sh --packages` にも同じ工程を含む。確認対象は指定Brewfileに文字列で明記されたcaskのみで、再実行時は既存の対象アプリも再検証する。Brewfile.localや一覧にないアプリは対象にしない。

`brew info --json=v2 --cask` の `full_token` とインストール状態を照合し、app artifactの実際のtargetを使う。`stablyai/orca/orca` を裸の `orca` に置き換えない（別製品になる）。対象パスは `/Applications` 直下の `.app` だけ。pkg型のKarabinerとZoomはスクリプト内の明示的なアプリ対応表を使い、それ以外のpkgやフォントは自動推測せずスキップする。

各アプリについて `codesign --verify --deep --strict` が成功し、キャッシュを使わない `spctl --assess --type execute` が成功し、出力に `source=Notarized Developer ID` がある場合だけ、アプリ内の `com.apple.quarantine` を削除する。バンドル内のシンボリックリンクは `xattr -s` によりリンク自体だけを扱い、リンク先はたどらない。他の拡張属性は変更しない。署名が有効でも公証を確認できない場合、通信エラー、属性削除権限不足などは `deferred` として理由を記録する。検証失敗では削除処理へ進まない。削除中の失敗では一部の属性が削除済みの場合があるため、`deferred` を成功扱いしない。

Gatekeeperが無効な場合は処理を停止する（勝手に有効化・無効化しない）。アプリ単位の保留は他のインストールを妨げず、通常の初回確認で扱う。アクセシビリティ、入力監視、フルディスクアクセス、ドライバ許可は別であり、この処理では付与しない。公証は完全な安全性の保証ではない。

ログ: セットアップ実行ディレクトリの `app-verification-early.json` / `app-verification.json` と時刻付きの検証ログ。AIは `deferred` を確認して未完了項目を報告する。`install.sh --packages` では `~/.local/state/dotfiles/app-verification.json`。

属性を変更しない検証だけの実行:

```bash
python3 ~/.config/dotfiles/scripts/setup_machine.py prepare-apps --check-only --report ~/.local/state/dotfiles/app-verification-check.json
```

参考: https://developer.apple.com/library/archive/documentation/Security/Conceptual/CodeSigningGuide/Procedures/Procedures.html

## ディスクの定期掃除

`com.junhat6.disk-cleanup` が毎週日曜 06:00 に `.config/dotfiles/scripts/disk-cleanup.sh` を実行する（converge が全 Mac に登録）。消すのは、必要になれば再取得・再生成されるものだけ。

- Chrome の起動用コピー（`$TMPDIR/../X/com.google.Chrome*.code_sign_clone/`）。Chrome は起動のたびに本体をここへ複製し、正常終了で消す。自動操作などで強制終了されると残り、Chrome 更新後は旧版のデータを抱えたまま溜まる。作成から1日以内のもの、実行中の Chrome が使っている版（lsof で実行ファイルを inode 照合）は残す。lsof が使えない時は何も消さない。
- `brew cleanup -s --prune=all`、`mise cache clear`、`mise prune --yes`（日次の `--no-prune` で残した旧版を週1で整理。ロールバックの猶予は最大1週間）、`npm cache clean --force`、`uv cache prune`
- Docker が既に起動している時だけ、タグのないイメージと30日より古いビルドキャッシュ。VM を起動しない。コンテナ・ボリュームは消さない。

ワークツリー・プロジェクトのファイル・Docker のボリュームは対象外。結果は `~/.claude/logs/disk-cleanup.log`（開始・終了時の空き容量つき）。今すぐ実行: `launchctl kickstart gui/$(id -u)/com.junhat6.disk-cleanup`。止める: `launchctl disable gui/$(id -u)/com.junhat6.disk-cleanup`。

## tailnet の Mac へ SSH

`.config/dotfiles/ssh/tailnet.conf` に `macbook-raw` / `mac-mini-raw` を定義し、converge が `~/.ssh/config` の先頭へ `Include` を1行追加する。鍵・known_hosts・authorized_keys は共有しない（`~/.ssh` は端末ローカル）。名前は Tailscale MagicDNS の短縮名で、tailnet 内でだけ解決する。接続を10分再利用するので、AI エージェントが短いコマンドを繰り返しても速い。

接続される側の Mac で一度だけ行う:

1. システム設定 → 一般 → 共有 → リモートログインをオン。「アクセスを許可」は自分のユーザーだけにする。
2. 接続元の公開鍵（`~/.ssh/id_ed25519.pub`、無ければ `ssh-keygen -t ed25519`）を `~/.ssh/authorized_keys` に追加する。`from="<接続元の Tailscale IP>"` を前置すると tailnet の当該端末からだけ使える鍵になる。

確認: `ssh macbook-raw hostname`。

同じファイルに、教室の NixOS へ人が入るための `nix-server` も置く（`ssh nix-server`。BatchMode・接続の使い回しは付けない）。WezTerm では ⌘⌥N で、今の窓に `ssh nix-server` のタブを開ける（⌘⌥T の mini と同じ開き方）。
