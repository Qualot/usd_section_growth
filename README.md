# Growth Section (codex により実装)

growth_linear.py と growth_angular.py の三角形クリッピング、法線補間、角度境界分割を Kit 拡張に移植。元スクリプトは変更していません。

## 再生

- samples/growth.usdc を USD Composer / Isaac Sim で開き、/World/Camera に切り替えて 0〜96 を再生します。24 fps、4 秒。拡張不要で、ライトとカメラを含みます。レンダリング時は整数フレームを使用し、モーションブラーを無効にしてください。フレームごとにトポロジーが変わります。
- samples/preview.gif と frame60.png は同じ USDC を簡易 CPU ラスタライザで描いたものです。照明は近似です。

## Kit で編集

1. ZIP を展開し、Extensions ウィンドウの設定から検索パスに exts ディレクトリの絶対パスを追加します。Growth Section (growth.section) を有効化します。Kit 内蔵 Python の pxr と NumPy を使います。uv 環境は Kit の検索パスに追加しません。
2. samples/editable.usda を開いて /World/angular を選択すると、現在時刻の Section と比率が表示されます。比率は 26、60、96 フレームに Angular 35%、68%、100% のキーが入っています。Section は各フレームにキーがあります。
3. 新しい静的 Mesh または親 Prim を1つ選択し、方式を選んで **Apply** を押します。方式を変える場合も Apply を押します。比率は angular モードでのみ形状に反映されます。

### Window メニューから切り替える

初回は **Window → Extensions** で growth.section を有効にします。次回の起動時もメニューを表示するには Autoload をオンにしてください。

- **Window → ✓ Growth Section** をクリックすると、パネルを閉じ、プレビューの更新を停止して元の形状に戻します。パネルの × でも同じ動作です。属性やキーは残ります。
- **Window → Growth Section** をもう一度クリックすると、パネルが開き、現在の時刻でプレビューが再開します。
- メニューを残すため拡張自体はロードされたままです。完全に無効化する場合は Extensions を使います。

### Animation Curve Editor で補間を編集する

1. USD Composer / Isaac Sim で Animation Curve Editor とそのランタイム（`omni.anim.curve.core`）を有効にしてから Growth Section を起動します。後から有効にした場合は Growth Section を再起動します。
2. Apply 済みの Prim を選択します。新規の行は **Set Key** でカーブを作成します。既存の USD timeSamples がある行は、ラベルかスライダーを右クリックして **Copy USD Keys to Animation Curve** を選びます。例えば samples/editable.usda の /World/angular では Angular / Radial 行の3キーで試せます。
3. 同じ Prim を選択したまま [Animation Curve Editor](https://docs.omniverse.nvidia.com/extensions/latest/ext_animation_curves.html) を開き、成長量は `growth:section`、角度の比率は `growth:angleWeight` のキーと接線を編集します。Ctrl+F で全キーを表示できます。キー間の時刻で接線を変え、スライダーと形状の変化を確認します。表示と形状に使う値は 0〜1 に制限します。

コピー操作では元の USD キーを明示的に削除しません。カーブにキーがある間はカーブを優先し、全キーを削除すると USD 属性の値に戻ります。既存カーブへの再コピーはできません。ランタイムがない環境では従来の USD キー編集を使用します。

### キーの編集

**Growth Section ウィンドウ内** の Section の文字またはスライダーを右クリックして **Set Keyframe** / **Delete Keyframe** を選べます。Angular / Radial 行も同様です。標準 Property ウィンドウのメニューは変更しません。タイムラインを停止し、Apply 済みの Prim を選択してください。登録した時刻では [KEY] と表示され、操作後にパネル下部でキー数を確認できます。以下のボタンと同じ処理です。

1. タイムラインを停止し、開始フレームで Section を 0 にして、同じ行の **Set Key** を押します。
2. 終了フレームで Section を 1 にして **Set Key** を押します。再生するとカーブまたは USD の補間で成長します。
3. Angular / Radial 行でも独立してキーを作成できます。Angular を 0〜1 で指定し Radial は 1 − Angular です。0 は半径のみ、1 は角度のみです。angular モードでは境界を分割するので 0 の場合も radial モードと三角形分割が異なる場合があります。
4. キーのある時刻では [KEY] と表示されます。**Delete Key** はその行の現在時刻のキーを削除します。キーが1つ以上ある行ではスライダー操作で現在時刻に自動でキーを書き込みます。キーがない行ではデフォルト値を変更します。
5. カーブを使わない場合、キーは現在の編集レイヤーに USD timeSamples として記録します。キーの編集には元のキーを含むレイヤーを選択し、編集後は保存してください。パネルのフレーム表示は USD timeCode です。

属性は Float の growth:section と growth:angleWeight、Token の growth:mode です。Section は 0 で非表示、1 で全体を表示します。新規設定時と比率が未設定の場合は Angular 100%（Radial 0%） です。形状の変更は匿名のセッションサブレイヤーに限定します。拡張を無効化すると元形状に戻ります。設定を削除するには3属性を削除して Refresh を押します。外部からのモード変更、Prim の追加、元形状の変更後も Refresh を押します。

| growth:mode | 配下の Mesh が共有する基準 |
| --- | --- |
| linear | ワールド Z の最小から最大 |
| radial | ワールド Z 軸からの距離の最小から最大 |
| angular | ワールド XY 原点を中心に方向 (0.6, -0.8) から反時計回り。角度と半径の割合は growth:angleWeight で調整 |

値は面積比ではありません。サンプルは元の smoothstep をキーに適用します。元データ固有の名前と開始・終了時刻は demo.py のリング用設定に置き換えています。

## uv で再生成・検証

Python 3.11 で検証。プロジェクト直下で実行します。

```sh
uv sync --locked
uv run demo.py
uv run check.py
uv run render.py
```

demo.py は両 USD を上書きします。check.py は全整数フレームと逆方向のシークでプレビューとベイクの表示・頂点・面を比較し、セッション解除後の元レイヤーを確認します。render.py はこのサンプル専用です。別のシーンのベイクには demo.py の Group(root, mode)、prepare()、draw(value, frame, weight=1.0) を複製したステージで使用してください。ベイクは形状を直接書き換えます。

## 制約

- 静的な三角形と凸多角形が対象です。凸多角形は扇状に三角形化します。Cube 等は先に Mesh に変換してください。インスタンス、スキニング、穴、変形アニメーション、重複する親子の設定には対応しません。座標変換は時刻 0 で評価します。
- 切断面は開いたままです。半径・角度は頂点間で線形補間するため、軸をまたぐ大きな面は事前に細分化してください。基準値が全頂点で同じ linear / radial のグループは 1 で一括表示されます。
- 表示中は元の visibility を上書きし、細分割と st を無効にします。その他の頂点属性、面別マテリアル、物理コライダーの再構築はしません。大規模 Mesh は CPU 更新が再生速度に影響します。
- OpenUSD 単体で検証済みです。Kit 本体での UI と RTX 出力は未検証です。
