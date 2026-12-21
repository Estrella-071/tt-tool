# SPDX-License-Identifier: GPL-3.0-only
"""Translations at the UI boundary; device and controller data stay unchanged."""

import re


LANGUAGE_OPTIONS = (
    ('zh_TW', '繁體中文'),
    ('en', 'English'),
    ('ja', '日本語'),
    ('ko', '한국어'),
)

# Keys are Traditional Chinese UI strings. Values are English, Japanese and Korean.
_TEXT = {
    '等待上次選擇的手機重新連線': ('Waiting for the selected phone to reconnect', '選択したスマートフォンの再接続を待機中', '선택한 휴대전화가 다시 연결되기를 기다리는 중'),
    '若要改用其他裝置，請從清單選擇並連線。': ('To use another device, select it from the list and connect.', '別の端末を使う場合は一覧から選択して接続してください。', '다른 기기를 사용하려면 목록에서 선택한 후 연결하세요.'),
    '查看授權': ('View license', 'ライセンスを表示', '라이선스 보기'),
    '找不到授權檔案。': ('The license file is missing.', 'ライセンスファイルが見つかりません。', '라이선스 파일이 없습니다.'),
    '手機畫面沒有更新': ('The phone video stopped updating', '端末の映像が更新されていません', '휴대전화 화면이 갱신되지 않습니다'),
    '影像串流結束，正在等待恢復': ('Video stream ended. Waiting to restart it.', '映像が途切れました。復旧を待機中です。', '영상 스트림이 끊겼습니다. 다시 시작하기를 기다리는 중입니다.'),
    '手機不支援目前的錄影方式，請檢查 Android／ADB 版本': ('The phone does not support this capture mode. Check your Android and ADB versions.', 'この録画方式に対応していません。Android と ADB のバージョンを確認してください。', '휴대전화가 이 녹화 방식을 지원하지 않습니다. Android와 ADB 버전을 확인하세요.'),
    'FFmpeg 無法解碼手機畫面，請更新 FFmpeg': ('FFmpeg could not decode the phone video. Update FFmpeg.', 'FFmpeg が端末の映像をデコードできません。FFmpeg を更新してください。', 'FFmpeg가 휴대전화 영상을 디코딩하지 못했습니다. FFmpeg를 업데이트하세요.'),
    '無法啟動連線工具，請確認執行檔位置': ('Could not start a connection tool. Check its executable path.', '接続ツールを起動できません。実行ファイルの場所を確認してください。', '연결 도구를 시작할 수 없습니다. 실행 파일 경로를 확인하세요.'),
    '找不到 FFmpeg，請在連線工具中指定位置': ('FFmpeg was not found. Set its location in Connection tools.', 'FFmpeg が見つかりません。接続ツールで場所を指定してください。', 'FFmpeg를 찾을 수 없습니다. 연결 도구에서 위치를 지정하세요.'),
    '串流診斷': ('Video diagnostics', '映像の診断', '영상 진단'),
    '等待遊戲進入前景': ('Waiting for the game to come to the foreground', 'ゲームが前面に表示されるのを待機中', '게임이 포그라운드에 표시되기를 기다리는 중'),
    '等待第一張可用畫面': ('Waiting for the first usable frame', '最初の有効なフレームを待機中', '첫 사용 가능한 프레임 대기 중'),
    '等待手機畫面': ('Waiting for phone video', 'スマートフォンの映像を待機中', '휴대전화 화면 대기 중'),
    '正在檢查連線工具': ('Checking connection tools', '接続ツールを確認中', '연결 도구 확인 중'),
    '檢查並重試': ('Check and retry', '確認して再試行', '확인하고 다시 시도'),
    '下載': ('Download', 'ダウンロード', '다운로드'),
    '選擇執行檔…': ('Choose executable…', '実行ファイルを選択…', '실행 파일 선택…'),
    '找不到執行檔': ('Executable not found', '実行ファイルが見つかりません', '실행 파일을 찾을 수 없습니다'),
    '選擇已下載的執行檔，或從官方網站取得工具。': ('Choose a downloaded executable or get the tools from their official sites.', 'ダウンロード済みの実行ファイルを選ぶか、公式サイトから入手してください。', '다운로드한 실행 파일을 선택하거나 공식 사이트에서 도구를 받으세요.'),
    '連線工具…': ('Connection tools…', '接続ツール…', '연결 도구…'),
    '連線工具': ('Connection tools', '接続ツール', '연결 도구'),
    '手機活動助手': ('Mobile activity assistant', 'モバイル活動アシスタント', '모바일 활동 도우미'),
    'tt tool · 手機活動助手': ('tt tool · Mobile activity assistant', 'tt tool · モバイル活動アシスタント', 'tt tool · 모바일 활동 도우미'),
    '最小化': ('Minimize', '最小化', '최소화'),
    '最大化或還原': ('Maximize or restore', '最大化／元に戻す', '최대화 또는 복원'),
    '關閉視窗': ('Close window', 'ウィンドウを閉じる', '창 닫기'),
    '連接你的手機': ('Connect your phone', 'スマートフォンを接続', '휴대전화를 연결하세요'),
    '開啟 USB 偵錯並允許這台電腦': ('Enable USB debugging and authorize this computer', 'USB デバッグを有効にし、この PC を許可してください', 'USB 디버깅을 켜고 이 컴퓨터를 허용하세요'),
    '選擇 USB 或已配對的 Wi-Fi 裝置': ('Choose a USB or paired Wi-Fi device', 'USB またはペア設定済み Wi-Fi 端末を選択', 'USB 또는 페어링된 Wi-Fi 기기를 선택하세요'),
    '請確認 USB 連線或無線偵錯，並重新整理裝置。': ('Check USB or wireless debugging, then refresh devices.', 'USB 接続またはワイヤレスデバッグを確認し、端末を再検出してください。', 'USB 연결 또는 무선 디버깅을 확인하고 기기를 새로고침하세요.'),
    '選擇手機': ('Select a phone', 'スマートフォンを選択', '휴대전화 선택'),
    '未偵測到手機': ('No phone detected', 'スマートフォンが見つかりません', '휴대전화를 찾을 수 없습니다'),
    '請選擇已授權的裝置並連線。': ('Select an authorized device to connect.', '許可済みの端末を選択して接続してください。', '승인된 기기를 선택하여 연결하세요.'),
    '請確認 USB 資料線、USB 偵錯與授權。': ('Check the USB data cable, USB debugging, and authorization.', 'USB データケーブル、USB デバッグ、端末の許可を確認してください。', 'USB 데이터 케이블, USB 디버깅 및 기기 승인을 확인하세요.'),
    '請選擇已授權的手機。': ('Select an authorized phone.', '許可済みのスマートフォンを選択してください。', '승인된 휴대전화를 선택하세요.'),
    '正在連線手機': ('Connecting to phone', 'スマートフォンに接続中', '휴대전화 연결 중'),
    '正在載入手機畫面。': ('Loading the phone screen.', 'スマートフォンの画面を読み込み中です。', '휴대전화 화면을 불러오는 중입니다.'),
    '重新整理': ('Refresh', '更新', '새로고침'),
    '重新偵測裝置': ('Refresh devices', '端末を再検出', '기기 새로고침'),
    '模擬器': ('Emulator', 'エミュレーター', '에뮬레이터'),
    '重新偵測': ('Scan again', '再検出', '다시 검색'),
    '手機裝置': ('Phone device', '接続端末', '연결 기기'),
    '可連線': ('Ready', '接続可能', '연결 가능'),
    '待手機授權': ('Waiting for approval', '端末での許可を待機中', '휴대전화 승인 대기 중'),
    '解鎖手機，並在提示中允許這台電腦進行 USB 偵錯。': (
        'Unlock your phone and approve USB debugging for this computer.',
        '端末のロックを解除し、このパソコンの USB デバッグを許可してください。',
        '휴대전화 잠금을 해제하고 이 컴퓨터의 USB 디버깅을 승인하세요.',
    ),
    '離線': ('Offline', 'オフライン', '오프라인'),
    'USB 連線教學': ('USB connection guide', 'USB 接続ガイド', 'USB 연결 안내'),
    '手機品牌': ('Phone brand', '端末メーカー', '휴대전화 브랜드'),
    '其他 Android 手機': ('Other Android phones', 'その他の Android 端末', '기타 Android 휴대전화'),
    '官方說明': ('Official instructions', '公式の手順', '공식 안내'),
    'ADB 工具位置…': ('ADB tool location…', 'ADB ツールの場所…', 'ADB 도구 위치…'),
    'ADB 工具位置': ('ADB tool location', 'ADB ツールの場所', 'ADB 도구 위치'),
    '目前找不到 ADB': ('ADB was not found', 'ADB が見つかりません', 'ADB를 찾을 수 없습니다'),
    '自動尋找': ('Find automatically', '自動で検索', '자동으로 찾기'),
    '選擇 ADB 執行檔…': ('Browse for ADB…', 'ADB を参照…', 'ADB 실행 파일 찾기…'),
    'ADB 是電腦與 Android 手機通訊的工具。一般會從系統自動找到。只有在已下載 Platform-Tools、但程式找不到 ADB 時，才需要指定檔案。': (
        'ADB connects this computer to your Android phone. tt tool normally finds it automatically. Browse for adb.exe if you already have Platform-Tools and ADB was not found.',
        'ADB はパソコンと Android 端末の通信に使います。通常は自動で検出されます。Platform-Tools があり、ADB が見つからない場合は adb.exe を選択してください。',
        'ADB는 PC와 Android 휴대전화를 연결하는 도구입니다. 일반적으로 자동으로 감지됩니다. Platform-Tools가 있는데 ADB를 찾지 못한 경우 adb.exe를 선택하세요.',
    ),
    '連線手機': ('Connect', '接続', '연결'),
    '中斷連線': ('Disconnect', '切断', '연결 해제'),
    '等待連線': ('Waiting for connection', '接続待ち', '연결 대기 중'),
    '連線未完成': ('Connection failed', '接続できませんでした', '연결하지 못했습니다'),
    '找不到 FFmpeg。加入 PATH 後重新開啟 tt tool。': ('FFmpeg was not found. Add it to PATH and reopen tt tool.', 'FFmpeg が見つかりません。PATH に追加して tt tool を開き直してください。', 'FFmpeg를 찾을 수 없습니다. PATH에 추가하고 tt tool을 다시 여세요.'),
    '手機已連線': ('Phone connected', 'スマートフォンを接続しました', '휴대전화가 연결되었습니다'),
    '已中斷連線': ('Disconnected', '切断しました', '연결이 해제되었습니다'),
    '連線中斷': ('Connection lost', '接続が切断されました', '연결이 끊겼습니다'),
    '等待手機重新連線': ('Waiting for phone to reconnect', 'スマートフォンの再接続を待機中', '휴대전화 재연결을 기다리는 중'),
    '正在切換模式': ('Switching activity', 'モードを切り替え中', '모드 전환 중'),
    '重新連線手機。': ('Reconnecting to the phone.', 'スマートフォンに再接続しています。', '휴대전화에 다시 연결하는 중입니다.'),
    '正在套用設定並重新連線。': ('Applying settings and reconnecting.', '設定を適用して再接続しています。', '설정을 적용하고 다시 연결하는 중입니다.'),
    '請將手機轉為直向。': ('Rotate the phone to portrait.', 'スマートフォンを縦向きにしてください。', '휴대전화를 세로 방향으로 돌려 주세요.'),
    '畫面已就緒，可以開始探險。': ('Ready to start exploring.', '探検を開始できます。', '탐험을 시작할 수 있습니다.'),
    '畫面已就緒，可以開始釣魚。': ('Ready to start fishing.', '釣りを開始できます。', '낚시를 시작할 수 있습니다.'),
    '即時畫面': ('Live view', 'ライブ画面', '실시간 화면'),
    '即時手機畫面': ('Live phone screen', 'スマートフォンのライブ画面', '휴대전화 실시간 화면'),
    '連線後顯示手機畫面': ('Phone screen appears after connecting', '接続後にスマートフォンの画面を表示', '연결 후 휴대전화 화면이 표시됩니다'),
    '尚無手機畫面': ('No phone image yet', 'スマートフォンの画面はまだありません', '아직 휴대전화 화면이 없습니다'),
    '顯示手機預覽': ('Show phone preview', 'スマートフォンのプレビューを表示', '휴대전화 미리보기 표시'),
    '預覽已關閉': ('Preview off', 'プレビューを非表示', '미리보기 꺼짐'),
    '點擊畫面可放大': ('Click the screen to enlarge', '画面をクリックして拡大', '화면을 클릭하여 확대'),
    '點擊放大即時預覽': ('Click to enlarge the live view', 'クリックしてライブ画面を拡大', '클릭하여 실시간 화면 확대'),
    '放大手機預覽': ('Enlarge phone preview', 'スマートフォンのプレビューを拡大', '휴대전화 미리보기 확대'),
    '釣魚': ('Fishing', '釣り', '낚시'),
    '探險': ('exploring', '探検', '탐험'),
    '遺跡探險': ('Ruins adventure', '遺跡探検', '유적 탐험'),
    '主線推關': ('Main stages', 'メインステージ', '메인 스테이지'),
    '主線推關設定': ('Main stage settings', 'メインステージ設定', '메인 스테이지 설정'),
    '開始章節': ('Starting stage', '開始ステージ', '시작 스테이지'),
    '目前章節': ('Current stage', '現在のステージ', '현재 스테이지'),
    '通關數': ('Cleared', 'クリア数', '클리어 수'),
    '運行時間': ('Elapsed', '経過時間', '실행 시간'),
    '攻略陣型 {stage}': ('Guide formation {stage}', '攻略配置 {stage}', '공략 배치 {stage}'),
    '攻略與持有型態': ('Guide and owned forms', '攻略と所持形態', '공략 및 보유 형태'),
    '查看攻略陣型與持有型態': ('View guide formation and owned forms', '攻略配置と所持形態を見る', '공략 배치와 보유 형태 보기'),
    '查看攻略 ↗': ('Open guide ↗', '攻略を開く ↗', '공략 열기 ↗'),
    '前排 · 面向敵人': ('Front · facing enemies', '前列 · 敵の方向', '앞줄 · 적 방향'),
    '攻略參考等級：{level}': ('Guide reference level: {level}', '攻略の参考レベル：{level}', '공략 참고 레벨: {level}'),
    '攻略：{name}（第 {tier} 型態）': ('Guide: {name} (form {tier})', '攻略：{name}（第 {tier} 形態）', '공략: {name} ({tier}형태)'),
    '閃光外觀 {name}': ('Glitter {name}', 'グリッター {name}', '글리터 {name}'),
    '攻略型態': ('Guide form', '攻略の形態', '공략 형태'),
    '持有型態': ('Owned form', '所持形態', '보유 형태'),
    '尚未辨識': ('Not recognized yet', '未認識', '아직 미인식'),
    '{name} · 第 {tier} 型態': ('{name} · form {tier}', '{name} · 第 {tier} 形態', '{name} · {tier}형태'),
    '已辨識：{name}（第 {tier} 型態）': ('Observed: {name} (form {tier})', '認識済み：{name}（第 {tier} 形態）', '인식됨: {name} ({tier}형태)'),
    '尚未辨識此塔塔的持有型態': ('Owned form not recognized yet', '所持している形態は未認識です', '보유 형태를 아직 인식하지 못했습니다'),
    '持有型態低於攻略': ('Observed form is below the guide', '所持している形態は攻略より低いです', '보유 형태가 공략보다 낮습니다'),
    '持有型態高於攻略': ('Observed form is above the guide', '所持している形態は攻略より高いです', '보유 형태가 공략보다 높습니다'),
    '尚未驗證此格': ('This cell has not been verified', 'このマスはまだ確認していません', '이 칸은 아직 확인하지 않았습니다'),
    '本次已確認在攻略格位': ('Verified in the guide cell this attempt', '今回、攻略のマスで確認済みです', '이번 배치에서 공략 칸에 있음을 확인했습니다'),
    '本次未確認在攻略格位': ('Not confirmed in the guide cell this attempt', '今回は攻略のマスで確認できていません', '이번 배치에서 공략 칸에 있음을 확인하지 못했습니다'),
    '上次驗證：{stage}，不代表目前站位': ('Last checked at {stage}; current position unverified', '前回の確認：{stage}。現在の配置は未確認です', '마지막 확인: {stage}. 현재 위치는 미확인입니다'),
    '最近確認位置：第 {row} 排，第 {column} 列': ('Last verified position: row {row}, column {column}', '直近の確認位置：{row} 行 {column} 列', '마지막 확인 위치: {row}행 {column}열'),
    '此關尚無已收錄攻略，需手動處理。': ('No guide is recorded for this stage. Manual handling is needed.', 'このステージの攻略は未収録のため、手動での対応が必要です。', '이 스테이지 공략은 수록되지 않아 수동으로 처리해야 합니다.'),
    '辨識關卡後顯示 5×5 攻略陣型。': ('The 5×5 guide formation appears after the stage is recognized.', 'ステージを認識すると 5×5 の攻略配置を表示します。', '스테이지를 인식하면 5×5 공략 배치가 표시됩니다.'),
    '已辨識 {known}/{total} 隻；持有型態較低 {lower} 隻。': ('Observed {known}/{total} Tatari; {lower} below the guide form.', '{known}/{total} 体を認識済み。攻略より形態が低いのは {lower} 体です。', '{known}/{total}마리 인식. 공략보다 형태가 낮은 타타는 {lower}마리입니다.'),
    '型態不同不代表必然無法通關。': ('A different form alone does not determine whether the stage can be cleared.', '形態の違いだけでクリアできないとは判断できません。', '형태 차이만으로 클리어 여부를 판단할 수는 없습니다.'),
    '未提供': ('not provided', '情報なし', '미제공'),
    '空格': ('Empty cell', '空きマス', '빈 칸'),
    '等待手動調整': ('Waiting for manual adjustment', '手動調整を待機中', '수동 조정 대기 중'),
    '落點未確認，重新依攻略佈陣': ('Placement unconfirmed; rebuilding the guide formation', '配置を確認できないため、攻略の隊列を組み直します', '배치를 확인할 수 없어 공략에 따라 다시 배치합니다'),
    'ADB 連線中斷，正在等待恢復': ('ADB disconnected; waiting to reconnect', 'ADB 接続が切断されたため、再接続を待機しています', 'ADB 연결이 끊어져 복구를 기다립니다'),
    '操作按鈕尚未確認，持續等待': ('Control unconfirmed; still waiting', '操作ボタンを確認するまで待機中', '조작 버튼 확인 대기 중'),
    '畫面持續無法確認，持續等待': ('Screen unconfirmed; still observing', '画面を引き続き確認中', '화면을 계속 확인하는 중'),
    '無法確認目前關卡，持續等待': ('Current stage unconfirmed; still waiting', '現在のステージを確認するまで待機中', '현재 스테이지 확인 대기 중'),
    '戰鬥結果尚未確認，持續等待': ('Battle result unconfirmed; still waiting', '戦闘結果を確認するまで待機中', '전투 결과 확인 대기 중'),
    '上陣數量與操作記錄不符，持續等待': ('Deployed count differs from recorded input; still waiting', '配置数と操作記録の一致を確認するまで待機中', '배치 수와 조작 기록의 일치 여부 확인 대기 중'),
    '無法確認遊戲自動戰鬥設定，持續等待': ('In-game auto-battle setting unconfirmed; still waiting', 'ゲーム内の自動戦闘設定を確認するまで待機中', '게임 내 자동 전투 설정 확인 대기 중'),
    '攻略的塔塔屬性尚未確認，持續等待': ('Required Tatari element unconfirmed; still waiting', '攻略に必要なタタの属性を確認するまで待機中', '공략에 필요한 타타 속성 확인 대기 중'),
    '操作後畫面未切換，持續等待': ('Screen did not change after input; still waiting', '操作後の画面切り替えを待機中', '조작 후 화면 전환 대기 중'),
    '操作結果無法確認，持續等待': ('Input result unconfirmed; still waiting', '操作結果を確認するまで待機中', '조작 결과 확인 대기 중'),
    '佈陣驗證連續失敗，持續等待': ('Formation verification repeatedly failed; still observing', '配置の確認に続けて失敗したため引き続き確認中', '배치 확인이 반복해서 실패하여 계속 확인하는 중'),
    '拖曳後的上陣數量不符，持續等待': ('Deployed count after dragging differs; still waiting', 'ドラッグ後の配置数を確認するまで待機中', '드래그 후 배치 수 확인 대기 중'),
    '操作結果未確認，重新確認畫面': ('Input result unconfirmed; checking the screen again', '操作結果を確認できないため画面を再確認中', '조작 결과를 확인할 수 없어 화면을 다시 확인하는 중'),
    '佈陣驗證連續失敗，已暫停': ('Formation verification repeatedly failed; paused', '配置の確認が続けて失敗したため、一時停止しました', '배치 확인이 반복해서 실패하여 일시 정지했습니다'),
    '等待手動調整。調整後在遊戲開始戰鬥，工具會自動接續。': ('Waiting for manual adjustment. Start battle in the game after adjusting; tt tool will continue automatically.', '手動調整を待機中です。調整後、ゲーム内で戦闘を開始すると自動で続行します。', '수동 조정을 기다립니다. 조정 후 게임에서 전투를 시작하면 도구가 자동으로 이어서 진행합니다.'),
    '套用本關攻略仍失敗時，等待手動調整；在遊戲開始戰鬥後自動接續。': ('Waits for manual changes if this stage\'s guide attempt fails; continues when you start battle in the game.', 'このステージの攻略配置でも敗北した場合は手動調整を待機し、ゲーム内で戦闘を開始すると自動で続行します。', '현재 스테이지 공략으로도 패배하면 수동 조정을 기다리며, 게임에서 전투를 시작하면 자동으로 이어서 진행합니다.'),
    '挑戰失敗，先套用本關攻略': ('Defeated; applying this stage\'s guide first', '敗北したため、このステージの攻略配置を適用します', '패배하여 현재 스테이지 공략부터 적용합니다'),
    '挑戰失敗，返回佈陣套用本關攻略': ('Defeated; returning to apply this stage\'s guide', '敗北したため配置画面に戻り、このステージの攻略を適用します', '패배하여 배치 화면으로 돌아가 현재 스테이지 공략을 적용합니다'),
    '挑戰失敗，返回佈陣等待手動調整': ('Defeated; returning to formation for manual adjustment', '敗北したため配置画面に戻り、手動調整を待機します', '패배하여 배치 화면으로 돌아가 수동 조정을 기다립니다'),
    '等待手動調整佈陣；請在遊戲中開始戰鬥': ('Waiting for manual formation changes; start battle in the game', '手動での配置変更を待機中です。ゲーム内で戦闘を開始してください', '수동 배치 변경을 기다립니다. 게임에서 전투를 시작하세요'),
    '已偵測到手動開戰，繼續自動推關': ('Manual battle start detected; resuming automatic progression', '手動での戦闘開始を確認し、自動攻略を再開します', '수동 전투 시작을 확인하여 자동 진행을 재개합니다'),
    '開始推關': ('Start stages', '攻略を開始', '스테이지 시작'),
    '暫停推關': ('Pause stages', '攻略を一時停止', '스테이지 일시정지'),
    '繼續推關': ('Resume stages', '攻略を再開', '스테이지 계속'),
    '已通關': ('Cleared', 'クリア', '클리어'),
    '攻略來源 ↗': ('Formation guide ↗', '攻略の出典 ↗', '공략 출처 ↗'),
    '等待辨識關卡，檢查本章攻略缺漏': ('Waiting for the stage to check chapter guide gaps', 'ステージを認識して、この章の攻略の欠落を確認します', '스테이지 인식 후 이 장의 공략 누락 확인'),
    '本章攻略完整': ('Guide covers this entire chapter', 'この章は全ステージの攻略があります', '이 장의 모든 스테이지 공략이 있습니다'),
    '本章後續攻略完整': ('No further guide gaps in this chapter', 'この章の残りのステージには攻略があります', '이 장의 이후 스테이지에는 공략이 있습니다'),
    '本章缺少攻略：': ('Missing guides in this chapter: ', 'この章で攻略がないステージ：', '이 장에 공략이 없는 스테이지: '),
    '僅預告攻略缺漏；遊戲自動通過時不需介入。': (
        'This forecasts guide gaps. No intervention is needed if the game clears them automatically.',
        '攻略の欠落を予告します。ゲームが自動でクリアした場合は操作不要です。',
        '공략 누락을 미리 안내합니다. 게임이 자동으로 클리어하면 개입할 필요가 없습니다.'),
    '依攻略重新佈陣並繼續自動戰鬥': ('Rearrange with the guide and resume auto battle', '攻略に沿って再配置し、自動戦闘を再開', '공략에 따라 재배치하고 자동 전투 재개'),
    '觀察辨識，不操作手機': ('Observe recognition without phone input', '画面を認識するだけで、端末を操作しない', '휴대전화를 조작하지 않고 인식 상태 관찰'),
    '仿手動拖曳': ('Human-like drag', '手動に近いドラッグ', '수동처럼 드래그'),
    '手勢座標或螢幕尺寸無效': ('Invalid gesture coordinates or screen size', 'ジェスチャーの座標または画面サイズが無効です', '제스처 좌표 또는 화면 크기가 유효하지 않습니다'),
    '手勢時間或取樣頻率無效': ('Invalid gesture duration or sampling frequency', 'ジェスチャーの時間またはサンプリング頻度が無効です', '제스처 시간 또는 샘플링 주기가 유효하지 않습니다'),
    '手勢路徑或時間無效': ('Invalid gesture path or duration', 'ジェスチャーの軌跡または時間が無効です', '제스처 경로 또는 시간이 유효하지 않습니다'),
    '請只指定一種手勢取消條件': ('Specify only one gesture cancellation condition', 'ジェスチャーのキャンセル条件は 1 つだけ指定してください', '제스처 취소 조건은 하나만 지정하세요'),
    'ADB 手勢輔助程序已停止': ('ADB input service stopped', 'ADB 入力サービスが停止しました', 'ADB 입력 서비스가 중지되었습니다'),
    'ADB 手勢連線已中斷': ('ADB gesture connection interrupted', 'ADB ジェスチャー接続が切れました', 'ADB 제스처 연결이 끊겼습니다'),
    'ADB 手勢輔助程序已停止；請重新連線': ('ADB input service stopped; reconnect the phone', 'ADB 入力サービスが停止しました。スマートフォンを再接続してください', 'ADB 입력 서비스가 중지되었습니다. 휴대전화를 다시 연결하세요'),
    '手勢輔助程序校驗失敗': ('Input service integrity check failed', '入力サービスの整合性確認に失敗しました', '입력 서비스 무결성 검사에 실패했습니다'),
    '手機上的手勢輔助程序校驗失敗': ('Phone input service integrity check failed', 'スマートフォン上の入力サービスの整合性確認に失敗しました', '휴대전화 입력 서비스 무결성 검사에 실패했습니다'),
    '無法啟動 ADB 手勢輔助程序': ('Could not start the ADB input service', 'ADB 入力サービスを起動できません', 'ADB 입력 서비스를 시작할 수 없습니다'),
    'ADB 手勢輸入結果未確認；已取消觸控，請重新連線': ('ADB gesture result unconfirmed; touch cancelled. Reconnect the phone.', 'ADB ジェスチャーの結果を確認できないためタッチを取り消しました。再接続してください。', 'ADB 제스처 결과를 확인할 수 없어 터치를 취소했습니다. 휴대전화를 다시 연결하세요.'),
    '平滑拖曳，讓軌跡緩慢微幅變化，並稍微變化按下與放開位置；關閉後使用固定路徑。': (
        'Smooth drags with slow, small path changes and slightly varied press and release positions. Turn off for a repeatable path.',
        'なめらかにドラッグし、軌跡をゆっくり微調整します。押す位置と離す位置も少し変えます。オフにすると固定の軌跡を使います。',
        '부드럽게 드래그하면서 경로를 천천히 조금씩 바꾸고, 누르고 놓는 위치도 약간 바꿉니다. 끄면 고정 경로를 사용합니다.'),
    '四種型態視為同一塔塔；缺少攻略或無法確認佈陣時持續等待。': (
        'All four forms count as the same Tatari. Keeps waiting when a guide is missing or the formation cannot be confirmed.',
        '4 つの形態は同じタタとして扱います。攻略がない場合や配置を確認できない場合は待機を続けます。',
        '네 가지 형태를 같은 타타로 인식합니다. 공략이 없거나 배치를 확인할 수 없으면 계속 대기합니다.'),
    '持續推關': ('Continue through stages', '連続でステージを進める', '스테이지 연속 진행'),
    '佈陣後挑戰次數上限': ('Attempts after arranging', '配置後の挑戦回数上限', '배치 후 도전 횟수 한도'),
    '同一攻略失敗後重試次數': ('Retries with the same guide formation', '同じ攻略配置で敗北した後の再試行回数', '같은 공략 배치로 패배한 후 재시도 횟수'),
    '重試設為 0 時，同一關套用攻略後失敗即暫停。': ('At 0, pause if the guide formation fails on the same stage.', '0 にすると、攻略を配置した同じステージでの敗北時に一時停止します。', '0으로 설정하면 같은 스테이지에서 공략 배치로 패배할 때 일시정지합니다.'),
    '暫停或結束只會停止工具操作；已開啟的遊戲內自動戰鬥仍會繼續。': (
        'Pausing or ending tt tool stops its inputs; any active in-game auto battle continues.',
        '一時停止や終了で止まるのはツールの操作です。ゲーム内で実行中の自動戦闘は続きます。',
        '일시정지하거나 종료하면 도구의 조작만 멈춥니다. 실행 중인 게임 내 자동 전투는 계속됩니다.'),
    '自動推關中': ('Auto stage progression', 'ステージを自動攻略中', '스테이지 자동 진행 중'),
    '畫面已就緒，可以開始推關。': ('Ready to start stages.', 'ステージ攻略を開始できます。', '스테이지를 시작할 수 있습니다.'),
    '等待確認畫面': ('Waiting to confirm the screen', '画面の確認を待機中', '화면 확인 대기 중'),
    '遊戲主畫面': ('Game home', 'ゲームホーム', '게임 홈'),
    '主線地圖': ('Main stage map', 'メインステージマップ', '메인 스테이지 지도'),
    '主線佈陣': ('Main stage formation', 'メインステージの配置', '메인 스테이지 배치'),
    '主線戰鬥': ('Main stage battle', 'メインステージの戦闘', '메인 스테이지 전투'),
    '戰鬥切換中': ('Battle transition', '戦闘に切り替え中', '전투 전환 중'),
    '挑戰失敗': ('Stage defeated', 'ステージ敗北', '스테이지 패배'),
    '挑戰成功': ('Stage cleared', 'ステージクリア', '스테이지 클리어'),
    '推關解鎖獎勵': ('Progress rewards', '進行報酬', '진행 보상'),
    '關閉推關解鎖獎勵': ('Closing progress rewards', '進行報酬を閉じる', '진행 보상 닫는 중'),
    '操作按鈕尚未確認，已暫停': ('Control unconfirmed; paused', '操作ボタンを確認できないため一時停止', '조작 버튼을 확인할 수 없어 일시정지'),
    '已達推關時間上限': ('Stage session time limit reached', 'ステージ攻略の制限時間に到達', '스테이지 진행 시간 한도 도달'),
    '已達挑戰次數上限': ('Battle limit reached', '戦闘回数の上限に到達', '전투 횟수 한도 도달'),
    '畫面持續無法確認，已暫停': ('Screen remains unconfirmed; paused', '画面を確認できない状態が続いたため一時停止', '화면을 계속 확인할 수 없어 일시정지'),
    '等待戰鬥結果': ('Waiting for battle results', '戦闘結果を待機中', '전투 결과 대기 중'),
    '挑戰失敗，已達重試上限': ('Defeated; retry limit reached', '敗北し、再試行回数の上限に到達', '패배 후 재시도 한도 도달'),
    '返回佈陣並重新挑戰': ('Returning to formation for a retry', '配置画面に戻って再挑戦', '배치 화면으로 돌아가 재도전'),
    '前往下一關': ('Continuing to the next stage', '次のステージへ進む', '다음 스테이지로 이동'),
    '進入主線佈陣': ('Opening the main stage formation', 'メインステージの配置画面を開く', '메인 스테이지 배치 화면 열기'),
    '無法確認目前關卡，已暫停': ('Current stage unconfirmed; paused', '現在のステージを確認できないため一時停止', '현재 스테이지를 확인할 수 없어 일시정지'),
    '戰鬥結果尚未確認，已暫停': ('Battle result unconfirmed; paused', '戦闘結果を確認できないため一時停止', '전투 결과를 확인할 수 없어 일시정지'),
    '等待確認上陣數量': ('Waiting to confirm deployed count', '配置済みの数を確認中', '배치한 타타 수 확인 대기 중'),
    '撤回目前所有塔塔': ('Recalling all deployed Tatari', '配置済みのタタを全員戻す', '배치한 타타 모두 회수'),
    '上陣數量與操作記錄不符，已暫停': ('Deployed count differs from recorded input; paused', '配置数が操作記録と一致しないため一時停止', '배치 수가 조작 기록과 달라 일시정지'),
    '無法確認遊戲自動戰鬥設定，已暫停': ('In-game auto-battle setting unconfirmed; paused', 'ゲーム内の自動戦闘設定を確認できないため一時停止', '게임 내 자동 전투 설정을 확인할 수 없어 일시정지'),
    '關閉遊戲內自動戰鬥': ('Turning off in-game auto battle', 'ゲーム内の自動戦闘をオフにする', '게임 내 자동 전투 끄기'),
    '開啟遊戲內自動戰鬥': ('Turning on in-game auto battle', 'ゲーム内の自動戦闘をオンにする', '게임 내 자동 전투 켜기'),
    '陣型已確認，開始戰鬥': ('Formation confirmed; starting battle', '配置を確認し、戦闘を開始', '배치 확인 후 전투 시작'),
    '攻略的塔塔屬性尚未確認，已暫停': ('Required Tatari element unconfirmed; paused', '攻略に必要なタタの属性を確認できないため一時停止', '공략에 필요한 타타 속성을 확인할 수 없어 일시정지'),
    '篩選攻略所需塔塔': ('Filtering for required Tatari', '攻略に必要なタタを絞り込む', '공략에 필요한 타타 필터링'),
    '將角色欄捲回開頭': ('Returning the roster to its beginning', 'タタ一覧を先頭に戻す', '타타 목록을 처음으로 이동'),
    '依攻略拖曳塔塔至網格': ('Dragging a Tatari to its guide cell', '攻略に沿ってタタをマスへドラッグ', '공략에 따라 타타를 격자로 드래그'),
    '尋找攻略所需塔塔': ('Searching for required Tatari', '攻略に必要なタタを探す', '공략에 필요한 타타 찾기'),
    '操作後畫面未切換，已暫停': ('Screen did not change after input; paused', '操作後に画面が変わらないため一時停止', '조작 후 화면이 바뀌지 않아 일시정지'),
    '等待操作結果': ('Waiting for input confirmation', '操作結果を待機中', '조작 결과 대기 중'),
    '等待確認塔塔落點': ('Waiting to confirm Tatari placement', 'タタの配置位置を確認中', '타타 배치 위치 확인 대기 중'),
    '拖曳後的上陣數量不符，已暫停': ('Deployed count after dragging differs; paused', 'ドラッグ後の配置数が一致しないため一時停止', '드래그 후 배치 수가 달라 일시정지'),
    '操作結果無法確認，已暫停': ('Input result unconfirmed; paused', '操作結果を確認できないため一時停止', '조작 결과를 확인할 수 없어 일시정지'),
    '攻略操作位置超出遊戲畫面': ('Formation touch point is outside the game screen', '配置の操作位置がゲーム画面外です', '배치 조작 위치가 게임 화면을 벗어납니다'),
    'formations_observe_only 必須為布林值': ('Observation setting must be true or false', '観察設定は true または false にしてください', '관찰 설정은 참 또는 거짓이어야 합니다'),
    'formations_retry_limit 應為 0 至 10 的整數': ('Retry count must be a whole number from 0 to 10', '再試行回数は 0～10 の整数にしてください', '재시도 횟수는 0에서 10 사이의 정수여야 합니다'),
    '釣魚控制': ('Fishing', '釣り', '낚시'),
    '開始釣魚': ('Start fishing', '釣りを開始', '낚시 시작'),
    '暫停釣魚': ('Pause fishing', '釣りを一時停止', '낚시 일시정지'),
    '繼續釣魚': ('Resume fishing', '釣りを再開', '낚시 계속'),
    '開始探險': ('Start exploring', '探検を開始', '탐험 시작'),
    '暫停探險': ('Pause exploring', '探検を一時停止', '탐험 일시정지'),
    '繼續探險': ('Resume exploring', '探検を再開', '탐험 계속'),
    '開始': ('Start', '開始', '시작'),
    '暫停': ('Pause', '一時停止', '일시정지'),
    '繼續': ('Resume', '再開', '계속'),
    '結束': ('End', '終了', '종료'),
    '結束  Esc': ('End  Esc', '終了  Esc', '종료  Esc'),
    '已暫停': ('Paused', '一時停止中', '일시정지됨'),
    '已結束': ('Ended', '終了しました', '종료됨'),
    '工作階段已停止': ('Session stopped', 'セッションを停止しました', '작업이 중지되었습니다'),
    '自動釣魚中': ('Auto fishing', '自動釣り中', '자동 낚시 중'),
    '畫面已確認，重新下鉤': ('Screen confirmed; retrying cast', '画面を確認し、再度投入します', '화면 확인 후 다시 던지는 중'),
    '畫面已確認，重新拉鉤': ('Screen confirmed; retrying hook', '画面を確認し、再度引きます', '화면 확인 후 다시 낚는 중'),
    '等待畫面穩定後重試': ('Waiting for a stable screen before retrying', '画面が安定してから再試行します', '화면이 안정되면 다시 시도합니다'),
    '畫面未確認，持續等待': ('Waiting for screen recognition', '画面を確認するまで待機中', '화면 확인을 기다리는 중'),
    '等待上鉤，持續確認畫面': ('Waiting for a bite and checking the screen', 'アタリを待ちながら画面を確認中', '입질을 기다리며 화면 확인 중'),
    '重新確認判定畫面': ('Rechecking the timing screen', '判定画面を再確認中', '타이밍 화면을 다시 확인 중'),
    '自動探險中': ('Auto exploring', '自動探検中', '자동 탐험 중'),
    '戰鬥結果': ('Battle result', '戦闘結果', '전투 결과'),
    '開啟寶箱': ('Opening chest', '宝箱を開封', '상자 열기'),
    '遊戲錯誤提示': ('Game error dialog', 'ゲームのエラー表示', '게임 오류 안내'),
    '正在確認遊戲錯誤提示': ('Confirming the game error', 'ゲームのエラーを確認中', '게임 오류 확인 중'),
    '觀察測試中 · 不點擊': ('Observing · no taps', '観察中 · タップなし', '관찰 중 · 터치하지 않음'),
    '自動領取高級魚竿': ('Auto-claim better rods', '上位の釣り竿を自動受取', '상위 낚싯대 자동 수령'),
    '自動領取魚竿中': ('Claiming rod', '釣り竿を受取中', '낚싯대 수령 중'),
    '魚竿領取畫面未確認，已暫停': ('Rod reward screen unconfirmed. Paused.', '釣り竿の報酬画面を確認できず一時停止', '낚싯대 보상 화면 미확인으로 일시 정지'),
    'auto_rod 必須為布林值': ('Auto-claim must be on or off', '自動受取はオンまたはオフにしてください', '자동 수령을 켜거나 꺼야 합니다'),
    '持續釣魚': ('Continuous fishing', '連続釣り', '연속 낚시'),
    '依設定上限停止': ('Stop at configured limits', '設定した上限で停止', '설정한 한도에서 중지'),
    '標準操作': ('Standard input', '標準操作', '기본 조작'),
    '模擬手動操作': ('Simulate manual input', '手動操作を再現', '수동 조작 모방'),
    '下鉤': ('Casts', '投入', '던지기'),
    '結算': ('Results', '結果', '결과'),
    '已開始': ('Started', '開始', '시작'),
    '已完成': ('Completed', '完了', '완료'),
    '設定': ('Settings', '設定', '설정'),
    '語言': ('Language', '言語', '언어'),
    '設定模式': ('Setup mode', '設定モード', '설정 모드'),
    '自動學習': ('Automatic learning', '自動学習', '자동 학습'),
    '手動設定': ('Manual setup', '手動設定', '수동 설정'),
    '自動學習模式': ('Automatic learning mode', '自動学習モード', '자동 학습 모드'),
    '手動設定模式': ('Manual setup mode', '手動設定モード', '수동 설정 모드'),
    '自動會依畫面調整': ('Automatically adjusts to the screen', '画面に合わせて自動調整', '화면에 맞춰 자동 조정'),
    '自動依畫面調整操作位置': ('Automatically adjusts touch positions to the screen', '画面に合わせてタップ位置を自動調整', '화면에 맞춰 터치 위치를 자동 조정'),
    '手動按拖曳位置操作': ('Uses the touch positions you drag into place', 'ドラッグで指定した位置をタップ', '드래그하여 지정한 위치를 터치'),
    '目前模式恢復預設': ('Restore defaults for this mode', '現在のモードを初期設定に戻す', '현재 모드 기본값 복원'),
    '儲存並立即套用': ('Save and apply now', '保存してすぐに適用', '저장 후 즉시 적용'),
    '儲存後立即套用': ('Applied immediately after saving', '保存後すぐに適用されます', '저장 후 즉시 적용됩니다'),
    '設定已儲存並套用。': ('Settings saved and applied.', '設定を保存して適用しました。', '설정을 저장하고 적용했습니다.'),
    '設定已儲存，連線後套用。': ('Settings saved; they will apply after connecting.', '設定を保存しました。接続後に適用されます。', '설정을 저장했습니다. 연결 후 적용됩니다.'),
    '兩個模式的設定各自儲存': ('Settings are saved separately for each mode', '各モードの設定は個別に保存されます', '각 모드의 설정은 별도로 저장됩니다'),
    '兩種模式各自保留設定': ('Each mode keeps its own settings', '各モードの設定はそれぞれ保持されます', '각 모드는 설정을 별도로 유지합니다'),
    '設定  ↗': ('Settings  ↗', '設定  ↗', '설정  ↗'),
    '調整畫面、操作位置與活動設定': ('Adjust the screen, touch points and activity settings', '画面・タップ位置・アクティビティを設定', '화면, 터치 위치 및 활동 설정 조정'),
    '設定已儲存；結束後下次開始時套用。': ('Settings saved; they apply after ending and starting again.', '設定を保存しました。終了後、次回開始時に適用されます。', '설정을 저장했습니다. 종료 후 다시 시작할 때 적용됩니다.'),
    '設定  ＋': ('Settings  +', '設定  ＋', '설정  ＋'),
    '收合設定  −': ('Hide settings  −', '設定を閉じる  −', '설정 접기  −'),
    '展開釣魚模式、畫面範圍與進階設定': ('Open fishing, screen and advanced settings', '釣り・画面範囲・詳細設定を開く', '낚시, 화면 범위 및 고급 설정 열기'),
    '釣魚設定': ('Fishing settings', '釣りの設定', '낚시 설정'),
    '遺跡探險設定': ('Ruins settings', '遺跡探検の設定', '유적 탐험 설정'),
    '畫面與操作位置': ('Screen and touch positions', '画面とタップ位置', '화면 및 터치 위치'),
    '拖曳角落調整遊戲範圍，拖曳圓點調整觸控位置': ('Drag the corners to adjust the game area; drag a dot to set its touch position', '角をドラッグしてゲーム範囲を調整し、点をドラッグしてタップ位置を設定', '모서리를 끌어 게임 영역을 조절하고 점을 끌어 터치 위치를 설정하세요'),
    '拖曳角落與圓點': ('Drag corners and markers', '角とマーカーをドラッグ', '모서리와 표시점을 드래그'),
    '釣魚按鈕': ('Fishing button', '釣りボタン', '낚시 버튼'),
    '入口': ('Entrance', '入口', '입구'),
    '前進': ('Advance', '前進', '전진'),
    '寶藏': ('Treasure', '宝物', '보물'),
    '戰鬥': ('Fight', '戦闘', '전투'),
    '撤離': ('Retreat', '撤退', '철수'),
    '保守撤離': ('Retreat as a precaution', '安全のため撤退', '안전을 위해 철수'),
    '探險策略': ('Adventure strategy', '探検の方針', '탐험 전략'),
    '一般寶藏勝率門檻': ('Normal treasure win-rate threshold', '通常の宝物の勝率しきい値', '일반 보물 승률 기준'),
    '紅色寶藏勝率門檻': ('Red treasure win-rate threshold', '赤い宝物の勝率しきい値', '빨간 보물 승률 기준'),
    '連點間隔（秒）': ('Tap interval (seconds)', '連続タップ間隔（秒）', '연속 터치 간격 (초)'),
    '最多連點次數': ('Maximum taps', '最大タップ回数', '최대 터치 횟수'),
    '遊戲範圍': ('Game area', 'ゲーム範囲', '게임 영역'),
    '觸控位置': ('Touch position', 'タップ位置', '터치 위치'),
    '還原畫面範圍': ('Reset screen area', '画面範囲をリセット', '화면 영역 초기화'),
    '重設自動校正': ('Reset auto calibration', '自動補正をリセット', '자동 보정 초기화'),
    '將重設自動校正': ('Auto calibration will be reset', '自動補正をリセットします', '자동 보정이 초기화됩니다'),
    '勝率低於門檻時撤離': ('Retreat when win rate is below the threshold', '勝率がしきい値を下回ると撤退', '승률이 기준보다 낮으면 철수'),
    '完整螢幕': ('Full screen', '画面全体', '전체 화면'),
    '完整螢幕  ·  點擊位置可在下方調整': ('Full screen · Adjust the touch point below', '画面全体 · タップ位置を下で調整できます', '전체 화면 · 아래에서 터치 위치 조절'),
    '已設定遊戲範圍': ('Game area set', 'ゲーム範囲を設定済み', '게임 영역 설정됨'),
    '設定遊戲範圍與按鈕': ('Set game area and button', 'ゲーム範囲とボタンを設定', '게임 영역 및 버튼 설정'),
    '設定遊戲範圍與按鈕  ↗': ('Set game area and button  ↗', 'ゲーム範囲とボタンを設定  ↗', '게임 영역 및 버튼 설정  ↗'),
    '拖曳完整遊戲範圍': ('Drag over the full game area', 'ゲーム画面全体をドラッグ', '게임 화면 전체를 드래그하세요'),
    '點選釣魚與收下共用按鈕': ('Select the shared fishing and claim button', '釣りと受け取りの共通ボタンを選択', '낚시와 수령에 사용하는 공통 버튼을 선택하세요'),
    '釣魚模式': ('Fishing mode', '釣りモード', '낚시 모드'),
    '遊戲畫面與點擊': ('Game screen and touch', 'ゲーム画面とタップ', '게임 화면 및 터치'),
    '按鈕 X': ('Button X', 'ボタン X', '버튼 X'),
    '按鈕 Y': ('Button Y', 'ボタン Y', '버튼 Y'),
    '釣魚上限': ('Fishing limits', '釣りの上限', '낚시 한도'),
    '下鉤上限': ('Cast limit', '投入回数の上限', '던지기 횟수 한도'),
    '時間上限（分鐘）': ('Time limit (minutes)', '時間制限（分）', '시간 한도 (분)'),
    '持續釣魚開啟時，不受這些上限限制': ('These limits do not apply while continuous fishing is on', '連続釣りがオンの場合、これらの上限は適用されません', '연속 낚시가 켜져 있으면 이 한도가 적용되지 않습니다'),
    '持續釣魚開啟時，上限不生效': ('Limits are disabled during continuous fishing', '連続釣り中は上限が適用されません', '연속 낚시 중에는 한도가 적용되지 않습니다'),
    '進階時序': ('Advanced timing', '詳細タイミング', '고급 타이밍'),
    '觸控延遲補償（毫秒）': ('Touch latency compensation (ms)', 'タップ遅延の補正（ミリ秒）', '터치 지연 보정 (ms)'),
    '串流延遲估計（毫秒）': ('Estimated stream latency (ms)', '配信遅延の推定（ミリ秒）', '스트림 지연 추정 (ms)'),
    '時序不確定餘量（毫秒）': ('Timing uncertainty margin (ms)', 'タイミングの不確実性（ミリ秒）', '타이밍 불확실성 여유 (ms)'),
    '辨識間隔（秒）': ('Recognition interval (seconds)', '認識間隔（秒）', '인식 간격 (초)'),
    '收下首次等待（秒）': ('Initial claim delay (seconds)', '受け取りまでの待機（秒）', '첫 수령 대기 시간 (초)'),
    '收下重試間隔（秒）': ('Claim retry interval (seconds)', '受け取り再試行間隔（秒）', '수령 재시도 간격 (초)'),
    '修改會在下次開始時套用': ('Changes apply the next time you start', '変更は次回開始時に適用されます', '변경 사항은 다음 시작 시 적용됩니다'),
    '修改會在結束後下次開始釣魚時套用': ('Changes apply after ending and starting fishing again', '終了後、次に釣りを開始すると変更が適用されます', '종료 후 낚시를 다시 시작하면 변경 사항이 적용됩니다'),
    '還原已儲存設定': ('Restore saved settings', '保存済みの設定に戻す', '저장된 설정 복원'),
    '恢復預設值': ('Restore defaults', '初期値に戻す', '기본값 복원'),
    '儲存設定': ('Save settings', '設定を保存', '설정 저장'),
    '取消': ('Cancel', 'キャンセル', '취소'),
    '關閉': ('Close', '閉じる', '닫기'),
    '工具維護': ('Maintenance', 'メンテナンス', '관리'),
    '檢查更新': ('Check for updates', '更新を確認', '업데이트 확인'),
    '正在檢查更新…': ('Checking for updates…', '更新を確認中…', '업데이트 확인 중…'),
    '開啟檔案位置': ('Open file location', 'インストール先を開く', '파일 위치 열기'),
    '開啟設定資料夾': ('Open settings folder', '設定フォルダーを開く', '설정 폴더 열기'),
    '前往 GitHub': ('Open GitHub', 'GitHub を開く', 'GitHub 열기'),
    '無法開啟資料夾': ('Could not open the folder', 'フォルダーを開けませんでした', '폴더를 열 수 없습니다'),
    '解除安裝…': ('Uninstall…', 'アンインストール…', '제거…'),
    '解除安裝': ('Uninstall', 'アンインストール', '제거'),
    '解除安裝 tt tool？': ('Uninstall tt tool?', 'tt tool をアンインストールしますか？', 'tt tool을 제거할까요?'),
    '一併清除 tt tool 的本機資料': ('Also delete local tt tool data', 'tt tool のローカルデータも削除', 'tt tool 로컬 데이터도 삭제'),
    '正在執行的活動將結束。你可以同時移除設定、校正資料與記錄。': (
        'Any running activity will end. You can also remove settings, calibration and logs.',
        '実行中のアクティビティは終了します。設定、キャリブレーション、ログも削除できます。',
        '진행 중인 활동이 종료됩니다. 설정, 보정 데이터, 로그도 함께 삭제할 수 있습니다.',
    ),
    '正在執行的活動將結束。已儲存的設定與校正資料會保留。': (
        'Any running activity will end. Your saved settings and calibration will be kept.',
        '実行中のアクティビティは終了します。保存済みの設定とキャリブレーションは保持されます。',
        '진행 중인 활동이 종료됩니다. 저장된 설정과 보정 데이터는 유지됩니다.',
    ),
    '找不到解除安裝程式': ('Uninstaller not found', 'アンインストーラーが見つかりません', '제거 프로그램을 찾을 수 없습니다'),
    '無法啟動解除安裝程式': ('Could not start the uninstaller', 'アンインストーラーを起動できませんでした', '제거 프로그램을 시작할 수 없습니다'),
    '請從 Windows 的「已安裝的應用程式」解除安裝。': (
        'Uninstall tt tool from Installed apps in Windows Settings.',
        'Windows の設定にある「インストールされているアプリ」から tt tool を削除してください。',
        'Windows 설정의 설치된 앱에서 tt tool을 제거하세요.',
    ),
    '無法檢查更新': ('Could not check for updates', '更新を確認できませんでした', '업데이트를 확인할 수 없습니다'),
    '目前無法連線確認版本。你可以開啟發布頁查看。': (
        'The latest version could not be checked. You can view it on the releases page.',
        '最新のバージョンを取得できませんでした。リリースページで確認できます。',
        '최신 버전을 확인하지 못했습니다. 릴리스 페이지에서 확인할 수 있습니다.',
    ),
    '有新版本': ('Update available', '新しいバージョンがあります', '새 버전이 있습니다'),
    '目前版本為 v{current}，可下載 v{latest}。': (
        'You have v{current}. Version v{latest} is available.',
        '現在のバージョンは v{current} です。v{latest} をダウンロードできます。',
        '현재 버전은 v{current}입니다. v{latest}를 다운로드할 수 있습니다.',
    ),
    '更新檢查': ('Update check', '更新の確認', '업데이트 확인'),
    '目前版本 v{current} 已是最新。': (
        'You’re up to date on v{current}.',
        'v{current} は最新のバージョンです。',
        '현재 버전 v{current}가 최신입니다.',
    ),
    '目前版本 v{current} 比公開版 v{latest} 新。': (
        'This build (v{current}) is newer than the latest public release (v{latest}).',
        'このビルド（v{current}）は最新の公開版（v{latest}）より新しいバージョンです。',
        '현재 빌드(v{current})는 최신 공개 버전(v{latest})보다 새 버전입니다.',
    ),
    '開啟發布頁': ('Open releases', 'リリースページを開く', '릴리스 페이지 열기'),
    '下載並安裝': ('Download and install', 'ダウンロードしてインストール', '다운로드 및 설치'),
    '正在下載更新…': ('Downloading update…', '更新をダウンロード中…', '업데이트 다운로드 중…'),
    '安裝更新': ('Install update', '更新をインストール', '업데이트 설치'),
    '更新已驗證': ('Update verified', '更新を検証しました', '업데이트를 확인했습니다'),
    '將結束目前活動、安裝更新並重新開啟 tt tool。Windows 可能會顯示安全性提示。': (
        'The current activity will end. tt tool will install the update and reopen. Windows may display a security prompt.',
        '実行中のアクティビティを終了し、更新して tt tool を開き直します。Windows のセキュリティ確認が表示される場合があります。',
        '진행 중인 활동을 끝내고 업데이트한 다음 tt tool을 다시 엽니다. Windows 보안 메시지가 표시될 수 있습니다.',
    ),
    '無法下載更新': ('Could not download the update', '更新をダウンロードできませんでした', '업데이트를 다운로드할 수 없습니다'),
    '無法安裝更新': ('Could not install the update', '更新をインストールできませんでした', '업데이트를 설치할 수 없습니다'),
    '更新未完成。你可以從發布頁下載安裝程式重試。': (
        'The update did not finish. You can download the installer from the release page and try again.',
        '更新が完了しませんでした。リリースページからインストーラーをダウンロードして再試行できます。',
        '업데이트가 완료되지 않았습니다. 릴리스 페이지에서 설치 프로그램을 내려받아 다시 시도할 수 있습니다.',
    ),
    '安裝位置': ('Installation location', 'インストール先', '설치 위치'),
    'tt tool 已開啟，請從工作列返回。': (
        'tt tool is already open. Return to it from the taskbar.',
        'tt tool はすでに開いています。タスクバーから戻ってください。',
        'tt tool이 이미 열려 있습니다. 작업 표시줄에서 다시 열어 주세요.',
    ),
    'tt tool 將關閉，正在執行的活動也會結束。是否繼續解除安裝？': (
        'tt tool will close and end the current activity. Continue uninstalling?',
        'tt tool を閉じて実行中のアクティビティを終了します。アンインストールを続けますか？',
        'tt tool이 닫히고 진행 중인 활동이 종료됩니다. 제거를 계속할까요?',
    ),
    '無法開啟發布頁': ('Could not open releases', 'リリースページを開けませんでした', '릴리스 페이지를 열 수 없습니다'),
    '重新框選': ('Select again', '選択し直す', '다시 선택'),
    '已還原上次儲存的設定。': ('Restored saved settings.', '保存済みの設定に戻しました。', '저장된 설정을 복원했습니다.'),
    '已恢復預設值；開始釣魚時套用。': ('Defaults restored; they apply when fishing starts.', '初期値に戻しました。釣りの開始時に適用されます。', '기본값을 복원했습니다. 낚시를 시작할 때 적용됩니다.'),
    '已選擇遊戲範圍與按鈕，開始釣魚時套用。': ('Game area and button set; they apply when fishing starts.', 'ゲーム範囲とボタンを設定しました。釣りの開始時に適用されます。', '게임 영역과 버튼을 설정했습니다. 낚시를 시작할 때 적용됩니다.'),
    '選擇 adb.exe': ('Choose adb.exe', 'adb.exe を選択', 'adb.exe 선택'),
    '所有檔案': ('All files', 'すべてのファイル', '모든 파일'),
    'ADB (adb.exe);;所有檔案 (*)': ('ADB (adb.exe);;All files (*)', 'ADB (adb.exe);;すべてのファイル (*)', 'ADB (adb.exe);;모든 파일 (*)'),
    '等待前景驗證': ('Checking the foreground app', '前面のアプリを確認中', '포그라운드 앱 확인 중'),
    '等待遊戲恢復前景': ('Waiting for the game to return to foreground', 'ゲームが前面に戻るのを待機中', '게임이 포그라운드로 돌아오기를 기다리는 중'),
    '畫面延遲，等待新畫面恢復': ('Frame delayed; waiting for a fresh frame', '画面が遅延しています。新しいフレームを待機中', '화면이 지연되어 새 프레임을 기다리는 중'),
    '等待連續移動樣本；停幀或方向不明時不點擊': ('Waiting for motion samples; no tap while frozen or direction is unknown', '連続した動きを待機中。停止中や方向不明時はタップしません', '연속 움직임을 기다리는 중이며 화면이 멈추거나 방향을 모르면 터치하지 않습니다'),
    '黃條窗口小於截圖時序誤差，本趟略過': ('Yellow-bar window is shorter than timing uncertainty; skipping this pass', '黄色の判定時間が時刻誤差より短いため、今回は見送ります', '노란 막대 구간이 타이밍 오차보다 짧아 이번에는 건너뜁니다'),
    '勝率尚未確認，持續辨識中': ('Checking the win rate', '勝率を確認しています', '승률을 계속 확인하고 있습니다'),
    '寶藏類型尚未確認，持續辨識中': ('Checking the treasure type', '宝物の種類を確認しています', '보물 종류를 계속 확인하고 있습니다'),
    '勝率讀值互相矛盾，持續辨識中': ('Win rate readings disagree; checking again', '勝率の読取結果が一致しないため再確認中', '승률 판독값이 달라 다시 확인 중입니다'),
    '未能確認勝率，正在戰鬥': ('Win rate unclear; fighting', '勝率を確認できないため戦闘中', '승률을 확인할 수 없어 전투 중입니다'),
    '勝率尚未確認，稍後自動戰鬥': ('Win rate unclear; fighting shortly', '勝率を確認できない場合は戦闘します', '승률 미확인 시 잠시 후 전투합니다'),
    '寶藏類型尚未確認，稍後自動戰鬥': ('Treasure type unclear; fighting shortly', '宝物の種類を確認できない場合は戦闘します', '보물 종류 미확인 시 잠시 후 전투합니다'),
    '勝率讀值互相矛盾，稍後自動戰鬥': ('Win rate readings disagree; fighting shortly', '勝率の読取結果が不一致のため戦闘します', '승률 판독값이 달라 잠시 후 전투합니다'),
    '勝率未辨明': ('win rate unclear', '勝率不明', '승률 불명'),
    '遺跡入口': ('Ruins entrance', '遺跡の入口', '유적 입구'),
    '探險中': ('Exploring', '探検中', '탐험 중'),
    '發現寶藏': ('Treasure found', '宝物を発見', '보물 발견'),
    '遭遇首領': ('Boss encounter', 'ボスに遭遇', '보스 조우'),
    '探險結算': ('Adventure results', '探検結果', '탐험 결과'),
    '抵達遺跡新區域': ('New ruins area reached', '遺跡の新エリアに到達', '유적의 새 구역에 도착'),
    '等待畫面確認': ('Waiting for screen confirmation', '画面の確認を待機中', '화면 확인 대기 중'),
    '畫面辨識暫時失敗，正在重試': ('Screen recognition temporarily failed; retrying', '画面認識が一時的に失敗しました。再試行中', '화면 인식이 일시적으로 실패하여 다시 시도 중'),
    '準備下鉤': ('Ready to cast', '投入準備', '던지기 준비'),
    '等待上鉤': ('Waiting for a bite', 'アタリ待ち', '입질 대기'),
    '需要拉鉤': ('Reel in', '引き上げ', '낚싯대 당기기'),
    '黃條判定': ('Timing bar', 'タイミング判定', '타이밍 막대'),
    '結果展示': ('Showing result', '結果表示', '결과 표시'),
    '未確認畫面': ('Unrecognized screen', '未確認の画面', '확인되지 않은 화면'),
    '觀察中': ('Observing', '観察中', '관찰 중'),
    '達到本次運行時長上限': ('Session time limit reached', '今回の実行時間の上限に達しました', '이번 작업의 시간 한도에 도달했습니다'),
    '畫面長時間無法確認，已暫停；檢查遮擋、彈窗和框選範圍': ('Screen unrecognized for too long; paused. Check overlays and game area.', '画面を長時間確認できないため一時停止しました。重なりや選択範囲を確認してください。', '화면을 오래 확인하지 못해 일시정지했습니다. 가림과 선택 영역을 확인하세요.'),
    '等待連續幀確認': ('Waiting for consecutive frames', '連続フレームを確認中', '연속 프레임 확인 중'),
    '按鍵後畫面未進入下一階段，已暫停；請檢查空格映射': ('Screen did not advance after input; paused. Check the key mapping.', '入力後に次の画面に進まないため一時停止しました。キー割り当てを確認してください。', '입력 후 다음 단계로 이동하지 않아 일시정지했습니다. 키 매핑을 확인하세요.'),
    '已按鍵，等待階段變化': ('Input sent; waiting for the next stage', '入力済み。次の段階を待機中', '입력 완료. 다음 단계 대기 중'),
    '等待上鉤逾時，已暫停': ('Bite wait timed out; paused', 'アタリ待ちがタイムアウトしたため一時停止しました', '입질 대기 시간이 초과되어 일시정지했습니다'),
    '等待魚上鉤': ('Waiting for a bite', 'アタリを待機中', '입질 대기 중'),
    '達到下鉤次數上限': ('Cast limit reached', '投入回数の上限に達しました', '던지기 횟수 한도에 도달했습니다'),
    '初始畫面已確認，下鉤一次': ('Ready screen confirmed; casting', '開始画面を確認し、投入します', '시작 화면 확인 후 던지는 중'),
    '上鉤提示已確認，拉鉤一次': ('Bite confirmed; reeling in', 'アタリを確認し、引き上げます', '입질 확인 후 당기는 중'),
    '等待結果動畫': ('Waiting for result animation', '結果アニメーションを待機中', '결과 애니메이션 대기 중'),
    '等待結果頁關閉': ('Waiting for results to close', '結果画面が閉じるのを待機中', '결과 화면이 닫히기를 기다리는 중'),
    '結果頁持續可見，嘗試空格關閉': ('Results still visible; retrying close', '結果画面が表示中のため、再度閉じます', '결과 화면이 계속 보여 닫기를 다시 시도합니다'),
    '等待畫面穩定': ('Waiting for a stable screen', '画面が安定するのを待機中', '화면이 안정되기를 기다리는 중'),
    '判定階段逾時，已暫停': ('Timing stage timed out; paused', '判定がタイムアウトしたため一時停止しました', '타이밍 단계 시간이 초과되어 일시정지했습니다'),
    '判定條或浮標暫未識別': ('Timing bar or marker not recognized', '判定バーまたはマーカーを認識できません', '타이밍 막대 또는 표시기를 인식하지 못했습니다'),
    '等待浮標離開黃條，確認完整目標邊界': ('Waiting for the marker to leave the target to confirm its bounds', 'マーカーが黄色の範囲から出て境界を確認するのを待機中', '표시기가 노란 구간을 벗어나 경계를 확인하기를 기다리는 중'),
    '偵測到下一輪變化，重新估計速度': ('Next round detected; estimating speed again', '次の判定を検出し、速度を再推定中', '다음 판정을 감지하여 속도를 다시 추정 중'),
    '按鍵後未確認下一輪，已暫停': ('Next round not confirmed after input; paused', '入力後に次の判定を確認できないため一時停止しました', '입력 후 다음 판정을 확인하지 못해 일시정지했습니다'),
    '本輪已觸發，等待黃條變化或浮標復位': ('Input sent; waiting for the next target', '入力済み。次の判定を待機中', '입력 완료. 다음 목표 대기 중'),
    '按鍵間隔保護': ('Waiting for input cooldown', '入力間隔を待機中', '입력 간격 대기 중'),
    '估計浮標速度': ('Estimating marker speed', 'マーカーの速度を推定中', '표시기 속도 추정 중'),
    '截圖處理延遲過高，本幀跳過': ('Frame processing delayed; skipping frame', 'フレーム処理の遅延が大きいためスキップします', '프레임 처리 지연이 커서 건너뜁니다'),
    '黃條過窄或速度不穩定，等待更可靠的機會': ('Target too narrow or speed unstable; waiting', '判定範囲が狭いか速度が不安定なため待機します', '목표가 너무 좁거나 속도가 불안정하여 기다립니다'),
    '預測生效位置位於黃條安全範圍': ('Predicted touch falls inside the safe target', '予測タップ位置が安全な範囲内です', '예측 터치 위치가 안전한 범위 안에 있습니다'),
    '等待浮標進入可命中範圍': ('Waiting for marker to enter the target', 'マーカーが判定範囲に入るのを待機中', '표시기가 목표 범위에 들어오기를 기다리는 중'),
    '找不到 ADB；請選擇 Android platform-tools 的 adb.exe': ('ADB not found; select adb.exe from Android platform-tools', 'ADB が見つかりません。Android platform-tools の adb.exe を選択してください', 'ADB를 찾을 수 없습니다. Android platform-tools의 adb.exe를 선택하세요'),
    'ADB 工作階段已關閉': ('ADB session closed', 'ADB セッションは終了しています', 'ADB 세션이 종료되었습니다'),
    '請明確選擇一台手機': ('Select a phone', 'スマートフォンを選択してください', '휴대전화를 선택하세요'),
    'ADB 指令失敗': ('ADB command failed', 'ADB コマンドが失敗しました', 'ADB 명령 실패'),
    'ADB 回應逾時；請檢查 USB 連線與手機授權': ('ADB timed out; check the USB connection and phone authorization', 'ADB がタイムアウトしました。USB 接続と端末の許可を確認してください', 'ADB 응답 시간이 초과되었습니다. USB 연결과 휴대전화 승인을 확인하세요'),
    'ADB 回應逾時；請檢查 USB 或 Wi-Fi 連線與手機授權': ('ADB timed out; check the USB or Wi-Fi connection and phone authorization', 'ADB がタイムアウトしました。USB または Wi-Fi 接続と端末の許可を確認してください', 'ADB 응답 시간이 초과되었습니다. USB 또는 Wi-Fi 연결과 휴대전화 승인을 확인하세요'),
    '手機未傳回有效 PNG 截圖': ('The phone did not return a valid PNG screenshot', 'スマートフォンから有効な PNG を取得できませんでした', '휴대전화에서 유효한 PNG 스크린샷을 받지 못했습니다'),
    '手機截圖無法解碼': ('Could not decode phone screenshot', 'スマートフォンのスクリーンショットを読み込めません', '휴대전화 스크린샷을 디코딩할 수 없습니다'),
    '手機方向已改變；請轉回直向後重新連線': ('Phone orientation changed; return to portrait and reconnect', '画面の向きが変わりました。縦向きに戻して再接続してください', '휴대전화 방향이 변경되었습니다. 세로로 돌린 후 다시 연결하세요'),
    '手機方向或解析度改變，請重新連線': ('Phone orientation or resolution changed; reconnect', '画面の向きまたは解像度が変わりました。再接続してください', '화면 방향 또는 해상도가 변경되었습니다. 다시 연결하세요'),
    '手機方向或解析度改變；請重新連線並框選': ('Phone orientation or resolution changed; reconnect and select the area', '画面の向きまたは解像度が変わりました。再接続して範囲を選択してください', '화면 방향 또는 해상도가 변경되었습니다. 다시 연결하고 영역을 선택하세요'),
    '無法確認手機前景 App；請解鎖並開啟遊戲': ('Cannot verify the foreground app; unlock the phone and open the game', '前面のアプリを確認できません。端末のロックを解除してゲームを開いてください', '포그라운드 앱을 확인할 수 없습니다. 잠금을 해제하고 게임을 여세요'),
    '找不到 FFmpeg；請安裝 FFmpeg 並加入 PATH 後重新連線': ('FFmpeg not found; install it, add it to PATH, and reconnect', 'FFmpeg が見つかりません。インストールして PATH に追加し、再接続してください', 'FFmpeg를 찾을 수 없습니다. 설치 후 PATH에 추가하고 다시 연결하세요'),
    '影像串流結束；請重新連線': ('Video stream ended; reconnect', '映像ストリームが終了しました。再接続してください', '영상 스트림이 종료되었습니다. 다시 연결하세요'),
    '舊影像串流無法停止，請重新連線': ('Could not stop the old stream; reconnect', '以前のストリームを停止できません。再接続してください', '이전 스트림을 중지할 수 없습니다. 다시 연결하세요'),
    '遺跡探險辨識資源缺失': ('Ruins recognition assets are missing', '遺跡の認識データがありません', '유적 인식 파일이 없습니다'),
    '請設定有效的完整遊戲範圍': ('Set a valid game area', '有効なゲーム範囲を設定してください', '유효한 게임 영역을 설정하세요'),
    '遊戲範圍超出手機畫面': ('Game area exceeds the phone screen', 'ゲーム範囲がスマートフォン画面を超えています', '게임 영역이 휴대전화 화면을 벗어납니다'),
    '遊戲選區太小；請框選完整遊戲': ('Selected game area is too small; select the entire game', '選択範囲が小さすぎます。ゲーム画面全体を選択してください', '선택 영역이 너무 작습니다. 게임 화면 전체를 선택하세요'),
    'humanize 必須為布林值': ('Manual input simulation must be on or off', '手動操作の再現をオンまたはオフにしてください', '수동 조작 모방을 켜거나 꺼야 합니다'),
    'continuous 必須為布林值': ('Continuous fishing must be on or off', '連続釣りをオンまたはオフにしてください', '연속 낚시를 켜거나 꺼야 합니다'),
    '下鉤上限必須為整數': ('The cast limit must be a whole number', '投入回数の上限は整数にしてください', '던지기 횟수 한도는 정수여야 합니다'),
    '按壓時間超出範圍': ('Press duration is out of range', '押す時間が範囲外です', '누르기 시간이 허용 범위를 벗어났습니다'),
    '未取得前景 App': ('Could not determine foreground app', '前面のアプリを取得できません', '포그라운드 앱을 확인할 수 없습니다'),
    '圖片編碼失敗': ('Image encoding failed', '画像のエンコードに失敗しました', '이미지 인코딩에 실패했습니다'),
    '截圖尺寸無效': ('Invalid screenshot dimensions', 'スクリーンショットのサイズが無効です', '스크린샷 크기가 유효하지 않습니다'),
    '手機預覽畫面格式無效': ('Invalid phone preview format', 'スマートフォンのプレビュー形式が無効です', '휴대전화 미리보기 형식이 유효하지 않습니다'),
    '畫面設定模式無效': ('Invalid screen setup mode', '画面設定モードが無効です', '화면 설정 모드가 유효하지 않습니다'),
    '畫面設定內容無效': ('Invalid screen setup settings', '画面設定の内容が無効です', '화면 설정 내용이 유효하지 않습니다'),
    '遺跡按鈕位置無效': ('Invalid ruins button positions', '遺跡ボタンの位置が無効です', '유적 버튼 위치가 유효하지 않습니다'),
}


_ALIASES = {
    '准备下钩': '準備下鉤', '等待上钩': '等待上鉤', '需要拉钩': '需要拉鉤',
    '黄条判定': '黃條判定', '结果展示': '結果展示', '未确认画面': '未確認畫面',
    '观察中': '觀察中', '达到本次运行时长上限': '達到本次運行時長上限',
    '画面长时间无法确认，已暂停；检查遮挡、弹窗和框选范围': '畫面長時間無法確認，已暫停；檢查遮擋、彈窗和框選範圍',
    '等待连续帧确认': '等待連續幀確認',
    '按键后画面未进入下一阶段，已暂停；请检查空格映射': '按鍵後畫面未進入下一階段，已暫停；請檢查空格映射',
    '已按键，等待阶段变化': '已按鍵，等待階段變化',
    '等待上钩超时，已暂停': '等待上鉤逾時，已暫停', '等待上鉤超時，已暫停': '等待上鉤逾時，已暫停', '等待鱼上钩': '等待魚上鉤',
    '达到下钩次数上限': '達到下鉤次數上限', '初始画面已确认，下钩一次': '初始畫面已確認，下鉤一次',
    '上钩提示已确认，拉钩一次': '上鉤提示已確認，拉鉤一次', '等待结果动画': '等待結果動畫',
    '等待结果页关闭': '等待結果頁關閉', '结果页持续可见，尝试空格关闭': '結果頁持續可見，嘗試空格關閉',
    '等待画面稳定': '等待畫面穩定', '判定阶段超时，已暂停': '判定階段逾時，已暫停', '判定階段超時，已暫停': '判定階段逾時，已暫停',
    '判定条或浮标暂未识别': '判定條或浮標暫未識別',
    '等待浮标离开黄条，确认完整目标边界': '等待浮標離開黃條，確認完整目標邊界',
    '检测到下一轮变化，重新估计速度': '偵測到下一輪變化，重新估計速度', '檢測到下一輪變化，重新估計速度': '偵測到下一輪變化，重新估計速度',
    '按键后未确认下一轮，已暂停': '按鍵後未確認下一輪，已暫停',
    '本轮已触发，等待黄条变化或浮标复位': '本輪已觸發，等待黃條變化或浮標復位',
    '按键间隔保护': '按鍵間隔保護', '估计浮标速度': '估計浮標速度',
    '截图处理延迟过高，本帧跳过': '截圖處理延遲過高，本幀跳過',
    '黄条过窄或速度不稳定，等待更可靠的机会': '黃條過窄或速度不穩定，等待更可靠的機會',
    '预测生效位置位于黄条安全范围': '預測生效位置位於黃條安全範圍',
    '等待浮标进入可命中范围': '等待浮標進入可命中範圍',
    '图片编码失败': '圖片編碼失敗', '图片编码失敗': '圖片編碼失敗',
    '截图尺寸无效': '截圖尺寸無效',
}

_PREFIXES = {
    '無法啟動 ADB 手勢輔助程序：': ('Could not start the ADB input service: ', 'ADB 入力サービスを起動できません：', 'ADB 입력 서비스를 시작할 수 없습니다: '),
    'ADB 手勢輸入失敗：': ('ADB gesture input failed: ', 'ADB ジェスチャー入力に失敗しました：', 'ADB 제스처 입력 실패: '),
    '找不到攻略所需塔塔：': ('Required Tatari not found: ', '攻略に必要なタタが見つかりません：', '공략에 필요한 타타를 찾을 수 없습니다: '),
    'ADB 操作結果未確認，已暫停：': ('ADB input unconfirmed; paused: ', 'ADB 操作を確認できないため一時停止：', 'ADB 조작을 확인할 수 없어 일시정지: '),
    '推關工作階段停止：': ('Main stage session stopped: ', 'メインステージ攻略を停止しました：', '메인 스테이지 세션 중지: '),
    'ADB 輸入結果未確認，持續確認畫面：': ('ADB input unconfirmed; checking the screen: ', 'ADB 入力が未確認です。画面を確認中：', 'ADB 입력 결과 미확인. 화면 확인 중: '),
    'ADB 輸入結果未確認，等待畫面確認：': ('ADB input unconfirmed; checking the screen: ', 'ADB 入力が未確認です。画面を確認中：', 'ADB 입력 결과 미확인. 화면 확인 중: '),
    '前景確認中，暫停輸入：': ('Checking foreground; input paused: ', '前面のアプリを確認中。入力を停止：', '포그라운드 확인 중. 입력 일시정지: '),
    '前景驗證持續失敗，已暫停：': ('Foreground verification failed; paused: ', '前面のアプリを確認できず一時停止：', '포그라운드를 확인하지 못해 일시정지: '),
    '遺跡辨識資源無法載入：': ('Could not load ruins recognition assets: ', '遺跡の認識データを読み込めません：', '유적 인식 파일을 불러올 수 없습니다: '),
    '辨識資源無法載入：': ('Could not load recognition assets: ', '認識データを読み込めません：', '인식 파일을 불러올 수 없습니다: '),
    '探險工作階段停止：': ('Adventure session stopped: ', '探検セッションを停止しました：', '탐험 작업이 중지되었습니다: '),
    '工作階段停止：': ('Session stopped: ', 'セッションを停止しました：', '작업이 중지되었습니다: '),
    '前景 App：': ('Foreground app: ', '前面のアプリ：', '포그라운드 앱: '),
}


def _language(language):
    return language if language in ('zh_TW', 'en', 'ja', 'ko') else 'zh_TW'


def translate(text, language='zh_TW'):
    """Translate a UI message while preserving unknown details and identifiers.

    Traditional Chinese is the source language. The result is always a string;
    callers may translate template strings before applying ``str.format``.
    """
    if text is None:
        return ''
    text = str(text)
    language = _language(language)
    text = _ALIASES.get(text, text)
    if language == 'zh_TW':
        waiting = re.fullmatch(r'画面未确认，已等待\s*(\d+)秒(?:／([\d.]+)秒|（不自动超时）)?', text)
        if waiting:
            elapsed, limit = waiting.groups()
            suffix = f'／{limit}秒' if limit else ('（不自動逾時）' if text.endswith('（不自动超时）') else '')
            return f'畫面未確認，已等待{elapsed}秒{suffix}'
        return text
    index = {'en': 0, 'ja': 1, 'ko': 2}[language]
    if text in _TEXT:
        return _TEXT[text][index]

    missing_formation = re.fullmatch(r'攻略未收錄 (\d+)-(\d+)，(已暫停|持續等待)', text)
    if missing_formation:
        chapter, stage, state = missing_formation.groups()
        if state == "持續等待":
            return (f"No guide for {chapter}-{stage}; still waiting",
                    f"{chapter}-{stage} の攻略がないため待機中",
                    f"{chapter}-{stage} 공략이 없어 대기 중")[index]
        return (f'No guide for {chapter}-{stage}; paused',
                f'{chapter}-{stage} の攻略がないため一時停止',
                f'{chapter}-{stage} 공략이 없어 일시정지')[index]

    guide_count = re.fullmatch(r'第 (\d+) 章攻略：(\d+)/(\d+) 關', text)
    if guide_count:
        chapter, available, total = guide_count.groups()
        return (f'Chapter {chapter} guide: {available}/{total} stages',
                f'第 {chapter} 章の攻略：{available}/{total} ステージ',
                f'{chapter}장 공략: {available}/{total} 스테이지')[index]

    guide_gap = re.fullmatch(r'預計需手動處理：(\d+)-(\d+)（攻略未收錄）', text)
    if guide_gap:
        chapter, stage = guide_gap.groups()
        return (f'Expected manual intervention: {chapter}-{stage} (no guide)',
                f'手動操作が必要な見込み：{chapter}-{stage}（攻略なし）',
                f'수동 조작 예상: {chapter}-{stage} (공략 없음)')[index]

    # Formatting stays outside translatable values so percentages, decimals and
    # device names are never localized by guesswork.
    reconnect = re.fullmatch(r'影像串流中斷，正在重連（第\s*(\d+)\s*次）', text)
    if reconnect:
        n = reconnect.group(1)
        return (f'Stream interrupted; reconnecting (attempt {n})',
                f'映像が途切れたため再接続中（{n} 回目）',
                f'영상이 끊겨 다시 연결 중 ({n}회차)')[index]

    summary = re.fullmatch(r'總勝率低於\s*(\d+)%\s*撤離\s*·\s*紅色寶藏門檻\s*(\d+)%', text)
    if summary:
        normal, red = summary.groups()
        return (f'Retreat below {normal}% · Red treasure: {red}%',
                f'勝率 {normal}% 未満で撤退 · 赤い宝物は {red}%',
                f'승률 {normal}% 미만 철수 · 빨간 보물 기준 {red}%')[index]

    odds = re.fullmatch(r'(紅色寶藏\s*·\s*)?勝率\s*(\d+)%(?:\s*\+\s*(\d+)%)?\s*=\s*(\d+)%\s*·\s*(撤離|戰鬥)（門檻\s*(\d+)%）', text)
    if odds:
        red, base, bonus, total, choice, threshold = odds.groups()
        prefix = (('Red treasure · ', '赤い宝物 · ', '빨간 보물 · ')[index] if red else '')
        calculated = f'{base}%' + (f' + {bonus}%' if bonus else '') + f' = {total}%'
        action = translate(choice, language)
        return prefix + (f'Win rate {calculated} · {action} (threshold {threshold}%)',
                         f'勝率 {calculated} · {action}（基準 {threshold}%）',
                         f'승률 {calculated} · {action} (기준 {threshold}%)')[index]

    recent = re.fullmatch(r'最近首領\s*(\d+%|勝率未辨明)\s*·\s*(戰鬥|撤離|保守撤離)', text)
    if recent:
        value, choice = recent.groups()
        if value == '勝率未辨明':
            value = translate(value, language)
        action = translate(choice, language)
        return (f'Last boss: {value} · {action}', f'直近のボス：{value} · {action}', f'최근 보스: {value} · {action}')[index]

    waiting = re.fullmatch(r'[畫画]面未[確确][認认]，[已]等待\s*(\d+)秒(?:／([\d.]+)秒|（不自[動动][逾超]時）|（不自[動动]超时）)?', text)
    if waiting:
        elapsed, limit = waiting.groups()
        suffix = f' / {limit}s' if limit else ''
        return (f'Screen unconfirmed; waited {elapsed}s{suffix}',
                f'画面未確認。{elapsed} 秒待機{suffix}',
                f'화면 미확인. {elapsed}초 대기{suffix}')[index]

    metrics = re.fullmatch(r'擷取\s*([\d.]+)\s*fps\s*·\s*辨識\s*([\d.]+)\s*fps\s*·\s*預覽\s*([\d.]+)\s*fps\s*·\s*畫面年齡\s*([\d.]+)\s*ms', text)
    if metrics:
        capture, recognition, preview, age = metrics.groups()
        return (f'Capture {capture} fps · Recognition {recognition} fps · Preview {preview} fps · Frame age {age} ms',
                f'取得 {capture} fps · 認識 {recognition} fps · プレビュー {preview} fps · フレーム経過 {age} ms',
                f'캡처 {capture} fps · 인식 {recognition} fps · 미리보기 {preview} fps · 프레임 경과 {age} ms')[index]

    foreground_prefix = '持續確認手機前景為'
    foreground_suffix = '，已暫停'
    if text.startswith(foreground_prefix) and text.endswith(foreground_suffix):
        package = text[len(foreground_prefix):-len(foreground_suffix)].strip()
    else:
        package = ''
    if package and '\n' not in package:
        return (f'Foreground app remains {package}; paused',
                f'前面のアプリが {package} のため一時停止',
                f'포그라운드 앱이 {package}이므로 일시정지')[index]

    invalid = re.fullmatch(r'([a-zA-Z_][a-zA-Z_0-9]*) 應介於 ([\d.]+) 與 ([\d.]+)', text)
    if invalid:
        key, low, high = invalid.groups()
        return (f'{key} must be between {low} and {high}',
                f'{key} は {low}～{high} にしてください',
                f'{key} 값은 {low}에서 {high} 사이여야 합니다')[index]

    integer = re.fullmatch(r'([a-zA-Z_][a-zA-Z_0-9]*) 必須為整數', text)
    if integer:
        key = integer.group(1)
        return (f'{key} must be a whole number',
                f'{key} は整数にしてください',
                f'{key} 값은 정수여야 합니다')[index]

    point = re.fullmatch(r'遺跡按鈕 ([A-Z_]+) 位置無效', text)
    if point:
        key = point.group(1)
        return (f'Invalid position for ruins button {key}',
                f'遺跡ボタン {key} の位置が無効です',
                f'유적 버튼 {key} 위치가 유효하지 않습니다')[index]

    for source, values in _PREFIXES.items():
        if text.startswith(source):
            return values[index] + translate(text[len(source):], language)

    # Preserve segment separation for composite UI labels without translating
    # IDs, error payloads or arbitrary text character-by-character.
    if ' · ' in text:
        parts = text.split(' · ')
        return ' · '.join(translate(part.strip(), language) for part in parts)
    return text
